#!/usr/bin/env python3
"""PreToolUse hook: block GitHub writes to repositories the operator doesn't own.

Covers the GitHub MCP tools, and gh and git push in Bash. A write passes only
if the hook can read its target's owner and OWNERS contains it.

The hook sees only the command text. It misses a write inside a script that the
command runs.

An uncaught exception blocks the call, because settings.json sets onFailure to
"block".
"""

import dataclasses
import functools
import json
import os
import pathlib
import re
import subprocess
import sys
from collections.abc import Collection, Iterable, Iterator
from typing import Any, Self

from git_options import split_global_options
from shell_commands import UNKNOWN, expand, simple_commands

OWNERS = {"alunduil", "dungeon-studio", "qua-world"}

# These link issues and post no text, so they pass although their node IDs hide
# the owner. GitHub's docs don't say which role they need.
ALLOWED_MUTATIONS = {"addBlockedBy", "removeBlockedBy"}

# Every other subcommand of these groups counts as a write, which covers any
# that gh adds later.
READS = {
    "agent-task": {"list", "view"},
    "cache": {"list", "ls"},
    "discussion": {"list", "ls", "view"},
    "issue": {"list", "ls", "status", "view"},
    "label": {"list", "ls"},
    "pr": {"checkout", "checks", "co", "diff", "list", "ls", "status", "view"},
    "release": {"download", "list", "ls", "verify", "verify-asset", "view"},
    "repo": {
        *("clone", "gitignore", "license", "list", "ls"),
        *("read-dir", "read-file", "set-default", "view"),
    },
    "run": {"download", "list", "ls", "view", "watch"},
    "secret": {"list", "ls"},
    "variable": {"get", "list", "ls"},
    "workflow": {"list", "ls", "view"},
}

# "gh repo" subcommands with subcommands of their own.
NESTED_REPO_COMMANDS = {"autolink", "deploy-key"}

# Options that take a value.
API_OPTIONS = {
    *("-F", "-H", "-X", "-f", "-p", "-q", "-t"),
    *("--cache", "--field", "--header", "--hostname", "--input", "--jq"),
    *("--method", "--preview", "--raw-field", "--template"),
}
REPOSITORY_OPTIONS = {"-R", "--repo"}
# These change the linked issue too, which may belong to another repository.
LINK_OPTIONS = ("--add-blocking", "--add-sub-issue", "--blocking", "--parent")
PUSH_OPTIONS = {"-o", "--exec", "--push-option", "--receive-pack", "--repo"}

KEYWORDS = {"!", "do", "elif", "else", "if", "then", "until", "while", "{"}

NAME_REPOSITORY = (
    "Name the repository literally, without shell variables: --repo OWNER/REPO "
    "for gh, or repos/OWNER/REPO/... for gh api."
)
NAME_REMOTE = (
    "Name the checkout and remote literally: git -C DIRECTORY push REMOTE BRANCH."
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


@dataclasses.dataclass
class Arguments:
    """The options and positional arguments of a gh or git command."""

    options: list[tuple[str, str]]
    positionals: list[str]

    @classmethod
    def parse(cls, args: list[str], with_value: Collection[str]) -> Self:
        """Separate options from positional arguments, as gh and git do."""
        options: list[tuple[str, str]] = []
        positionals: list[str] = []
        rest = iter(args)
        for arg in rest:
            if arg == "--":
                positionals.extend(rest)
            elif arg.startswith("--"):
                name, equals, value = arg.partition("=")
                if not equals and name in with_value:
                    value = next(rest, "")
                options.append((name, value or "true"))
            elif arg.startswith("-"):
                for i, letter in enumerate(arg[1:], start=2):
                    if f"-{letter}" in with_value:
                        value = arg[i:].removeprefix("=") or next(rest, "")
                        options.append((f"-{letter}", value))
                        break
                    options.append((f"-{letter}", "true"))
            else:
                positionals.append(arg)
        return cls(options, positionals)

    def values(self, *names: str) -> list[str]:
        return [value for name, value in self.options if name in names]

    @property
    def asks_for_help(self) -> bool:
        # "gh repo edit -h URL" sets the homepage.
        return ("-h", "true") in self.options


def gh_command(args: list[str]) -> list[str]:
    """Return gh's positional arguments, before its other options are known.

    The values of those options are among them, but only after the subcommand.
    """
    return Arguments.parse(args, REPOSITORY_OPTIONS).positionals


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
                "GraphQL mutations name node IDs. Use a gh subcommand or REST "
                "endpoint that names the repository, or ask the operator to run "
                "this."
            )


def git(directory: pathlib.Path, *args: str) -> list[str]:
    """Run a git query and return its lines, or none if it fails."""
    result = subprocess.run(
        ["git", "-C", directory, *args], capture_output=True, text=True, check=False
    )
    return result.stdout.splitlines() if result.returncode == 0 else []


@functools.cache
def options_with_value(*command: str) -> set[str]:
    """Return the options of a gh command that take a value, from its help."""
    # "gh help" also gets past the wrapper that requires --draft.
    result = subprocess.run(
        ["gh", "help", *command],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "GH_NO_UPDATE_NOTIFIER": "1"},
    )
    # "-t, --title string   Supply a title" takes a value. A boolean has no type.
    found = re.findall(
        r"^ +(?:(-\w), )?(--[\w-]+) \S.*$", result.stdout, flags=re.MULTILINE
    )
    return {*REPOSITORY_OPTIONS, *(name for names in found for name in names if name)}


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


def with_xargs_input(words: list[str], start: int) -> list[str]:
    """Mark where xargs, whose arguments begin at start, puts its input."""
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
                GhCheck(self, gh_repo).check(group, args)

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
        """Return the URLs that a push to a remote, or to the default, can use."""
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


@dataclasses.dataclass
class GhCheck:
    """Checks one gh command."""

    shell: Shell
    gh_repo: str

    def check(self, group: str, args: list[str]) -> None:
        if group == "api":
            self.check_api(Arguments.parse(args, API_OPTIONS))
            return
        command = gh_command(args)
        if group not in READS or not command or command[0] in READS[group]:
            return
        subcommand = command[0]
        nested = group == "repo" and subcommand in NESTED_REPO_COMMANDS
        arguments = Arguments.parse(
            args, options_with_value(group, *command[: 2 if nested else 1])
        )
        if arguments.asks_for_help:
            return
        arguments.positionals.pop(0)
        if group == "repo":
            self.check_repo(subcommand, arguments)
        elif group in {"secret", "variable"} and (
            organizations := arguments.values("-o", "--org")
        ):
            check_owners(organizations)
        else:
            self.check_repository_item(subcommand, arguments)

    def check_current(self) -> None:
        """Check the repository that gh uses when the command names none."""
        if self.gh_repo:
            check_owner(repository_owner(self.gh_repo))
            return
        owners = [url_owner(url) for url in self.shell.remotes.values()]
        for directory in self.shell.directories:
            if directory is None:
                raise unreadable(NAME_REPOSITORY)
            owners += default_owners(directory)
        check_owners(owners or [None])

    def check_repo(self, subcommand: str, arguments: Arguments) -> None:
        """Check a "gh repo" command, which names its target by position."""
        if subcommand == "fork":
            # A fork writes to the named organization or the operator's account.
            check_owners(arguments.values("--org"))
            return
        named = arguments.values(*REPOSITORY_OPTIONS)
        if subcommand in NESTED_REPO_COMMANDS:
            if arguments.positionals[:1] in (["list"], ["ls"], ["view"]):
                return
        elif subcommand != "rename":
            named += arguments.positionals[:1]
        if not named:
            self.check_current()
        # A bare name means a repository in the operator's account.
        check_owners(
            repository_owner(repository)
            for repository in named
            if "/" in repository or UNKNOWN in repository
        )

    def check_repository_item(self, subcommand: str, arguments: Arguments) -> None:
        """Check a command that names its target with --repo or a URL."""
        positionals = arguments.positionals
        if subcommand == "develop" and arguments.values("-l", "--list"):
            return
        explicit = arguments.values(*REPOSITORY_OPTIONS)
        named = [*explicit, *arguments.values("--branch-repo")]
        if subcommand == "transfer":
            named += positionals[1:]
        linked = arguments.values(*LINK_OPTIONS)
        named += [word for word in [*positionals, *linked] if url_owner(word)]
        check_owners(map(repository_owner, named))
        if explicit:
            return
        if subcommand not in {"create", "new"} and positionals:
            # gh uses the repository in a URL argument instead of the current one.
            if url_owner(positionals[0]):
                return
            if positionals[0].startswith(UNKNOWN):
                # The variable can hold a URL.
                raise unreadable(NAME_REPOSITORY)
        self.check_current()

    def check_api(self, arguments: Arguments) -> None:
        endpoint = (arguments.positionals or [UNKNOWN])[0]
        endpoint = endpoint.removeprefix("https://api.github.com").lstrip("/")
        fields = arguments.values("-f", "-F", "--field", "--raw-field")
        body = arguments.values("--input")
        if endpoint == "graphql":
            queries = [f[len("query=") :] for f in fields if f.startswith("query=")]
            for query in queries if queries and not body else [""]:
                check_graphql(query)
            return
        methods = arguments.values("-X", "--method")
        default_method = "POST" if fields or body else "GET"
        if (methods or [default_method])[-1].upper() not in {"GET", "HEAD"}:
            self.check_rest_write(endpoint)

    def check_rest_write(self, endpoint: str) -> None:
        if match := re.match(r"(?:repos|orgs)/([^/?]+)", endpoint):
            if match[1] in {"{owner}", ":owner"}:
                self.check_current()
            else:
                check_owner(match[1])
        elif not re.match(r"(?:gists|markdown|notifications|user)(?:[/?]|$)", endpoint):
            raise unreadable(NAME_REPOSITORY)


def check_mcp(tool: str, arguments: dict[str, Any]) -> None:
    """Check a GitHub MCP call. A tool that isn't clearly a read is a write."""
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
