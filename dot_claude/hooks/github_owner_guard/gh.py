"""Checks on gh commands."""

import dataclasses
import functools
import os
import pathlib
import re
import subprocess

from shell_commands import UNKNOWN

from .arguments import Arguments
from .checkout import default_owners
from .graphql import check_graphql
from .owners import (
    NAME_REPOSITORY,
    check_owner,
    check_owners,
    repository_owner,
    unreadable,
    url_owner,
)

# Any other subcommand of these groups counts as a write.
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

NESTED_REPO_COMMANDS = {"autolink", "deploy-key"}

# Options that take a value.
API_OPTIONS = {
    *("-F", "-H", "-X", "-f", "-p", "-q", "-t"),
    *("--cache", "--field", "--header", "--hostname", "--input", "--jq"),
    *("--method", "--preview", "--raw-field", "--template"),
}
REPOSITORY_OPTIONS = {"-R", "--repo"}
# These also change the linked issue, which can be in another repository.
LINK_OPTIONS = ("--add-blocking", "--add-sub-issue", "--blocking", "--parent")


def gh_command(args: list[str]) -> list[str]:
    """Return gh's arguments without options.

    The result includes the values of options other than --repo.
    """
    return Arguments.parse(args, REPOSITORY_OPTIONS).positionals


@functools.cache
def options_with_value(*command: str) -> set[str]:
    """Return the options of a gh command that take a value, from its help."""
    # The gh wrapper rejects "gh pr create --help" without --draft.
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


@dataclasses.dataclass
class GhCheck:
    """Checks one gh command."""

    directories: list[pathlib.Path | None]
    remotes: dict[str, str]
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
        owners = [url_owner(url) for url in self.remotes.values()]
        for directory in self.directories:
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
