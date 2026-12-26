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

# Matching only where a command can start lets commit messages and searches
# mention the phrase.
adds_worktree() {
  local blank=$'[ \t]+'
  local word=$'("[^"]*"|\'[^\']*\'|[^] \t\n;&|"\'])+'

  local separator=$'[;&|({`!\n]'
  local keyword='if|then|elif|else|while|until|do'
  local wrapper=$'time|command|exec|env|nohup|sudo|xargs|rtk|proxy|timeout[ \t]+[^ \t]+'
  local prefix=$'(^|[ \t\n;&|(])'"($keyword|$wrapper)"$'[ \t]'
  local command_start="(^|$separator|$prefix)"$'[ \t]*'

  local assignment="[A-Za-z_][A-Za-z0-9_]*=($word)?$blank"
  local option_with_value="(-[Cc]|--(git-dir|work-tree|namespace|config-env))$blank$word$blank"
  local option="-$word$blank"
  local git="($assignment)*([^[:space:]]*/)?git$blank($option_with_value|$option)*"

  [[ "$1" =~ $command_start${git}worktree${blank}add([^A-Za-z0-9_-]|$) ]]
}

command="$(jq -r '.tool_input.command // ""')" ||
  block 'worktree-guard: failed to parse PreToolUse JSON'

# Join continuation lines, so an option and its value sit on one line.
command="${command//$'\\\n'/ }"

if adds_worktree "$command"; then
  block "Blocked by ${BASH_SOURCE[0]}: work only in this session's worktree." \
    'For work in another repository, file an issue there. For more work in this one, use the current worktree.'
fi
exit 0
