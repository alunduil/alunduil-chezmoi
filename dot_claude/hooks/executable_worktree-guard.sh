#!/usr/bin/env bash
# PreToolUse hook: Claude works only in its session's own worktree, so
# `git worktree add` in a Bash call is blocked. settings.json's
# blockWritesOutsideWorkingDirectories covers the file-editing tools and
# removes EnterWorktree.
#
# Exit 0 = allow; exit 2 = block (per Claude Code's hook protocol).
# Other non-zero is non-blocking, so parse failures exit 2 explicitly
# to fail closed.
#
# This reads command text: a script that adds a worktree itself passes.

set -euo pipefail

block() {
  printf '%s\n' "$@" >&2
  exit 2
}

command="$(jq -r '.tool_input.command // ""')" ||
  block 'worktree-guard: failed to parse PreToolUse JSON'

# Join continuation lines, so an option and its value sit on one line.
command="${command//$'\\\n'/ }"

# Matching only where a command can start lets commit messages and searches
# mention the phrase.
blank=$'[ \t]+'
word=$'("[^"]*"|\'[^\']*\'|[^] \t\n;&|"\'])+'
start=$'(^|[;&|({`!\n]|(^|[ \t\n;&|(])(if|then|elif|else|while|until|do|time|command|exec|env|nohup|sudo|xargs|rtk|proxy|timeout[ \t]+[^ \t]+)[ \t])[ \t]*'
assignments="([A-Za-z_][A-Za-z0-9_]*=($word)?$blank)*"
options="((-[Cc]|--(git-dir|work-tree|namespace|config-env))$blank$word$blank|-$word$blank)*"

if [[ "$command" =~ $start$assignments([^[:space:]]*/)?git$blank${options}worktree${blank}add([^A-Za-z0-9_-]|$) ]]; then
  block "Blocked by ${BASH_SOURCE[0]}: work only in this session's worktree." \
    'For work in another repository, file an issue there. For more work in this one, use the current worktree.'
fi
exit 0
