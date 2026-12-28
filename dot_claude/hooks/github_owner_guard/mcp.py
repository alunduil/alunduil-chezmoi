"""Checks on GitHub MCP tools."""

import re
from typing import Any

from .owners import check_owner


def check_mcp(tool: str, arguments: dict[str, Any]) -> None:
    """Check a GitHub MCP call. A tool is a write unless its name says it reads."""
    if re.match(r"(?:get|list|search)_", tool) or tool.endswith("_read"):
        return
    if tool in {"create_repository", "fork_repository"}:
        # Without an organization, these write to the operator's own account.
        if organization := arguments.get("organization"):
            check_owner(organization)
        return
    check_owner(arguments.get("owner"), "Pass the owner argument.")
    if parent_owner := arguments.get("parent_owner"):
        check_owner(parent_owner)
