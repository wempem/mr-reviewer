"""Minimal eval harness: run cases.jsonl through the agent and check expectations.

Each line in cases.jsonl is a JSON object:

    {
      "name": "short-id",
      "prompt": "...",
      "mode": "agentic" | "structured",     # default: agentic
      "expect_contains": ["substr", ...]     # optional, case-insensitive
    }

A fresh agent is built per case so conversation history never leaks between
cases. Run from the project root:

    uv run python -m evals.run_evals
"""

from __future__ import annotations

import json
import sys
from contextlib import ExitStack
from pathlib import Path

# Allow running as a script even if the package isn't installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent_demo.config import get_settings          # noqa: E402
from agent_demo.observability import configure       # noqa: E402
from agent_demo.runtime.agent import build_agent     # noqa: E402
from agent_demo.schemas import Answer                 # noqa: E402

CASES = Path(__file__).with_name("cases.jsonl")


def _missing(text: str, expectations: list[str]) -> list[str]:
    return [e for e in expectations if e.lower() not in text.lower()]


def _run_case(settings, case: dict) -> tuple[bool, str]:
    mode = case.get("mode", "agentic")
    with ExitStack() as stack:
        agent = build_agent(settings, stack=stack, stream=False)
        if mode == "structured":
            result: Answer = agent.structured_output(Answer, case["prompt"])
            text = result.model_dump_json()
        else:
            text = str(agent(case["prompt"]))
    missing = _missing(text, case.get("expect_contains", []))
    return (not missing, f"missing {missing}" if missing else "ok")


def main() -> int:
    settings = get_settings()
    configure(settings)
    cases = [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]

    passed = 0
    for case in cases:
        name = case.get("name", case["prompt"][:40])
        try:
            ok, detail = _run_case(settings, case)
        except Exception as exc:  # noqa: BLE001
            print(f"✗ {name}: ERROR {exc}")
            continue
        if ok:
            passed += 1
            print(f"✓ {name}")
        else:
            print(f"✗ {name}: {detail}")

    print(f"\n{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
