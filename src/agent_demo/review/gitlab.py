"""GitLab merge-request integration for the review agent.

Runs inside a GitLab CI ``merge_request_event`` pipeline (which fires on MR
creation and on every push to the source branch) and posts findings as **inline
diff comments** on the MR. Scope and dedup are resolved statelessly from the MR's
existing discussions:

- **Scope** — first review (no prior agent comment) covers the whole MR diff
  (``base``..``HEAD``); later commits are reviewed incrementally
  (``last_reviewed``..``HEAD``). The last-reviewed SHA is remembered inside a
  hidden marker on each posted comment.
- **Dedup** — every agent comment carries a fingerprint of its finding, so the
  agent never repeats itself across commits. Findings are also suppressed when a
  human has already commented on the same file+line (don't re-raise feedback
  someone already gave).

Only the Python standard library is used for HTTP, so the CI image needs no extra
runtime dependency.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from ..schemas import Finding, ReviewResult, Severity
from .personas import label_for

# Hidden markers embedded in agent comments. ``fp`` dedupes a finding across
# re-reviews; ``sha`` records the reviewed commit for incremental scope.
_FP_RE = re.compile(r"<!--\s*augeo\b[^>]*\bfp=([0-9a-f]+)")
_SHA_RE = re.compile(r"<!--\s*augeo\b[^>]*\bsha=([0-9a-f]+)")

_SEV_ORDER = [Severity.IMPORTANT, Severity.NIT, Severity.PRE_EXISTING]
_SEV_HEADING = {
    Severity.IMPORTANT: "🔴 Important",
    Severity.NIT: "🟡 Nit",
    Severity.PRE_EXISTING: "⚪ Pre-existing (not introduced by this MR)",
}
_VERDICT_LABEL = {
    "request_changes": "🔴 Request changes",
    "comment": "🟡 Comment",
    "approve": "🟢 Approve",
}


@dataclass
class GitLabContext:
    """The CI/MR facts the integration needs, read from GitLab CI env vars."""

    api_url: str
    project_id: str
    mr_iid: str | None
    token: str | None
    commit_sha: str
    base_sha: str | None
    target_branch: str | None
    project_dir: str
    pipeline_source: str

    @classmethod
    def from_env(cls, env: dict | None = None) -> "GitLabContext":
        env = env if env is not None else os.environ
        return cls(
            api_url=env.get("CI_API_V4_URL", "https://gitlab.com/api/v4"),
            project_id=env.get("CI_PROJECT_ID", ""),
            mr_iid=env.get("CI_MERGE_REQUEST_IID") or None,
            token=env.get("GITLAB_TOKEN") or env.get("AUGEO_GITLAB_TOKEN") or None,
            commit_sha=env.get("CI_COMMIT_SHA", "HEAD"),
            base_sha=env.get("CI_MERGE_REQUEST_DIFF_BASE_SHA") or None,
            target_branch=env.get("CI_MERGE_REQUEST_TARGET_BRANCH_NAME") or None,
            project_dir=env.get("CI_PROJECT_DIR", "."),
            pipeline_source=env.get("CI_PIPELINE_SOURCE", ""),
        )

    @property
    def can_post(self) -> bool:
        return bool(self.token and self.mr_iid and self.project_id)


@dataclass
class ReviewState:
    """What the MR already contains, used to avoid duplicate/overlapping comments."""

    fingerprints: set[str] = field(default_factory=set)   # findings the agent already posted
    human_locations: set[tuple[str, int]] = field(default_factory=set)  # (path, line) humans commented on
    last_sha: str | None = None                            # newest commit the agent reviewed


# --- git ------------------------------------------------------------------

def _git(args: list[str], cwd: str) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
        )
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"git {' '.join(args)} failed: {exc.stderr.strip()}\n"
            "If a commit is missing, ensure the CI job uses a full clone "
            "(set GIT_DEPTH: 0)."
        ) from exc
    return out.stdout


def git_diff(base: str, head: str, cwd: str) -> str:
    """Two-dot diff of everything ``head`` has that ``base`` does not."""
    return _git(["diff", base, head], cwd)


def _merge_base(ctx: GitLabContext) -> str | None:
    if not ctx.target_branch:
        return None
    try:
        return _git(
            ["merge-base", f"origin/{ctx.target_branch}", ctx.commit_sha], ctx.project_dir
        ).strip() or None
    except RuntimeError:
        return None


# --- GitLab API (stdlib) --------------------------------------------------

def _api(ctx: GitLabContext, method: str, path: str, data: dict | None = None):
    url = f"{ctx.api_url}/{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"PRIVATE-TOKEN": ctx.token or "", "Content-Type": "application/json"}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req) as resp:  # noqa: S310 - CI_API_V4_URL is trusted
        return json.loads(resp.read().decode())


def get_diff_refs(ctx: GitLabContext) -> dict:
    """Fetch the MR's base/start/head SHAs, required to anchor inline comments."""
    mr = _api(ctx, "GET", f"projects/{ctx.project_id}/merge_requests/{ctx.mr_iid}")
    refs = mr.get("diff_refs") or {}
    return {
        "base_sha": refs.get("base_sha") or ctx.base_sha,
        "start_sha": refs.get("start_sha") or ctx.base_sha,
        "head_sha": refs.get("head_sha") or ctx.commit_sha,
    }


def parse_fingerprint(body: str) -> str | None:
    m = _FP_RE.search(body or "")
    return m.group(1) if m else None


def parse_reviewed_sha(body: str) -> str | None:
    m = _SHA_RE.search(body or "")
    return m.group(1) if m else None


def _position_location(pos: dict) -> tuple[str, int] | None:
    if pos.get("new_line") is not None:
        return (pos.get("new_path") or "", int(pos["new_line"]))
    if pos.get("old_line") is not None:
        return (pos.get("old_path") or "", int(pos["old_line"]))
    return None


def existing_review_state(ctx: GitLabContext) -> ReviewState:
    """Scan the MR's discussions to learn what has already been said.

    TODO: paginate beyond 100 discussions for very large MRs.
    """
    if not ctx.can_post:
        return ReviewState()
    discussions = _api(
        ctx,
        "GET",
        f"projects/{ctx.project_id}/merge_requests/{ctx.mr_iid}/discussions?per_page=100",
    )
    state = ReviewState()
    dated_shas: list[tuple[str, str]] = []
    for disc in discussions:
        notes = disc.get("notes") or []
        ours = any(
            parse_fingerprint(n.get("body", "")) or parse_reviewed_sha(n.get("body", ""))
            for n in notes
        )
        for note in notes:
            body = note.get("body") or ""
            fp = parse_fingerprint(body)
            if fp:
                state.fingerprints.add(fp)
            sha = parse_reviewed_sha(body)
            if sha:
                dated_shas.append((note.get("created_at", ""), sha))
            if not ours and note.get("position"):
                loc = _position_location(note["position"])
                if loc:
                    state.human_locations.add(loc)
    if dated_shas:
        state.last_sha = max(dated_shas)[1]  # created_at is ISO-8601, lexically sortable
    return state


def last_reviewed_sha(ctx: GitLabContext) -> str | None:
    """The most recent commit the agent has already reviewed on this MR, if any."""
    return existing_review_state(ctx).last_sha


def post_inline_comment(ctx: GitLabContext, finding: Finding, body: str, refs: dict) -> bool:
    """Post a diff-anchored discussion for ``finding``. Returns False if GitLab
    rejects the position (e.g. the line isn't part of the diff)."""
    position = {
        "position_type": "text",
        "base_sha": refs["base_sha"],
        "start_sha": refs["start_sha"],
        "head_sha": refs["head_sha"],
        "new_path": finding.file,
        "old_path": finding.file,
    }
    if finding.line:
        position["new_line"] = finding.line
    try:
        _api(
            ctx,
            "POST",
            f"projects/{ctx.project_id}/merge_requests/{ctx.mr_iid}/discussions",
            {"body": body, "position": position},
        )
        return True
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 422):  # unanchorable position
            return False
        raise


def post_general_note(ctx: GitLabContext, body: str) -> None:
    """Post a plain (non-anchored) MR note."""
    _api(
        ctx,
        "POST",
        f"projects/{ctx.project_id}/merge_requests/{ctx.mr_iid}/notes",
        {"body": body},
    )


# --- fingerprinting + dedup ----------------------------------------------

def fingerprint(finding: Finding, persona: str = "tech-lead") -> str:
    """Stable id for a finding, independent of line number so it dedupes across
    commits even when surrounding code shifts."""
    key = f"{persona}|{finding.file}|{finding.category.value}|{finding.title.strip().lower()}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def skip_reason(finding: Finding, state: ReviewState, persona: str = "tech-lead") -> str | None:
    """Return why a finding should be skipped, or None to post it."""
    if fingerprint(finding, persona) in state.fingerprints:
        return "duplicate"
    if finding.line and (finding.file, finding.line) in state.human_locations:
        return "human"
    return None


# --- scope resolution + rendering ----------------------------------------

def resolve_diff(ctx: GitLabContext, scope: str = "auto", last_sha: str | None = None) -> tuple[str, str]:
    """Return ``(scope_label, diff_text)``.

    ``scope`` is ``auto`` (first review -> full, else incremental), ``full``, or
    ``incremental``. ``last_sha`` may be passed to avoid a second API call; when
    None it is looked up as needed.
    """
    head = ctx.commit_sha
    if scope in ("auto", "incremental") and last_sha is None:
        last_sha = last_reviewed_sha(ctx)
    last = last_sha if scope in ("auto", "incremental") else None

    if scope != "full" and last and last != head:
        return (
            f"Incremental review — changes since {last[:8]}",
            git_diff(last, head, ctx.project_dir),
        )
    if scope == "incremental" and not last:
        return (
            f"Incremental review — commit {head[:8]}",
            git_diff(f"{head}^", head, ctx.project_dir),
        )

    base = ctx.base_sha or _merge_base(ctx) or f"{head}^"
    return "Full MR review", git_diff(base, head, ctx.project_dir)


def render_finding_comment(finding: Finding, sha: str, persona: str = "tech-lead") -> str:
    """Render one finding as an inline MR comment (with the hidden dedup marker)."""
    fp = fingerprint(finding, persona)
    loc = f"`{finding.file}`" + (f":{finding.line}" if finding.line else "")
    return "\n".join([
        f"<!-- augeo fp={fp} sha={sha} -->",
        f"**{_SEV_HEADING[finding.severity]} · {finding.category.value}** — {finding.title}",
        "",
        finding.detail,
        "",
        f"💡 **Suggestion:** {finding.suggestion}",
        "",
        f"<sub>{label_for(persona)} by augeo · {loc} · confidence "
        f"{finding.confidence:.0%}. Reply to discuss.</sub>",
    ])


def render_markdown(result: ReviewResult, scope_label: str, sha: str) -> str:
    """Render a whole ReviewResult as a single note — used for dry-run output."""
    lines = [
        f"<!-- augeo sha={sha} -->",
        "## 🤖 Review",
        f"_{scope_label} · commit `{sha[:8]}`_",
        "",
        f"**Verdict:** {_VERDICT_LABEL.get(result.verdict, result.verdict)}",
        "",
        result.summary,
    ]
    for severity in _SEV_ORDER:
        group = [f for f in result.findings if f.severity is severity]
        if not group:
            continue
        lines += ["", f"### {_SEV_HEADING[severity]} ({len(group)})"]
        for f in group:
            loc = f"`{f.file}`" + (f":{f.line}" if f.line else "")
            lines += [
                "",
                f"- **{f.title}** — {loc} · _{f.category.value}_ (confidence {f.confidence:.0%})",
                f"  - {f.detail}",
                f"  - 💡 {f.suggestion}",
            ]
    if not result.findings:
        lines += ["", "_No issues found._"]
    return "\n".join(lines)
