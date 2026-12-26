"""Separate git's global options from its subcommand, for the PreToolUse hooks."""

# These take the next word as their value, unless written "--option=value".
WITH_VALUE = {
    "-C",
    "-c",
    "--attr-source",
    "--config-env",
    "--git-dir",
    "--namespace",
    "--super-prefix",
    "--work-tree",
}


def split_global_options(args: list[str]) -> tuple[list[tuple[str, str]], list[str]]:
    """Return git's global options, and its arguments from the subcommand onward."""
    options: list[tuple[str, str]] = []
    while args and args[0].startswith("-"):
        option, equals, value = args[0].partition("=")
        args = args[1:]
        if option in WITH_VALUE and not equals:
            value, args = (args or [""])[0], args[1:]
        options.append((option, value))
    return options, args
