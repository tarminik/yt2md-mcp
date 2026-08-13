"""SDK boundary: the server must build and serve its tools on the installed MCP SDK.

Every other test here is a pure unit test that never imports `mcp`, which is how an
SDK major shipped a ModuleNotFoundError straight to users while the local lockfile
kept the suite green. This file runs a real MCP session in-process against the
server object: no network, no subprocess.
"""

from __future__ import annotations

import asyncio

from mcp import Client

from yt2md_mcp import __version__
from yt2md_mcp.server import main, server

EXPECTED_TOOLS = {"get_video_info", "get_transcript", "list_channel_videos"}


def _snapshot():
    """(server_info, instructions, {tool name: Tool}) from a live in-process session."""

    async def go():
        async with Client(server) as client:
            listing = await client.list_tools()
            return client.server_info, client.instructions, {t.name: t for t in listing.tools}

    return asyncio.run(go())


def test_tools_are_registered_with_their_schemas():
    _, _, tools = _snapshot()
    assert set(tools) == EXPECTED_TOOLS
    assert all(t.description for t in tools.values()), "docstrings must reach the client"

    info = tools["get_video_info"].input_schema
    assert set(info["properties"]) == {"url"}
    assert info["required"] == ["url"]

    transcript = tools["get_transcript"].input_schema
    assert set(transcript["properties"]) == {"url", "language"}
    assert transcript["required"] == ["url"]

    channel = tools["list_channel_videos"].input_schema
    assert set(channel["properties"]) == {"channel_url", "limit"}
    assert channel["required"] == ["channel_url"]
    assert channel["properties"]["limit"]["default"] == 15


def test_server_identity_and_instructions_reach_the_client():
    info, instructions, _ = _snapshot()
    assert info is not None
    assert info.name == "yt2md"
    # v1 filled this from the SDK's own version; v2 leaves it empty unless passed.
    assert info.version == __version__
    assert instructions and "get_transcript" in instructions


def test_console_script_target_exists():
    # pyproject's [project.scripts] resolves to yt2md_mcp.server:main.
    assert callable(main)
