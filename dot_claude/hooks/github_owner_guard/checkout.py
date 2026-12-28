"""Repositories that gh and git choose in a checkout."""

import pathlib
import subprocess

from .owners import repository_owner, url_owner


def git(directory: pathlib.Path, *args: str) -> list[str]:
    """Run a git query and return its lines, or none if it fails."""
    result = subprocess.run(
        ["git", "-C", directory, *args], capture_output=True, text=True, check=False
    )
    return result.stdout.splitlines() if result.returncode == 0 else []


def default_owners(directory: pathlib.Path) -> list[str | None]:
    """Return the owners of the repositories that gh may choose in a checkout."""
    urls: dict[str, str] = {}
    for line in git(
        directory, "config", "--get-regexp", r"^remote\..*\.(url|gh-resolved)$"
    ):
        key, _, value = line.partition(" ")
        remote, _, setting = key.rpartition(".")
        if setting == "url":
            urls[remote] = value
        else:
            # Set by "gh repo set-default". "base" means the remote itself.
            chosen = value if value != "base" else urls.get(remote, "")
            return [repository_owner(chosen)]
    # gh may choose any remote, such as a fork's upstream.
    return [owner for url in urls.values() if (owner := url_owner(url))]


def default_push_remote(directory: pathlib.Path) -> str:
    """Return the remote that git pushes to when the command names none."""
    branch = "".join(git(directory, "symbolic-ref", "--short", "HEAD"))
    for key in (
        f"branch.{branch}.pushRemote",
        "remote.pushDefault",
        f"branch.{branch}.remote",
    ):
        if remote := git(directory, "config", "--get", key):
            return remote[0]
    remotes = git(directory, "remote")
    return remotes[0] if len(remotes) == 1 else "origin"
