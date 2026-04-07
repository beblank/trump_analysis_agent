"""
MCP (Model Context Protocol) toolset integration for macro_news_agent_api.

This module provides scaffolding for connecting to MCP servers (calendar,
task manager, notes) via ADK's MCPToolset. Currently deferred — the core
multi-agent system ships without MCP, and these will be activated when
MCP server endpoints are configured via environment variables.

Usage:
    Set these env vars to enable MCP tools:
        MCP_CALENDAR_URL   — SSE endpoint for Google Calendar MCP server
        MCP_TASKMANAGER_URL — SSE endpoint for task manager MCP server
        MCP_NOTES_URL      — SSE endpoint for notes MCP server
"""

import os
import logging

logger = logging.getLogger(__name__)

# MCP server endpoints (empty = disabled)
MCP_CALENDAR_URL = os.environ.get("MCP_CALENDAR_URL", "")
MCP_TASKMANAGER_URL = os.environ.get("MCP_TASKMANAGER_URL", "")
MCP_NOTES_URL = os.environ.get("MCP_NOTES_URL", "")


def get_mcp_tools() -> list:
    """Return a list of MCPToolset instances for any configured MCP servers.

    Returns an empty list if no MCP servers are configured, allowing the
    agent to function without MCP tools.
    """
    tools = []

    # Only attempt MCP imports if at least one URL is configured
    configured_urls = [
        ("calendar", MCP_CALENDAR_URL),
        ("taskmanager", MCP_TASKMANAGER_URL),
        ("notes", MCP_NOTES_URL),
    ]

    active = [(name, url) for name, url in configured_urls if url]
    if not active:
        logger.info("No MCP server URLs configured — MCP tools disabled.")
        return tools

    try:
        from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset
        from google.adk.tools.mcp_tool.mcp_session_manager import SseConnectionParams

        for name, url in active:
            try:
                toolset = MCPToolset(
                    connection_params=SseConnectionParams(
                        server_params={"url": url},
                    ),
                )
                tools.append(toolset)
                logger.info("MCP toolset connected: %s → %s", name, url)
            except Exception as e:
                logger.warning("Failed to connect MCP toolset '%s': %s", name, e)

    except ImportError:
        logger.warning(
            "MCP dependencies not available (google.adk.tools.mcp_tool). "
            "Install 'mcp' package to enable MCP tools."
        )

    return tools
