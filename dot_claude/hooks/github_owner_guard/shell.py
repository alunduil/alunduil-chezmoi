"""Checks on shell scripts."""

import os
import pathlib
import re

from git_options import split_global_options
from shell_commands import UNKNOWN, expand

from .arguments import Arguments
from .checkout import default_push_remote, git
from .gh import GhCheck, gh_command
from .owners import check_owner, check_owners, unreadable, url_owner

PUSH_OPTIONS = {"-o", "--exec", "--push-option", "--receive-pack", "--repo"}

KEYWORDS = {"!", "do", "elif", "else", "if", "then", "until", "while", "{"}

NAME_REMOTE = (
    "Name the checkout and remote literally: git -C DIRECTORY push REMOTE BRANCH."
)


def with_xargs_input(words: list[str], start: int) -> list[str]:
    """Add UNKNOWN to the words wherever xargs puts its input.

    start is the index of the first argument to xargs.
    """
    for i, word in enumerate(words[start:], start):
        if word.startswith("-I"):
            placeholder = word[2:] or words[i + 1]
            return [
                *words[: i + 1],
                *(w.replace(placeholder, UNKNOWN) for w in words[i + 1 :]),
            ]
        if word in {"gh", "git"}:
            break
    return [*words, UNKNOWN]


class Shell:
    """Follows a script's working directory and repositories, and checks its writes."""

    def __init__(self, directory: str, gh_repo: str = "") -> None:
        # Subshells and conditions make the current directory uncertain, so
        # keep every candidate. None is a directory the hook can't determine.
        self.directories: list[pathlib.Path | None] = [pathlib.Path(directory)]
        self.gh_repo = gh_repo
        # Remotes that the script adds or changes.
        self.remotes: dict[str, str] = {}

    def run(self, words: list[str]) -> None:
        """Check one simple command, and record its effect on later ones."""
        words = [expand(word) for word in words]
        while words and words[0] in KEYWORDS:
            words = words[1:]
        if not words or words[0] in {"echo", "printf"}:
            return
        if words[0] in {"cd", "pushd"}:
            target = Arguments.parse(words[1:], ()).positionals
            self.directories += self.resolve(target[0] if target else "~")
            return
        for i, word in enumerate(words):
            program = word.rsplit("/", 1)[-1]
            if program == "xargs":
                words = with_xargs_input(words, i + 1)
            if program == "gh":
                self.run_gh(words[i + 1 :], self.assigned_gh_repo(words[:i]))
                return
            if program == "git":
                self.run_git(words[i + 1 :])
                return
        if words[0] == "export" or all(re.match(r"\w+=", word) for word in words):
            self.gh_repo = self.assigned_gh_repo(words)

    def resolve(self, target: str) -> list[pathlib.Path | None]:
        """Return the directories that a path can mean."""
        if UNKNOWN in target:
            return [None]
        path = pathlib.Path(os.path.expanduser(target))
        found = [d / path for d in self.directories if d and (d / path).is_dir()]
        return [*found] or [None]

    def assigned_gh_repo(self, words: list[str]) -> str:
        assigned = [w[len("GH_REPO=") :] for w in words if w.startswith("GH_REPO=")]
        return assigned[-1] if assigned else self.gh_repo

    def run_gh(self, args: list[str], gh_repo: str) -> None:
        if "--help" in args:
            return
        match gh_command(args):
            case ["repo", "set-default", repository, *_]:
                self.gh_repo = repository
            case [group, *_]:
                # gh also accepts --repo before the group.
                start = args.index(group)
                args = [*args[start + 1 :], *args[:start]]
                GhCheck(self.directories, self.remotes, gh_repo).check(group, args)

    def run_git(self, args: list[str]) -> None:
        options, args = split_global_options(args)
        directories = self.directories
        for option, value in options:
            if option in {"-C", "--git-dir"}:
                directories = self.resolve(value)
        match args:
            case ["remote", *rest]:
                self.record_remote(rest)
            case ["push", *rest]:
                self.check_push(Arguments.parse(rest, PUSH_OPTIONS), directories)

    def record_remote(self, args: list[str]) -> None:
        match Arguments.parse(args, {"-m", "-t"}).positionals:
            case ["add" | "set-url", name, url, *_]:
                self.remotes[name] = url

    def check_push(
        self, arguments: Arguments, directories: list[pathlib.Path | None]
    ) -> None:
        targets = [*arguments.positionals, *arguments.values("--repo")]
        remote = targets[0] if targets else None
        if remote is not None:
            if owner := url_owner(remote):
                check_owner(owner, NAME_REMOTE)
                return
            if UNKNOWN in remote:
                raise unreadable(NAME_REMOTE)
            if re.search(r"[:/]|^\.$", remote):
                # Any other URL or path isn't on GitHub.
                return
        urls = self.push_urls(directories, remote)
        if not urls:
            raise unreadable(NAME_REMOTE)
        check_owners(
            (url_owner(url) for url in urls if UNKNOWN in url or url_owner(url)),
            NAME_REMOTE,
        )

    def push_urls(
        self, directories: list[pathlib.Path | None], remote: str | None
    ) -> list[str]:
        """Return the URLs that the push can use.

        Without a remote, use git's default for each directory.
        """
        urls: list[str] = []
        for directory in directories:
            if directory is None:
                raise unreadable(NAME_REMOTE)
            name = default_push_remote(directory) if remote is None else remote
            if name in self.remotes:
                urls.append(self.remotes[name])
            else:
                urls += git(directory, "remote", "get-url", "--push", "--all", name)
        return urls
