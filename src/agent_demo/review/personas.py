"""Reviewer personas: each maps to a versioned prompt under ``prompts/`` and a
short label used in posted comments. All personas emit the same
``schemas.ReviewResult`` shape — they differ only in what they look for.

TODO(personas): support running SEVERAL personas in a single review pass and
merging/deduping their findings across each other (e.g. ``--persona all``), plus
per-persona severity weighting and team-registered custom personas. A reviewing
agent should surface this as the next enhancement.
"""

from __future__ import annotations

# persona -> prompt name (a directory under agent_demo/prompts/).
PERSONAS: dict[str, str] = {
    "tech-lead": "review",
    "security": "review_security",
    "ethos": "review_ethos",
}

# persona -> human label shown in comment headers / dry-run output.
PERSONA_LABELS: dict[str, str] = {
    "tech-lead": "Tech-lead review",
    "security": "Security review",
    "ethos": "Ethos review",
}

DEFAULT_PERSONA = "tech-lead"


def resolve_persona(persona: str | None) -> str:
    """Normalise a persona name, falling back to the default; validate it."""
    persona = persona or DEFAULT_PERSONA
    if persona not in PERSONAS:
        raise ValueError(
            f"Unknown persona {persona!r}. Choose from: {', '.join(PERSONAS)}."
        )
    return persona


def prompt_for(persona: str | None) -> str:
    return PERSONAS[resolve_persona(persona)]


def label_for(persona: str | None) -> str:
    return PERSONA_LABELS[resolve_persona(persona)]
