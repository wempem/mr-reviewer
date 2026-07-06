import pytest
from pydantic import ValidationError

from agent_demo.schemas import Category, Finding, ReviewResult, Severity


def _finding(**overrides) -> Finding:
    base = dict(
        severity=Severity.IMPORTANT,
        category=Category.SECURITY,
        file="src/routes/users.ts",
        line=20,
        title="SQL injection via string interpolation",
        detail="User input is concatenated into the query.",
        suggestion="Use a parameterized query.",
        introduced=True,
        confidence=0.95,
    )
    base.update(overrides)
    return Finding(**base)


def test_review_result_round_trips():
    result = ReviewResult(
        findings=[_finding()],
        summary="One critical security issue.",
        verdict="request_changes",
    )
    dumped = result.model_dump_json()
    restored = ReviewResult.model_validate_json(dumped)
    assert restored.findings[0].severity is Severity.IMPORTANT
    assert restored.verdict == "request_changes"


def test_severity_accepts_string_values():
    f = _finding(severity="pre_existing", introduced=False)
    assert f.severity is Severity.PRE_EXISTING
    assert f.introduced is False


def test_bad_severity_rejected():
    with pytest.raises(ValidationError):
        _finding(severity="blocker")


def test_confidence_bounds_enforced():
    with pytest.raises(ValidationError):
        _finding(confidence=1.5)


def test_bad_verdict_rejected():
    with pytest.raises(ValidationError):
        ReviewResult(findings=[], summary="x", verdict="lgtm")


def test_findings_default_empty():
    result = ReviewResult(summary="clean", verdict="approve")
    assert result.findings == []
