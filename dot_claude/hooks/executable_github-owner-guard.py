#!/usr/bin/env python3
"""PreToolUse hook: block GitHub writes to repositories the operator doesn't own.

Covers the GitHub MCP tools, and gh and git push in Bash. A write passes only
if the hook can read its target's owner and OWNERS contains it.

The hook sees only the command text. It misses a write inside a script that the
command runs.

An uncaught exception blocks the call, because settings.json sets onFailure to
"block".
"""

import functools
import json
import os
import pathlib
import re
import subprocess
import sys
from collections.abc import Collection, Iterator
from typing import Any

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

# Options that take a value.
API_OPTIONS = {
    *("-F", "-H", "-X", "-f", "-p", "-q", "-t"),
    *("--cache", "--field", "--header", "--hostname", "--input", "--jq"),
    *("--method", "--preview", "--raw-field", "--template"),
}
# These change the linked issue too, which may belong to another repository.
LINK_OPTIONS = ("--add-blocking", "--add-sub-issue", "--blocking", "--parent")
GIT_OPTIONS = {
    *("-C", "-c", "--attr-source", "--config-env", "--git-dir"),
    *("--namespace", "--super-prefix", "--work-tree"),
}
PUSH_OPTIONS = {"-o", "--exec", "--push-option", "--receive-pack", "--repo"}

KEYWORDS = {"!", "do", "elif", "else", "if", "then", "until", "while", "{"}

NAME_REPOSITORY = (
    "Name the repository literally, without shell variables: --repo OWNER/REPO "
    "for gh, or repos/OWNER/REPO/... for gh api."
)
NAME_REMOTE = (
    "Name the checkout and remote literally: git -C DIRECTORY push REMOTE BRANCH."
)

Options = list[tuple[str, str]]


class Blocked(Exception):
    """A write that the hook must stop. The message tells Claude what to do."""


def unreadable(advice: str) -> Blocked:
    return Blocked(f"The hook can't tell which repository this writes to. {advice}")


def check(owner: str | None, advice: str = NAME_REPOSITORY) -> None:
    """Raise Blocked unless the owner is known and allowed."""
    if not owner or UNKNOWN in owner:
        raise unreadable(advice)
    if owner.lower() not in OWNERS:
        raise Blocked(
            f"This writes to a GitHub repository owned by {owner}. Only the "
            "operator posts to other owners' repositories. Give the operator "
            "the text to post, or file an issue in the operator's own repository."
        )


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


def parse(args: list[str], with_value: Collection[str]) -> tuple[Options, list[str]]:
    """Separate options from positional arguments, as gh and git do."""
    options: Options = []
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
    return options, positionals


def values(options: Options, *names: str) -> list[str]:
    return [value for name, value in options if name in names]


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
    return {"-R", "--repo", *(name for names in found for name in names if name)}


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
    """Follows a script's working directory and GH_REPO, and checks its writes."""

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
            _, target = parse(words[1:], ())
            self.directories += self.resolve(target[0] if target else "~")
            return
        for i, word in enumerate(words):
            program = word.rsplit("/", 1)[-1]
            if program == "xargs":
                words = with_xargs_input(words, i + 1)
            if program == "gh":
                self.check_gh(words[i + 1 :], self.assigned_gh_repo(words[:i]))
                return
            if program == "git":
                self.check_git(words[i + 1 :])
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

    def check_current(self, gh_repo: str) -> None:
        """Check the repository that gh uses when the command names none."""
        if gh_repo:
            check(repository_owner(gh_repo))
            return
        owners = [url_owner(url) for url in self.remotes.values()]
        for directory in self.directories:
            if directory is None:
                raise unreadable(NAME_REPOSITORY)
            owners += default_owners(directory)
        for found in owners or [None]:
            check(found)

    def check_gh(self, args: list[str], gh_repo: str) -> None:
        # gh also accepts --repo before the command.
        _, command = parse(args, {"-R", "--repo"})
        if command:
            start = args.index(command[0])
            args = [*args[start:], *args[:start]]
        if not args or "--help" in args:
            return
        group = args[0]
        if group == "api":
            self.check_api(args[1:], gh_repo)
        elif group == "repo":
            self.check_repo(args[1:], gh_repo)
        elif group in READS:
            self.check_group(group, args[1:], gh_repo)

    def check_repo(self, args: list[str], gh_repo: str) -> None:
        """Check a "gh repo" command, which names its target by position."""
        _, command = parse(args, {"-R", "--repo"})
        if command[:1] == ["set-default"] and len(command) > 1:
            self.gh_repo = command[1]
        if not command or command[0] in READS["repo"]:
            return
        depth = 2 if command[0] in {"autolink", "deploy-key"} else 1
        options, positionals = parse(args, options_with_value("repo", *command[:depth]))
        if ("-h", "true") in options:
            return
        subcommand, *positionals = positionals
        if subcommand == "fork":
            # A fork writes to the named organization or the operator's account.
            for organization in values(options, "--org"):
                check(organization)
            return
        named = values(options, "-R", "--repo")
        if subcommand in {"autolink", "deploy-key"}:
            if positionals[:1] in (["list"], ["ls"], ["view"]):
                return
        elif subcommand != "rename":
            named += positionals[:1]
        for repository in named:
            # A bare name means a repository in the operator's account.
            if "/" in repository or UNKNOWN in repository:
                check(repository_owner(repository))
        if not named:
            self.check_current(gh_repo)

    def check_group(self, group: str, args: list[str], gh_repo: str) -> None:
        """Check a gh command that names its target with --repo or a URL."""
        _, command = parse(args, {"-R", "--repo"})
        if not command or command[0] in READS[group]:
            return
        options, positionals = parse(args, options_with_value(group, command[0]))
        if ("-h", "true") in options:
            return
        subcommand, *positionals = positionals
        if subcommand == "develop" and values(options, "-l", "--list"):
            return
        if group in {"secret", "variable"} and (
            names := values(options, "-o", "--org")
        ):
            for organization in names:
                check(organization)
            return
        named = values(options, "-R", "--repo", "--branch-repo")
        if group == "issue" and subcommand == "transfer":
            named += positionals[1:]
        linked = values(options, *LINK_OPTIONS)
        named += [word for word in [*positionals, *linked] if url_owner(word)]
        for repository in named:
            check(repository_owner(repository))
        # gh uses the repository in a URL argument instead of the current one.
        explicit = values(options, "-R", "--repo")
        if subcommand not in {"create", "new"} and positionals:
            if url_owner(positionals[0]):
                return
            if positionals[0].startswith(UNKNOWN) and not explicit:
                # The variable can hold a URL.
                raise unreadable(NAME_REPOSITORY)
        if not explicit:
            self.check_current(gh_repo)

    def check_api(self, args: list[str], gh_repo: str) -> None:
        options, positionals = parse(args, API_OPTIONS)
        endpoint = positionals[0] if positionals else UNKNOWN
        endpoint = endpoint.removeprefix("https://api.github.com").lstrip("/")
        fields = values(options, "-f", "-F", "--field", "--raw-field")
        body = values(options, "--input")
        if endpoint == "graphql":
            queries = [f[len("query=") :] for f in fields if f.startswith("query=")]
            for query in queries if queries and not body else [""]:
                for mutation in mutations(query):
                    if mutation not in ALLOWED_MUTATIONS:
                        raise unreadable(
                            "GraphQL mutations name node IDs. Use a gh subcommand "
                            "or REST endpoint that names the repository, or ask "
                            "the operator to run this."
                        )
            return
        methods = values(options, "-X", "--method")
        method = methods[-1].upper() if methods else "POST" if fields or body else "GET"
        if method in {"GET", "HEAD"}:
            return
        if match := re.match(r"(?:repos|orgs)/([^/?]+)", endpoint):
            if match[1] in {"{owner}", ":owner"}:
                self.check_current(gh_repo)
            else:
                check(match[1])
        elif not re.match(r"(?:gists|markdown|notifications|user)(?:[/?]|$)", endpoint):
            raise unreadable(NAME_REPOSITORY)

    def check_git(self, args: list[str]) -> None:
        directories = self.directories
        while args and args[0].startswith("-"):
            option, equals, value = args[0].partition("=")
            args = args[1:]
            if option in GIT_OPTIONS and not equals:
                value, args = (args or [""])[0], args[1:]
            if option in {"-C", "--git-dir"}:
                directories = self.resolve(value)
        if args[:1] == ["remote"]:
            _, words = parse(args[1:], {"-m", "-t"})
            if words[:1] in (["add"], ["set-url"]) and len(words) > 2:
                self.remotes[words[1]] = words[2]
            return
        if args[:1] != ["push"]:
            return
        options, positionals = parse(args[1:], PUSH_OPTIONS)
        remote = [*positionals, *values(options, "--repo")][:1]
        if remote and (owner := url_owner(remote[0])):
            check(owner, NAME_REMOTE)
            return
        if remote and UNKNOWN in remote[0]:
            raise unreadable(NAME_REMOTE)
        if remote and re.search(r"[:/]|^\.$", remote[0]):
            # Any other URL or path isn't on GitHub.
            return
        urls: list[str] = []
        for directory in directories:
            if directory is None:
                raise unreadable(NAME_REMOTE)
            name = remote[0] if remote else default_push_remote(directory)
            if name in self.remotes:
                urls.append(self.remotes[name])
            else:
                urls += git(directory, "remote", "get-url", "--push", "--all", name)
        if not urls:
            raise unreadable(NAME_REMOTE)
        for url in urls:
            if UNKNOWN in url or url_owner(url):
                check(url_owner(url), NAME_REMOTE)


def check_mcp(tool: str, arguments: dict[str, Any]) -> None:
    """Check a GitHub MCP call. A tool that isn't clearly a read is a write."""
    if re.match(r"(?:get|list|search)_", tool) or tool.endswith("_read"):
        return
    if tool in {"create_repository", "fork_repository"}:
        # Without an organization, these write to the operator's own account.
        if organization := arguments.get("organization"):
            check(organization)
        return
    check(arguments.get("owner"), "Pass the owner argument.")
    if parent_owner := arguments.get("parent_owner"):
        check(parent_owner)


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
