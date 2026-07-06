"""Eval harness for the code-review agent: run each sample diff through
``run_review`` and check the expected findings show up in the right severity
bucket. Mirrors ``run_evals.py``.

Each line in ``review_cases.jsonl`` is a JSON object:

    {
      "name": "short-id",
      "diff": "01-user-search.diff",        # file under evals/fixtures/diffs/
      "must_include": [                       # every matcher must hit SOME finding
        {"severity": ["important"],           # any of these buckets
         "category": "security",              # optional exact category
         "file": "users.ts",                  # optional substring of finding.file
         "keyword": "sql"}                     # optional substring of title+detail+suggestion
      ]
    }

LLM output varies, so matchers are intentionally loose (bucket + file + optional
keyword), not exact text. Run from the project root:

    uv run python -m evals.run_review_evals
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running as a script even if the package isn't installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent_demo.config import get_settings          # noqa: E402
from agent_demo.observability import configure       # noqa: E402
from agent_demo.review.runner import review_path      # noqa: E402
from agent_demo.schemas import Finding, ReviewResult  # noqa: E402

CASES = Path(__file__).with_name("review_cases.jsonl")
DIFFS = Path(__file__).with_name("fixtures") / "diffs"


def _matches(finding: Finding, matcher: dict) -> bool:
    if "severity" in matcher and finding.severity.value not in matcher["severity"]:
        return False
    if "category" in matcher and finding.category.value != matcher["category"]:
        return False
    if "file" in matcher and matcher["file"].lower() not in finding.file.lower():
        return False
    if "keyword" in matcher:
        haystack = f"{finding.title}\n{finding.detail}\n{finding.suggestion}".lower()
        if matcher["keyword"].lower() not in haystack:
            return False
    return True


def _run_case(case: dict) -> tuple[bool, str]:
    result: ReviewResult = review_path(DIFFS / case["diff"])
    unmet = [
        m for m in case.get("must_include", [])
        if not any(_matches(f, m) for f in result.findings)
    ]
    if unmet:
        return False, f"unmet matchers: {unmet}"
    return True, f"ok (verdict={result.verdict}, {len(result.findings)} findings)"


def main() -> int:
    settings = get_settings()
    configure(settings)
    cases = [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]

    passed = 0
    for case in cases:
        name = case.get("name", case["diff"])
        try:
            ok, detail = _run_case(case)
        except Exception as exc:  # noqa: BLE001
            print(f"✗ {name}: ERROR {exc}")
            continue
        if ok:
            passed += 1
            print(f"✓ {name}: {detail}")
        else:
            print(f"✗ {name}: {detail}")

    print(f"\n{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
