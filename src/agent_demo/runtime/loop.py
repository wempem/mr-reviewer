from contextlib import ExitStack

from ..config import get_settings
from ..schemas import Answer
from .agent import build_agent


def run_agentic(prompt: str) -> str:
    """Full tool-using loop. Returns the final text; streams to stdout as it goes."""
    with ExitStack() as stack:
        agent = build_agent(get_settings(), stack=stack)
        result = agent(prompt)          # model <-> tool-call loop runs internally
        return str(result)


def run_structured(prompt: str) -> Answer:
    """Same loop, but coerce the final answer into a validated pydantic model.

    Strands drives the model to emit JSON matching the schema and returns an
    instance — no manual parsing or retry logic needed.
    """
    with ExitStack() as stack:
        agent = build_agent(get_settings(), stack=stack, stream=False)
        return agent.structured_output(Answer, prompt)
