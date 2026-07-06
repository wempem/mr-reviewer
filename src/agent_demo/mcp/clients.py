import json
from pathlib import Path

from mcp import StdioServerParameters, stdio_client
from strands.tools.mcp import MCPClient

_CONFIG = Path(__file__).with_name("servers.json")


def load_mcp_clients() -> list[MCPClient]:
    """Build an MCPClient for each enabled server in servers.json.

    The returned clients are NOT connected yet — the caller must enter each
    one's context (e.g. via an ExitStack) and keep it open, because MCP tools
    are only valid while the client's connection is live.
    """
    if not _CONFIG.exists():
        return []
    data = json.loads(_CONFIG.read_text())
    clients = []
    for _name, cfg in data.get("mcpServers", {}).items():
        if not cfg.get("enabled", True):
            continue
        params = StdioServerParameters(
            command=cfg["command"], args=cfg.get("args", []), env=cfg.get("env") or None
        )
        clients.append(MCPClient(lambda p=params: stdio_client(p)))  # bind per-iter
    return clients
