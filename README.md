# agent-demo

A production-shaped [Strands Agents](https://github.com/strands-agents) project
that talks to **xAI (Grok)** by default, with MCP tools, structured output, an
agentic tool loop, evals, and tool/response monitoring.

## Layout

```
src/agent_demo/
  config.py            typed, env-driven settings (pydantic-settings)
  observability.py     logging + optional OTEL tracing
  monitoring.py        callback handler: streams text, logs tool calls/results
  models/providers.py  picks xai / bedrock / anthropic / openai
  tools/               @tool functions + ALL_TOOLS registry
  mcp/                 MCPClient list from servers.json
  prompts/             versioned system prompts + loader
  schemas/             pydantic models for structured output
  runtime/             build_agent(), agentic loop, REPL/one-shot session
tests/                 tool + prompt unit tests
evals/                 cases.jsonl + run_evals.py
```

## Setup

```bash
cp .env.example .env      # then paste your XAI_API_KEY
uv sync --extra dev       # add --extra anthropic if you switch providers
```

## Run

```bash
uv run agent-demo "What is 42 * (3 + 1) / 2?"   # one-shot
uv run agent-demo                                # interactive REPL
```

Tool calls and results are logged to stderr as the agent runs (set
`AGENT_LOG_LEVEL=DEBUG` to also log assistant text).

## xAI (Grok) provider

Grok's API is OpenAI-compatible, so the agent reaches it through Strands'
`OpenAIModel` pointed at `https://api.x.ai/v1` (`models/providers.py`). To use a
different Grok model, set `AGENT_MODEL_ID` (e.g. `grok-4`, `grok-3-mini`). To
switch providers entirely, set `AGENT_PROVIDER=bedrock|anthropic|openai`.

## Structured output

`runtime/loop.py::run_structured()` returns a validated `schemas.Answer`
pydantic instance instead of free text — Strands drives the model to emit
matching JSON.

## Code review

`agent-demo review` reviews a git diff the way a tech lead reviews a merge
request, returning structured findings bucketed into three severities:
**important** (introduced bugs that should block merge), **nit** (minor,
non-blocking), and **pre_existing** (real issues the diff didn't introduce).

```bash
uv run agent-demo review path/to/change.diff            # one diff
uv run agent-demo review evals/fixtures/diffs/           # a directory of *.diff
uv run agent-demo review change.diff --repo-root ../app  # let it read the repo
```

Output is a structured `schemas.ReviewResult` JSON (findings + summary +
verdict). With `--repo-root` (or `AGENT_REPO_ROOT`) pointed at a checked-out
repo, the agent can `read_file`/`grep`/`list_dir` for context beyond the hunk —
which sharpens the introduced-vs-pre-existing call. The reviewer lives in
`review/` (diff parsing + `run_review`), uses the `prompts/review/` prompt and
`tools/review_tools.py`, and is graded by `evals/run_review_evals.py`.

### GitLab merge requests

`.gitlab-ci.yml` runs the reviewer on every merge request via
`agent-demo review-mr`. It fires on MR creation and on each subsequent push to
the source branch (both are `merge_request_event` pipelines), and posts each
finding as an **inline diff comment** on the MR.

- **Scope** — the **first** review covers the whole MR diff (`base..HEAD`); each
  **later commit** is re-reviewed incrementally (`last-reviewed..HEAD`). The
  last-reviewed commit is remembered in a hidden marker on the agent's comments,
  so scope resolution is stateless (`review/gitlab.py`).
- **No duplicate comments** — every agent comment carries a fingerprint of its
  finding (file + category + title, line-independent), so the agent never repeats
  itself across commits.
- **No stepping on humans** — a finding is suppressed when a human has already
  commented on the same file+line; the agent won't re-raise feedback someone
  already gave.

The checkout is passed as the repo root, so the file-read tools work against the
real code. Set two masked CI variables: `XAI_API_KEY` (model) and `GITLAB_TOKEN`
(a token with `api` scope so the job can post comments).

### Personas

Three reviewer personas select different prompts (all emit the same
`ReviewResult`): `tech-lead` (default), `security` (threat-focused), and `ethos`
(craftsmanship / consistency / tests). Choose one with `--persona` or
`AGENT_REVIEW_PERSONA`:

```bash
agent-demo review diffs/03-payment-gateway.diff --persona security
agent-demo review-mr --persona ethos
agent-demo review-mr --scope full        # dry run without a token: prints the review
```

> **TODO(personas):** run multiple personas in one pass and merge/dedupe across
> them (`--persona all`), with per-persona severity weighting. Surfaced in
> `review/personas.py` for a reviewing agent to pick up.

## Tests & evals

```bash
uv run pytest              # unit tests (no API calls)
uv run python -m evals.run_evals   # end-to-end evals (needs XAI_API_KEY)
```

## Conventions

- Every package dir has an `__init__.py`.
- Add new tools to `tools/__init__.py::ALL_TOOLS`.
- **Never edit a published prompt version** — copy it to a new
  `prompts/system/vX.Y.Z.md` and bump. See `prompts/README.md`.
