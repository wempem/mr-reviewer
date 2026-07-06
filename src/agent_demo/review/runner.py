"""Run a code review over a diff and return a structured ReviewResult."""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path

from ..config import get_settings
from ..runtime.agent import build_agent
from ..schemas import ReviewResult
from ..tools import REVIEW_TOOLS
from ..tools.review_tools import set_repo_root
from .diff import annotate_for_prompt, read_diff_input
from .personas import label_for, prompt_for, resolve_persona

REVIEW_PROMPT_NAME = "review"


def run_review(
    diff_text: str,
    repo_root: str | Path | None = None,
    persona: str | None = None,
) -> ReviewResult:
    """Review a unified diff and return the structured findings.

    ``repo_root`` (falling back to ``AGENT_REPO_ROOT``) lets the agent's
    read_file/grep tools pull surrounding context; omit it for diff-only review.
    ``persona`` selects the reviewer prompt (tech-lead | security | ethos).
    """
    settings = get_settings()
    set_repo_root(repo_root if repo_root is not None else settings.repo_root)

    with ExitStack() as stack:
        agent = build_agent(
            settings,
            stack=stack,
            stream=False,
            prompt_name=prompt_for(persona),
            tools=REVIEW_TOOLS,
        )
        return agent.structured_output(ReviewResult, annotate_for_prompt(diff_text))


def review_path(
    path: str | Path,
    repo_root: str | Path | None = None,
    persona: str | None = None,
) -> ReviewResult:
    """Convenience wrapper: read a diff file/directory, then review it."""
    return run_review(read_diff_input(path), repo_root=repo_root, persona=persona)


def review_gitlab_mr(scope: str = "auto", persona: str | None = None) -> int:
    """Review the current GitLab CI merge request and post inline comments.

    Reads the diff scope from CI env (full on first review, incremental on later
    commits), reviews it against the checked-out repo, and posts one inline
    (diff-anchored) comment per finding. Findings are deduped so the agent never
    repeats itself across commits and never re-raises something a human already
    commented on at the same line. Falls back to a dry-run print when no
    token/MR context is present. Returns 1 if the verdict is request_changes.
    """
    from . import gitlab  # local import keeps the CI stack off the common path

    persona = resolve_persona(persona)
    ctx = gitlab.GitLabContext.from_env()

    # Dry run (no MR/token): review and print the rendered note.
    if not ctx.can_post:
        scope_label, diff_text = gitlab.resolve_diff(ctx, scope=scope)
        if not diff_text.strip():
            print(f"{scope_label}: empty diff, nothing to review.")
            return 0
        result = run_review(diff_text, repo_root=ctx.project_dir, persona=persona)
        print(f"No GITLAB_TOKEN/MR context — dry run ({label_for(persona)}).\n")
        print(gitlab.render_markdown(result, scope_label, ctx.commit_sha))
        print("\n" + result.model_dump_json(indent=2))
        return 1 if result.verdict == "request_changes" else 0

    state = gitlab.existing_review_state(ctx)
    scope_label, diff_text = gitlab.resolve_diff(ctx, scope=scope, last_sha=state.last_sha)
    if not diff_text.strip():
        print(f"{scope_label}: empty diff, nothing to review.")
        return 0

    result = run_review(diff_text, repo_root=ctx.project_dir, persona=persona)
    refs = gitlab.get_diff_refs(ctx)

    posted = dup = human = unanchored = 0
    for finding in result.findings:
        reason = gitlab.skip_reason(finding, state, persona)
        if reason == "duplicate":
            dup += 1
            continue
        if reason == "human":
            human += 1
            continue
        body = gitlab.render_finding_comment(finding, ctx.commit_sha, persona)
        if gitlab.post_inline_comment(ctx, finding, body, refs):
            posted += 1
            state.fingerprints.add(gitlab.fingerprint(finding, persona))
        else:
            # Couldn't anchor to the diff (e.g. a context/pre-existing line):
            # post as a general MR note so the feedback isn't lost.
            gitlab.post_general_note(ctx, body)
            unanchored += 1

    print(
        f"{label_for(persona)} — {scope_label}: posted {posted} inline "
        f"({unanchored} un-anchored), skipped {dup} duplicate / {human} "
        f"already-raised-by-a-human. Verdict: {result.verdict}."
    )
    return 1 if result.verdict == "request_changes" else 0
