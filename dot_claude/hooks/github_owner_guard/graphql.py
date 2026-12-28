"""Mutations in GraphQL documents."""

import re
from collections.abc import Iterator

from shell_commands import UNKNOWN

from .owners import unreadable

# Mutations name node IDs, which hide the owner. These two only link issues and
# post no text.
ALLOWED_MUTATIONS = {"addBlockedBy", "removeBlockedBy"}


def mutations(query: str) -> Iterator[str]:
    """Yield the top-level field names of each mutation in a GraphQL document."""
    query = re.sub(
        r'"""(?:\\"""|.)*?"""|"(?:\\.|[^"\\])*+"|#[^\n]*', " ", query, flags=re.DOTALL
    )
    if not re.match(r"\s*(?:\{|(?:query|mutation|subscription|fragment)\b)", query):
        raise unreadable("Pass the GraphQL query as literal text: -f query='...'.")
    tokens = re.findall(rf"[\w{UNKNOWN}]+|\S", query)
    enclosing: list[str] = []
    operation = ""
    for token, following in zip(tokens, [*tokens[1:], ""], strict=True):
        if token in {"(", "[", "{"}:
            enclosing.append(token)
        elif token in {")", "]", "}"}:
            if enclosing:
                enclosing.pop()
            if token == "}" and not enclosing:
                operation = ""
        elif not enclosing:
            operation = operation or token
        elif (
            operation == "mutation"
            and enclosing == ["{"]
            and following != ":"
            and re.match(rf"[\w{UNKNOWN}]", token)
        ):
            yield token


def check_graphql(query: str) -> None:
    for mutation in mutations(query):
        if mutation not in ALLOWED_MUTATIONS:
            raise unreadable(
                "Use a gh subcommand or REST endpoint that names it, or ask the "
                "operator to run this GraphQL mutation."
            )
