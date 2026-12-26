"""Split shell scripts into commands, for the PreToolUse hooks.

The parsing is best effort. Deliberate evasion gets past it.
"""

import re
from collections.abc import Iterator

# Possessive quantifiers prevent exponential backtracking on unbalanced quotes.
# Python's regexes can't recurse, so this nests parentheses to a fixed depth.
PARENTHESES = r"\([^()]*+\)"
for _ in range(5):
    PARENTHESES = rf"\((?:[^()]|{PARENTHESES})*+\)"
SUBSTITUTION = rf"\${PARENTHESES}|`[^`]*+`"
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
    """Split a shell script into commands, and each command into words.

    Words keep their quotes. Includes commands inside substitutions. Omits
    redirections, comments, and heredoc bodies.
    """
    script = HEREDOC.sub(r"\3", script.replace("\\\n", " "))
    words: list[str] = []
    for token in TOKEN.finditer(script):
        if token["separator"]:
            yield words
            words = []
            continue
        if word := token["word"]:
            words.append(word)
        for inner in substitutions(word or token["redirect"] or ""):
            yield from simple_commands(inner)
    yield words
