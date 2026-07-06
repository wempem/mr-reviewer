import pytest

from agent_demo.review import gitlab
from agent_demo.review.gitlab import GitLabContext, ReviewState
from agent_demo.schemas import Category, Finding, ReviewResult, Severity


def _finding(**over):
    base = dict(
        severity=Severity.IMPORTANT,
        category=Category.SECURITY,
        file="src/routes/users.ts",
        line=19,
        title="SQL injection",
        detail="user input interpolated into query",
        suggestion="use a parameterized query",
        introduced=True,
        confidence=1.0,
    )
    base.update(over)
    return Finding(**base)


CI_ENV = {
    "CI_API_V4_URL": "https://gitlab.example.com/api/v4",
    "CI_PROJECT_ID": "42",
    "CI_MERGE_REQUEST_IID": "7",
    "GITLAB_TOKEN": "tok",
    "CI_COMMIT_SHA": "deadbeefcafebabe0000000000000000deadbeef",
    "CI_MERGE_REQUEST_DIFF_BASE_SHA": "0000ba5e",
    "CI_MERGE_REQUEST_TARGET_BRANCH_NAME": "main",
    "CI_PROJECT_DIR": "/builds/proj",
    "CI_PIPELINE_SOURCE": "merge_request_event",
}


# --- context --------------------------------------------------------------

def test_context_from_env():
    ctx = GitLabContext.from_env(CI_ENV)
    assert ctx.project_id == "42"
    assert ctx.mr_iid == "7"
    assert ctx.base_sha == "0000ba5e"
    assert ctx.can_post is True


def test_context_dry_run_without_token():
    ctx = GitLabContext.from_env({**CI_ENV, "GITLAB_TOKEN": ""})
    assert ctx.token is None
    assert ctx.can_post is False


# --- fingerprint + markers ------------------------------------------------

def test_fingerprint_stable_across_line_shift():
    a = gitlab.fingerprint(_finding(line=19))
    b = gitlab.fingerprint(_finding(line=27))  # same issue, moved line
    assert a == b


def test_fingerprint_differs_by_persona_and_title():
    assert gitlab.fingerprint(_finding(), "security") != gitlab.fingerprint(_finding(), "ethos")
    assert gitlab.fingerprint(_finding(title="A")) != gitlab.fingerprint(_finding(title="B"))


def test_finding_comment_carries_parseable_markers():
    body = gitlab.render_finding_comment(_finding(), "abc123def456", "security")
    assert gitlab.parse_fingerprint(body) == gitlab.fingerprint(_finding(), "security")
    assert gitlab.parse_reviewed_sha(body) == "abc123def456"
    assert "Security review" in body
    assert "💡" in body


def test_parse_helpers_absent():
    assert gitlab.parse_fingerprint("normal comment") is None
    assert gitlab.parse_reviewed_sha("normal comment") is None


# --- dedup ----------------------------------------------------------------

def test_skip_reason_duplicate():
    f = _finding()
    state = ReviewState(fingerprints={gitlab.fingerprint(f, "tech-lead")})
    assert gitlab.skip_reason(f, state, "tech-lead") == "duplicate"


def test_skip_reason_human_already_commented():
    f = _finding(file="src/a.ts", line=20)
    state = ReviewState(human_locations={("src/a.ts", 20)})
    assert gitlab.skip_reason(f, state) == "human"


def test_skip_reason_none_when_fresh():
    assert gitlab.skip_reason(_finding(), ReviewState()) is None


# --- existing_review_state parsing ---------------------------------------

def test_existing_review_state_parses_discussions(monkeypatch):
    ours_sha = gitlab.render_finding_comment(_finding(), "aaa111bbb222", "tech-lead")
    discussions = [
        # an agent comment: contributes a fingerprint + reviewed sha, NOT a human loc
        {"notes": [{"body": ours_sha, "created_at": "2026-01-02T00:00:00Z",
                    "position": {"new_path": "src/routes/users.ts", "new_line": 19}}]},
        # a human inline comment: contributes a human location
        {"notes": [{"body": "please rename this", "created_at": "2026-01-01T00:00:00Z",
                    "position": {"new_path": "src/lib/x.ts", "new_line": 5}}]},
    ]
    monkeypatch.setattr(gitlab, "_api", lambda ctx, method, path, data=None: discussions)
    state = gitlab.existing_review_state(GitLabContext.from_env(CI_ENV))

    assert gitlab.fingerprint(_finding(), "tech-lead") in state.fingerprints
    assert ("src/lib/x.ts", 5) in state.human_locations
    # the agent's own inline location must NOT count as human-provided feedback
    assert ("src/routes/users.ts", 19) not in state.human_locations
    assert state.last_sha == "aaa111bbb222"


# --- inline post ----------------------------------------------------------

def test_post_inline_builds_position(monkeypatch):
    sent = {}

    def fake_api(ctx, method, path, data=None):
        sent["path"] = path
        sent["data"] = data
        return {"id": 1}

    monkeypatch.setattr(gitlab, "_api", fake_api)
    ok = gitlab.post_inline_comment(
        GitLabContext.from_env(CI_ENV), _finding(line=19), "body",
        {"base_sha": "b", "start_sha": "s", "head_sha": "h"},
    )
    assert ok is True
    assert sent["path"].endswith("/discussions")
    pos = sent["data"]["position"]
    assert pos["new_path"] == "src/routes/users.ts"
    assert pos["new_line"] == 19
    assert (pos["base_sha"], pos["start_sha"], pos["head_sha"]) == ("b", "s", "h")


def test_post_inline_returns_false_on_unanchorable(monkeypatch):
    import urllib.error

    def boom(ctx, method, path, data=None):
        raise urllib.error.HTTPError(path, 422, "Unprocessable", {}, None)

    monkeypatch.setattr(gitlab, "_api", boom)
    ok = gitlab.post_inline_comment(
        GitLabContext.from_env(CI_ENV), _finding(), "body",
        {"base_sha": "b", "start_sha": "s", "head_sha": "h"},
    )
    assert ok is False


# --- scope resolution -----------------------------------------------------

def test_resolve_diff_full_on_first_review(monkeypatch):
    ctx = GitLabContext.from_env(CI_ENV)
    captured = {}
    # No prior review -> resolve_diff looks it up and finds nothing.
    monkeypatch.setattr(gitlab, "last_reviewed_sha", lambda c: None)
    monkeypatch.setattr(gitlab, "git_diff",
                        lambda base, head, cwd: captured.setdefault("range", (base, head)) or "D")
    label, _ = gitlab.resolve_diff(ctx, scope="auto", last_sha=None)
    assert label == "Full MR review"
    assert captured["range"] == ("0000ba5e", ctx.commit_sha)


def test_resolve_diff_incremental_with_prior_sha(monkeypatch):
    ctx = GitLabContext.from_env(CI_ENV)
    captured = {}
    monkeypatch.setattr(gitlab, "git_diff",
                        lambda base, head, cwd: captured.setdefault("range", (base, head)) or "D")
    label, _ = gitlab.resolve_diff(ctx, scope="auto", last_sha="1111prev")
    assert label.startswith("Incremental")
    assert captured["range"] == ("1111prev", ctx.commit_sha)


def test_resolve_diff_forced_full_ignores_prior_sha(monkeypatch):
    ctx = GitLabContext.from_env(CI_ENV)
    captured = {}
    monkeypatch.setattr(gitlab, "git_diff",
                        lambda base, head, cwd: captured.setdefault("range", (base, head)) or "D")
    label, _ = gitlab.resolve_diff(ctx, scope="full", last_sha="1111prev")
    assert label == "Full MR review"
    assert captured["range"] == ("0000ba5e", ctx.commit_sha)


# --- dry-run render (no MR) ----------------------------------------------

def test_render_markdown_groups_and_verdict():
    result = ReviewResult(
        findings=[_finding(severity=Severity.IMPORTANT),
                  _finding(severity=Severity.NIT, category=Category.STYLE, title="rename")],
        summary="mixed", verdict="request_changes",
    )
    note = gitlab.render_markdown(result, "Full MR review", "abc1234")
    assert "🔴 Important (1)" in note
    assert "🟡 Nit (1)" in note
    assert "Request changes" in note
    assert gitlab.parse_reviewed_sha(note) == "abc1234"


def test_personas_resolve_and_reject():
    from agent_demo.review.personas import prompt_for, resolve_persona

    assert prompt_for("security") == "review_security"
    assert prompt_for(None) == "review"  # default tech-lead
    with pytest.raises(ValueError):
        resolve_persona("cowboy")
