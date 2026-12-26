#!/usr/bin/env python3
"""PreToolUse hook: apply the git permission rules past git's global options.

Claude Code matches Bash rules against the command as written, so
"Bash(git push*main*)" misses "git -C dir push origin main". This hook drops
the options between "git" and its subcommand, then matches the result against
the deny and ask rules in the settings.json it's deployed beside.

Commands without global options are left to Claude Code's own matching. The
shell parsing is best effort: it catches the spellings Claude produces, not a
command written to evade it.

settings.json sets onFailure to "block", so an uncaught exception here blocks
the command.
"""

import json
import pathlib
import re
import sys
from collections.abc import Iterator

SETTINGS = pathlib.Path(__file__).resolve().parent.parent / "settings.json"

# Global options whose value is the next word. Each long one also accepts
# "--option=value", which is a single word.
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

# Possessive quantifiers keep an unbalanced quote from backtracking
# exponentially.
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


def simple_commands(script: str) -> Iterator[list[str]]:
    """Yield the words, quotes intact, of each command in a shell script.

    Includes commands inside substitutions; omits redirections, comments, and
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
            for piece in re.findall(PIECE, word, re.DOTALL):
                if not piece.startswith("'"):
                    for inner in re.findall(SUBSTITUTION, piece):
                        yield from simple_commands(
                            inner[1:-1] if inner[0] == "`" else inner[2:-1]
                        )
    yield words


def without_global_options(words: list[str]) -> str | None:
    """Rewrite "git <options> <subcommand> ..." as "git <subcommand> ...".

    None when the words hold no git command with global options. Looks past
    the first word so wrappers and leading assignments don't hide git.
    """
    for i, word in enumerate(words):
        rest = words[i + 1 :]
        if word.rsplit("/", 1)[-1] != "git" or not rest or rest[0][0] != "-":
            continue
        while rest and rest[0].startswith("-"):
            rest = rest[2 if rest[0] in OPTIONS_WITH_VALUE else 1 :]
        if rest:
            return " ".join(["git", *rest])
    return None


def matches(rule: str, command: str) -> bool:
    """Match a command against a rule as Claude Code does."""
    if not (rule.startswith("Bash(git") and rule.endswith(")")):
        return False
    pattern = re.sub(r"(?<=\S):\*$", " *", rule[len("Bash(") : -1])
    regex = ".*".join(map(re.escape, pattern.split("*")))
    if pattern.endswith(" *") and pattern.count("*") == 1:
        regex = re.escape(pattern[:-2]) + "( .*)?"
    return re.fullmatch(regex, command, re.DOTALL) is not None


def decide(script: str, permissions: dict[str, list[str]]) -> tuple[str, str] | None:
    """Return the strictest decision for a script, with the rule behind it."""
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


def main() -> None:
    script = json.load(sys.stdin)["tool_input"]["command"]
    permissions = json.loads(SETTINGS.read_text())["permissions"]
    if result := decide(script, permissions):
        decision, rule = result
        json.dump(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": f"Without git's global options, "
                    f"this command matches the {decision} rule {rule}.",
                }
            },
            sys.stdout,
        )


if __name__ == "__main__":
    main()
