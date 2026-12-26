#!/usr/bin/env bats
bats_require_minimum_version 1.5.0

setup() {
  HOOK="$BATS_TEST_DIRNAME/executable_worktree-guard.sh"
}

guard() {
  jq -n --arg command "$1" '{tool_name: "Bash", tool_input: {command: $command}}' |
    bash "$HOOK"
}

assert_each_exits() {
  local expected="$1" command
  shift
  for command in "$@"; do
    run guard "$command"
    [ "$status" -eq "$expected" ] || {
      echo "expected exit $expected, got $status: $command"
      return 1
    }
  done
}

assert_blocked() { assert_each_exits 2 "$@"; }

assert_allowed() { assert_each_exits 0 "$@"; }

@test "blocks git worktree add" {
  assert_blocked \
    'git worktree add ../other' \
    'git  worktree  add -b topic ../other origin/main' \
    '/usr/bin/git worktree add ../other'
}

@test "names the rule when it blocks" {
  run guard 'git worktree add ../other'
  [[ "$output" == *"this session's worktree"* ]]
}

@test "blocks git worktree add behind global options" {
  assert_blocked \
    'git -C ~/other worktree add ../x' \
    'git -C "$HOME/my repo" worktree add ../x' \
    'git -c core.bare=false -C /r worktree add ../x' \
    'git --git-dir /r/.git worktree add ../x' \
    'git --git-dir=/r/.git --no-pager worktree add ../x' \
    $'git -C /r \\\n  worktree add ../x'
}

@test "blocks git worktree add inside a longer command" {
  assert_blocked \
    'cd ~/other && git fetch -q && git worktree add ../x' \
    $'set -e\ngit worktree add ../x' \
    'out=$(git worktree add ../x)' \
    'if ! git worktree add ../x; then exit 1; fi' \
    'for p in a b; do git worktree add "../$p"; done' \
    'GIT_TRACE=1 git worktree add ../x' \
    'timeout 5 git worktree add ../x' \
    'rtk git worktree add ../x'
}

@test "allows other worktree subcommands" {
  assert_allowed \
    'git worktree list' \
    'git worktree prune' \
    'git -C /r worktree remove ../x'
}

@test "allows commands that mention the phrase" {
  assert_allowed \
    'git commit -m "Block git worktree add"' \
    "grep -rn 'git worktree add' docs" \
    'git log --grep "worktree add"' \
    'git add worktree'
}

@test "allows a call without a command" {
  run bash "$HOOK" <<<'{}'
  [ "$status" -eq 0 ]
}

# Exit 1 would only warn and let the command run.
@test "blocks on malformed JSON" {
  run bash "$HOOK" <<<'{not json'
  [ "$status" -eq 2 ]
}
