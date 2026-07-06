from contextlib import ExitStack

from strands import Agent
from strands.agent.conversation_manager import SlidingWindowConversationManager

from ..config import Settings, get_settings
from ..mcp.clients import load_mcp_clients
from ..models.providers import build_model
from ..monitoring import MonitoringCallbackHandler
from ..prompts.registry import load_prompt
from ..tools import ALL_TOOLS


def build_agent(
    settings: Settings | None = None,
    stack: ExitStack | None = None,
    stream: bool = True,
    prompt_name: str | None = None,
    tools: list | None = None,
) -> Agent:
    """Wire model + system prompt + tools (+ MCP) into an Agent.

    The monitoring callback handler logs every tool call and response. Set
    ``stream=False`` to suppress live stdout streaming (e.g. for structured
    output or evals) while keeping the structured logging.

    ``prompt_name`` overrides ``settings.prompt_name`` (e.g. ``"review"``), and
    ``tools`` overrides the default ``ALL_TOOLS`` registry — this lets a
    specialised agent (like the code reviewer) reuse all the wiring below.
    """
    settings = settings or get_settings()
    model = build_model(settings)
    system_prompt = load_prompt(prompt_name or settings.prompt_name, settings.prompt_version)
    tools = list(ALL_TOOLS if tools is None else tools)

    # MCP tools are only valid while the client context is open; the caller's
    # ExitStack keeps them alive for the agent's lifetime.
    if settings.enable_mcp and stack is not None:
        for client in load_mcp_clients():
            stack.enter_context(client)
            tools.extend(client.list_tools_sync())

    return Agent(
        model=model,
        system_prompt=system_prompt,
        tools=tools,
        callback_handler=MonitoringCallbackHandler(stream=stream),
        conversation_manager=SlidingWindowConversationManager(),
    )
