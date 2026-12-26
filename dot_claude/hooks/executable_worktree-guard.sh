#!/usr/bin/env bash
# PreToolUse hook: keep Claude in its session's worktree by blocking
# `git worktree add` in Bash. The blockWritesOutsideWorkingDirectories
# setting covers the file-editing tools and removes EnterWorktree.
#
# Claude Code blocks a call only on exit 2, so parse failures exit 2 too.
#
# The hook sees only the command text. It misses a `git worktree add`
# inside a script that the command runs.

set -euo pipefail

block() {
  printf '%s\n' "$@" >&2
  exit 2
}

# Commit messages and searches can contain the phrase, so match it only
# where a command can start.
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

# The shell treats a backslash-newline as no break in the command.
command="${command//$'\\\n'/ }"

if adds_worktree "$command"; then
  block "Blocked by ${BASH_SOURCE[0]}: work only in this session's worktree." \
    'For work in another repository, file an issue there. For more work in this one, use the current worktree.'
fi
exit 0
