"""Command-line options and positional arguments."""

import dataclasses
from collections.abc import Collection
from typing import Self


@dataclasses.dataclass
class Arguments:
    """The options and positional arguments of a gh or git command."""

    options: list[tuple[str, str]]
    positionals: list[str]

    @classmethod
    def parse(cls, args: list[str], with_value: Collection[str]) -> Self:
        """Separate options from positional arguments."""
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
