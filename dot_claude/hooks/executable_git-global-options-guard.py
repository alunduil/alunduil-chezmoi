#!/usr/bin/env python3
"""PreToolUse hook: enforce the git permission rules despite global options.

Claude Code matches Bash rules against the command text, so
"Bash(git push*main*)" misses "git -C dir push origin main". This hook removes
the global options and applies the deny and ask rules from settings.json.

The shell parsing is best effort. It handles the commands Claude usually
writes, and a command can be written to evade it.

An uncaught exception blocks the command, because settings.json sets
onFailure to "block".
"""

import json
import pathlib
import re
import sys
from collections.abc import Iterator

SETTINGS = pathlib.Path(__file__).resolve().parent.parent / "settings.json"

# These take the next word as their value, unless written "--option=value".
OPTIONS_WITH_VALUE = {
    "-C",
    "-c",
    "--attr-source",
    "--config-env",
    "--git-dir",
    "--namespace",
    "--super-prefix",
    "--work-tree",
}

# Possessive quantifiers prevent exponential backtracking on unbalanced quotes.
SUBSTITUTION = r"\$\((?:[^()]|\([^()]*+\))*+\)|`[^`]*+`"
PIECE = rf""""(?:\\.|{SUBSTITUTION}|[^"\\])*+"|'[^']*+'|\\.|{SUBSTITUTION}|[^\s"'\\`;|&<>()]"""
WORD = rf"(?:{PIECE})++"
TOKEN = re.compile(
    rf"(?P<comment>\#[^\n]*)"
    rf"|(?P<redirect>(?:\d*[<>]+[&|]?|&>+)[ \t]*(?:{WORD})?)"
    rf"|(?P<word>{WORD})"
    rf"|(?P<separator>[;|&()\n])",
    re.DOTALL,
)
HEREDOC = re.compile(
    r"(?<!<)<<-?[ \t]*\\?([\"']?)(\w+)\1([^\n]*)\n.*?^[ \t]*\2[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


def substitutions(word: str) -> Iterator[str]:
    """Yield the contents of each command substitution outside single quotes."""
    for piece in re.findall(PIECE, word, re.DOTALL):
        if piece.startswith("'"):
            continue
        for substitution in re.findall(SUBSTITUTION, piece):
            opening = "`" if substitution.startswith("`") else "$("
            yield substitution[len(opening) : -1]


def simple_commands(script: str) -> Iterator[list[str]]:
    """Split a shell script into commands, each a list of words with their quotes.

    Includes commands inside substitutions. Omits redirections, comments, and
    heredoc bodies.
    """
    script = HEREDOC.sub(r"\3", script.replace("\\\n", " "))
    words: list[str] = []
    for token in TOKEN.finditer(script):
        if token["separator"]:
            yield words
            words = []
        elif word := token["word"]:
            words.append(word)
            for inner in substitutions(word):
                yield from simple_commands(inner)
    yield words


def skip_global_options(args: list[str]) -> list[str]:
    """Return git's arguments from the subcommand onward."""
    while args and args[0].startswith("-"):
        args = args[2 if args[0] in OPTIONS_WITH_VALUE else 1 :]
    return args


def without_global_options(words: list[str]) -> str | None:
    """Rewrite "git <options> <subcommand> ..." as "git <subcommand> ...".

    Return None if there is no git command with global options. Git may follow
    a wrapper such as timeout, or a variable assignment.
    """
    for i, word in enumerate(words):
        if word.rsplit("/", 1)[-1] != "git":
            continue
        args = words[i + 1 :]
        subcommand = skip_global_options(args)
        if subcommand and subcommand != args:
            return " ".join(["git", *subcommand])
    return None


def matches(rule: str, command: str) -> bool:
    """Test a command against a git rule, using Claude Code's wildcard syntax."""
    if not (rule.startswith("Bash(git") and rule.endswith(")")):
        return False
    pattern = re.sub(r"(?<=\S):\*$", " *", rule[len("Bash(") : -1])
    if pattern.endswith(" *") and pattern.count("*") == 1:
        # A lone trailing " *" also matches the command without arguments.
        return f"{command} ".startswith(pattern[:-1])
    regex = ".*".join(map(re.escape, pattern.split("*")))
    return re.fullmatch(regex, command, re.DOTALL) is not None


def decide(script: str, permissions: dict[str, list[str]]) -> tuple[str, str] | None:
    """Return the strictest decision and its rule, or None if no rule matches."""
    commands = [
        command
        for words in simple_commands(script)
        if (command := without_global_options(words))
    ]
    for decision in ("deny", "ask"):
        for rule in permissions.get(decision, []):
            if any(matches(rule, command) for command in commands):
                return decision, rule
    return None


def hook_response(decision: str, rule: str) -> dict[str, dict[str, str]]:
    """Build the PreToolUse output that carries a decision."""
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": f"The {decision} rule {rule} "
            "covers this command. Git's global options don't exempt it.",
        }
    }


def main() -> None:
    script = json.load(sys.stdin)["tool_input"]["command"]
    permissions = json.loads(SETTINGS.read_text())["permissions"]
    if result := decide(script, permissions):
        json.dump(hook_response(*result), sys.stdout)


if __name__ == "__main__":
    main()
