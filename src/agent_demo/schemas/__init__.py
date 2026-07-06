from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Answer(BaseModel):
    """Structured response the agent must return."""

    summary: str = Field(description="One-sentence answer to the user's question.")
    confidence: float = Field(ge=0, le=1, description="0-1 confidence in the answer.")
    sources: list[str] = Field(default_factory=list, description="Tools or refs used.")


class Severity(str, Enum):
    """How a tech lead should treat a finding when reviewing a merge request."""

    NIT = "nit"                    # style / naming / minor readability — non-blocking
    IMPORTANT = "important"        # introduced bug that should block merge
    PRE_EXISTING = "pre_existing"  # real issue the MR did NOT introduce — informational


class Category(str, Enum):
    """What kind of problem a finding is."""

    SECURITY = "security"
    CORRECTNESS = "correctness"
    PERFORMANCE = "performance"
    MAINTAINABILITY = "maintainability"
    STYLE = "style"
    TESTING = "testing"


class Finding(BaseModel):
    """A single review comment, as a tech lead would leave on an MR."""

    severity: Severity
    category: Category
    file: str = Field(description="Path from the diff header (the b/ side).")
    line: int | None = Field(
        default=None, description="Line in the new file this refers to, if known."
    )
    title: str = Field(description="One-line summary of the issue.")
    detail: str = Field(description="What is wrong and why it matters.")
    suggestion: str = Field(description="Concrete fix the engineer can act on.")
    introduced: bool = Field(
        description="True if the issue is on an added (+) line; False means pre-existing."
    )
    confidence: float = Field(ge=0, le=1, description="0-1 confidence the finding is real.")


class ReviewResult(BaseModel):
    """The full review a tech lead returns for a merge request."""

    findings: list[Finding] = Field(default_factory=list)
    summary: str = Field(description="Overall tech-lead summary of the change.")
    verdict: Literal["approve", "comment", "request_changes"] = Field(
        description="request_changes if any Important finding exists; approve if clean."
    )
