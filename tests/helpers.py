"""Shared test helpers."""

import asyncio
import importlib
import os


def registered_tools(cadence: str) -> set[str]:
    """Reload the server with GUIDE_CADENCE=cadence and return registered tool names.

    The module is reloaded back to its default state afterward.
    """
    import guide_mcp.server as server

    previous = os.environ.get("GUIDE_CADENCE")
    os.environ["GUIDE_CADENCE"] = cadence
    try:
        server = importlib.reload(server)
        return {t.name for t in asyncio.run(server.mcp.list_tools())}
    finally:
        if previous is None:
            os.environ.pop("GUIDE_CADENCE", None)
        else:
            os.environ["GUIDE_CADENCE"] = previous
        importlib.reload(server)


def registered_prompts(cadence: str) -> set[str]:
    """Like registered_tools, but for MCP prompt names."""
    import guide_mcp.server as server

    previous = os.environ.get("GUIDE_CADENCE")
    os.environ["GUIDE_CADENCE"] = cadence
    try:
        server = importlib.reload(server)
        return {p.name for p in asyncio.run(server.mcp.list_prompts())}
    finally:
        if previous is None:
            os.environ.pop("GUIDE_CADENCE", None)
        else:
            os.environ["GUIDE_CADENCE"] = previous
        importlib.reload(server)
