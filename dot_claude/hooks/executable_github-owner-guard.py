#!/usr/bin/env python3
"""PreToolUse hook: block GitHub writes to repositories the operator doesn't own.

Covers the GitHub MCP tools, gh, and git push. Blocks a write whose target the
hook can't read.

The hook sees only the command text. A write inside a script file gets past it.

An uncaught exception blocks the call, because settings.json sets onFailure to
"block".
"""

import json
import os
import sys

from github_owner_guard.mcp import check_mcp
from github_owner_guard.owners import Blocked
from github_owner_guard.shell import Shell
from shell_commands import simple_commands


def main() -> None:
    call = json.load(sys.stdin)
    tool, arguments = call["tool_name"], call["tool_input"]
    try:
        if tool == "Bash":
            shell = Shell(call["cwd"], os.environ.get("GH_REPO", ""))
            for words in simple_commands(arguments["command"]):
                shell.run(words)
        else:
            check_mcp(tool.removeprefix("mcp__github__"), arguments)
    except Blocked as blocked:
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": str(blocked),
                }
            },
            sys.stdout,
        )


if __name__ == "__main__":
    main()
