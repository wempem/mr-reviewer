"""Tool and response monitoring for the agent.

Strands invokes an agent's ``callback_handler`` for every streaming event: text
chunks, tool-use blocks, and whole messages appended to the conversation. This
module provides a callback handler that

  1. streams assistant text to stdout (like the default handler), and
  2. logs every tool call, tool result, and final response through the standard
     :mod:`logging` framework — so each run leaves an auditable trace.

Attach it with ``Agent(callback_handler=MonitoringCallbackHandler())``.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger("agent_demo.monitor")


def _short(value: Any, limit: int = 500) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


class MonitoringCallbackHandler:
    """Streams output and logs tool calls, tool results, and responses.

    Stateless across runs, so a single instance may be reused. Set
    ``stream=False`` to suppress stdout streaming (useful for evals / structured
    output) while still logging the structured events.
    """

    def __init__(self, stream: bool = True) -> None:
        self.stream = stream

    def __call__(self, **kwargs: Any) -> None:
        # 1. Stream assistant text to stdout as it is generated.
        data = kwargs.get("data")
        if data and self.stream:
            print(data, end="", flush=True)

        # 2. Log complete messages as they are appended to the conversation.
        message = kwargs.get("message")
        if not message:
            return
        role = message.get("role", "?")
        for block in message.get("content", []):
            if "toolUse" in block:
                tu = block["toolUse"]
                logger.info("TOOL_CALL name=%s input=%s", tu.get("name"), _short(tu.get("input")))
            elif "toolResult" in block:
                tr = block["toolResult"]
                logger.info(
                    "TOOL_RESULT status=%s content=%s",
                    tr.get("status"),
                    _short(tr.get("content")),
                )
            elif role == "assistant" and "text" in block:
                logger.debug("RESPONSE %s", _short(block["text"]))
