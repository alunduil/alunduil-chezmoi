"""The allowed owners, and how repository names and URLs identify an owner."""

import re
from collections.abc import Iterable

from shell_commands import UNKNOWN

OWNERS = {"alunduil", "dungeon-studio", "qua-world"}

NAME_REPOSITORY = (
    "Name the repository literally: --repo OWNER/REPO "
    "for gh, or repos/OWNER/REPO/... for gh api."
)


class Blocked(Exception):
    """A write that the hook must stop. The message tells Claude what to do."""


def unreadable(advice: str) -> Blocked:
    return Blocked(f"The hook can't tell which repository this writes to. {advice}")


def check_owner(owner: str | None, advice: str = NAME_REPOSITORY) -> None:
    """Raise Blocked unless the owner is known and allowed."""
    if not owner or UNKNOWN in owner:
        raise unreadable(advice)
    if owner.lower() not in OWNERS:
        raise Blocked(
            f"This writes to a GitHub repository owned by {owner}. Only the "
            "operator posts to other owners' repositories. Give the operator "
            "the text to post, or file an issue in the operator's own repository."
        )


def check_owners(owners: Iterable[str | None], advice: str = NAME_REPOSITORY) -> None:
    for owner in owners:
        check_owner(owner, advice)


def url_owner(url: str) -> str | None:
    """Return the owner in a github.com URL, or None for any other text."""
    match = re.search(r"(?:^|[/@.])github\.com(?::\d+)?[:/]+([^/\s]+)/", url, re.I)
    return match[1] if match else None


def repository_owner(repository: str) -> str | None:
    """Return the owner in [HOST/]OWNER/REPO or a URL."""
    if owner := url_owner(repository):
        return owner
    parts = repository.split("/")
    return parts[-2] if len(parts) in (2, 3) else None
