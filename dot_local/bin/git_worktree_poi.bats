#!/usr/bin/env bats
bats_require_minimum_version 1.5.0
bats_load_library bats-support
bats_load_library bats-assert

setup() {
  REPO_ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  POI="$REPO_ROOT/dot_local/bin/executable_git-worktree-poi"

  TMPROOT="$(mktemp -d)"
  export HOME="$TMPROOT/home"
  export XDG_DATA_HOME="$TMPROOT/xdg-data"
  mkdir -p "$HOME" "$XDG_DATA_HOME/git-worktrees"
}

teardown() {
  rm -rf "$TMPROOT"
}

# --- is_in_use: boundary semantics ---

@test "is_in_use: exact match succeeds" {
  run bash -c 'source "$1"; IN_USE_CWDS=("$2"); is_in_use "$2"' \
    _ "$POI" /foo/bar
  assert_success
}

@test "is_in_use: nested cwd succeeds" {
  run bash -c 'source "$1"; IN_USE_CWDS=("$3"); is_in_use "$2"' \
    _ "$POI" /foo/bar /foo/bar/sub/dir
  assert_success
}

@test "is_in_use: prefix without path boundary fails" {
  run bash -c 'source "$1"; IN_USE_CWDS=("$3"); is_in_use "$2"' \
    _ "$POI" /foo/bar /foo/bar2
  assert_failure 1
}

@test "is_in_use: unrelated cwd fails" {
  run bash -c 'source "$1"; IN_USE_CWDS=("$3"); is_in_use "$2"' \
    _ "$POI" /foo/bar /elsewhere
  assert_failure 1
}

@test "is_in_use: empty IN_USE_CWDS fails" {
  run bash -c 'source "$1"; IN_USE_CWDS=(); is_in_use "$2"' \
    _ "$POI" /foo/bar
  assert_failure 1
}

# --- is_devcontainer_holder: argv shapes ---

@test "is_devcontainer_holder: devcontainer CLI's docker run matches" {
  run bash -c 'source "$1"; printf "%s\0" /usr/bin/docker run --sig-proxy=false -l devcontainer.local_folder=/w img | is_devcontainer_holder' \
    _ "$POI"
  assert_success
}

@test "is_devcontainer_holder: docker run without the label doesn't match" {
  run bash -c 'source "$1"; printf "%s\0" docker run -l other=x img | is_devcontainer_holder' \
    _ "$POI"
  assert_failure 1
}

@test "is_devcontainer_holder: a shell in the worktree doesn't match" {
  run bash -c 'source "$1"; printf "%s\0" bash -c "echo devcontainer.local_folder=/w" | is_devcontainer_holder' \
    _ "$POI"
  assert_failure 1
}

# --- classify: in-use override ---

# Build a worktree under $WORKTREE_ROOT with upstream tracking. PR state is
# fed to classify() via PR_STATE_BY_WT in each test rather than a `gh` stub
# — classify() no longer calls `gh` itself; batch_fetch_pr_states does. Sets
# $WT in the caller's scope.
_mkworktree() {
  local wtroot="$XDG_DATA_HOME/git-worktrees/me/repo"
  local canonical="$HOME/me/repo"
  local bare="$TMPROOT/remote.git"

  mkdir -p "$wtroot" "$(dirname "$canonical")"
  git init --quiet --bare --initial-branch=main "$bare"
  git init --quiet --initial-branch=main "$canonical"
  git -C "$canonical" -c user.email=t@t -c user.name=t commit --allow-empty -q -m init
  git -C "$canonical" remote add origin "$bare"
  git -C "$canonical" push --quiet -u origin main
  git -C "$canonical" worktree add -B feature "$wtroot/feature" >/dev/null 2>&1
  git -C "$wtroot/feature" push --quiet -u origin feature

  WT="$wtroot/feature"
}

@test "classify: idle worktree with merged PR is removed" {
  _mkworktree
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=99
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^remove\t'
  assert_output --partial "PR #99 merged"
}

@test "classify: in-use worktree with merged PR is kept" {
  _mkworktree
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=99
    IN_USE_CWDS=("$3")
    classify "$2"
  ' _ "$POI" "$WT" "$WT/nested/subdir"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "in-use"
  assert_output --partial "PR #99 merged"
}

# --- classify: untracked files ---

@test "classify: merged PR with only untracked files is removed" {
  _mkworktree
  echo scratch >"$WT/notes.txt"
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=99
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^remove\t'
}

@test "classify: merged PR with a modified tracked file is kept" {
  _mkworktree
  echo v1 >"$WT/tracked.txt"
  git -C "$WT" add tracked.txt
  git -C "$WT" -c user.email=t@t -c user.name=t commit -q -m tracked
  git -C "$WT" push --quiet
  echo v2 >"$WT/tracked.txt"
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=99
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "uncommitted changes"
}

@test "classify: open PR with only untracked files is kept" {
  _mkworktree
  echo scratch >"$WT/notes.txt"
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=OPEN
    PR_NUM_BY_WT[$2]=99
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "untracked files"
}

@test "classify: empty worktree with untracked files is kept" {
  _mkworktree
  touch -d '61 minutes ago' "$WT/.git"
  echo scratch >"$WT/notes.txt"
  run bash -c '
    source "$1"
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "untracked files"
}

# --- classify: empty worktrees age before removal ---

@test "classify: empty worktree created seconds ago is kept as new" {
  _mkworktree
  run bash -c '
    source "$1"
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "new"
}

@test "classify: empty worktree past the minimum age is removed" {
  _mkworktree
  touch -d '61 minutes ago' "$WT/.git"
  run bash -c '
    source "$1"
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^remove\t'
  assert_output --partial "no commits, no PR"
}

# --- classify: gone vs. never-pushed upstreams ---

@test "classify: merged PR with gone upstream is removed" {
  # Simulates post-merge auto-prune: branch.<name>.remote/.merge stay set,
  # but refs/remotes/origin/<branch> is gone. The PR's merged state proves
  # the work was pushed, so the missing remote ref must not block removal.
  _mkworktree
  git -C "$WT" update-ref -d refs/remotes/origin/feature
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=42
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^remove\t'
  assert_output --partial "PR #42 merged"
}

@test "classify: merged PR with no upstream config is kept" {
  # Regression guard against the gone-upstream fix: when branch.<name>.merge
  # is unset, there's no proof the work was ever pushed — keep, even if a
  # merged PR happens to share the branch name.
  _mkworktree
  git -C "$WT" branch --unset-upstream
  run bash -c '
    source "$1"
    PR_STATE_BY_WT[$2]=MERGED
    PR_NUM_BY_WT[$2]=42
    IN_USE_CWDS=()
    classify "$2"
  ' _ "$POI" "$WT"
  assert_success
  assert_line --index 0 --regexp $'^keep\t'
  assert_output --partial "no upstream"
}

# --- batch_fetch_pr_states: one query per repo ---

@test "batch fetch: one graphql call serves three same-repo worktrees" {
  local wtroot="$XDG_DATA_HOME/git-worktrees/me/repo"
  local canonical="$HOME/me/repo"
  local bare="$TMPROOT/remote.git"

  mkdir -p "$wtroot" "$(dirname "$canonical")"
  git init --quiet --bare --initial-branch=main "$bare"
  git init --quiet --initial-branch=main "$canonical"
  git -C "$canonical" -c user.email=t@t -c user.name=t commit --allow-empty -q -m init
  git -C "$canonical" remote add origin "$bare"
  git -C "$canonical" push --quiet -u origin main

  local b
  for b in alpha beta gamma; do
    git -C "$canonical" worktree add -B "$b" "$wtroot/$b" >/dev/null 2>&1
  done
  # Push alpha and beta so MERGED→remove and OPEN→keep can fire on a clean
  # worktree. Leave gamma unpushed so the NONE+ahead==0 path triggers on its
  # "no commits, no PR" verdict.
  git -C "$wtroot/alpha" push --quiet -u origin alpha
  git -C "$wtroot/beta" push --quiet -u origin beta
  touch -d '2 hours ago' "$wtroot/gamma/.git"
  # Swap origin to a GitHub URL so github_slug resolves; pushes are done.
  git -C "$canonical" remote set-url origin "git@github.com:me/repo.git"

  local stub_dir="$TMPROOT/stubs"
  local count_file="$TMPROOT/gh_count"
  local tsv_file="$TMPROOT/gh_tsv"
  mkdir -p "$stub_dir"
  : >"$count_file"
  # find $WORKTREE_ROOT | sort emits alpha, beta, gamma → aliases pr0,pr1,pr2.
  printf 'pr0\t1\tMERGED\npr1\t2\tOPEN\npr2\t\tNONE\n' >"$tsv_file"
  cat >"$stub_dir/gh" <<'STUB'
#!/usr/bin/env bash
# Stub: count `gh api graphql` calls and replay canned post-jq TSV.
if [[ "${1:-}" == api && "${2:-}" == graphql ]]; then
    printf 'invoked\n' >>"$GH_STUB_COUNT_FILE"
    cat "$GH_STUB_TSV_FILE"
    exit 0
fi
exit 1
STUB
  chmod +x "$stub_dir/gh"

  PATH="$stub_dir:$PATH" \
    GH_STUB_COUNT_FILE="$count_file" \
    GH_STUB_TSV_FILE="$tsv_file" \
    run bash "$POI" -n
  assert_success

  local invocations
  invocations=$(wc -l <"$count_file")
  [ "$invocations" -eq 1 ]

  assert_output --partial "== DRY RUN =="
  assert_output --partial "Would remove"
  assert_output --partial "Would keep"
  refute_output --partial "Would remove (2)"
  refute_output --partial "Would keep (1)"
  assert_output --partial "PR #1 merged"
  assert_output --partial "PR #2 open"
  assert_output --partial "no commits, no PR"
  # Inline layout: no second-line tree glyph (cardinality is always 1).
  refute_output --partial "└─"
}

# --- print_section: verdict-branched splitter ---

# The keep-row detail is comma-joined, so print_section splits on ", " to
# colour each reason. The "no commits, no PR" remove-row detail contains an
# embedded comma; without the verdict branch the splitter would shred it into
# two atoms and lose the green wrap. Forces colour vars on since bats stdout
# isn't a tty.
@test "print_section: empty data renders dimmed (none) placeholder" {
  run bash -c "
    source '$POI'
    DIM=\$'\\033[2m' RESET=\$'\\033[0m'
    CWD=/tmp
    print_section 'Would remove' ''
  "
  assert_success
  assert_output --partial "Would remove"
  assert_output --partial "$(printf '\033[2m(none)\033[0m')"
}

@test "print_section: row whose wt matches CWD gets BOLD_YELLOW asterisk marker" {
  run bash -c "
    source '$POI'
    BOLD_YELLOW=\$'\\033[1;33m' DIM=\$'\\033[2m' RESET=\$'\\033[0m'
    CWD=/tmp/wt
    row=\$(printf 'keep\\trepo/feature\\tu/worktree/feature\\tin-use\\t/tmp/wt')
    print_section 'Kept' \"\$row\"
  "
  assert_success
  assert_output --partial "$(printf '\033[1;33m*\033[0m')"
}

@test "print_section: branch matching rel slug is elided" {
  # Petname worktrees encode rel's slug in the branch name, so the branch
  # adds no information and would just inflate the rel column.
  run bash -c "
    source '$POI'
    DIM=\$'\\033[2m' RESET=\$'\\033[0m'
    CWD=/tmp
    row=\$(printf 'keep\\trepo/feature\\tu/worktree/feature\\tin-use\\t/tmp/wt')
    print_section 'Kept' \"\$row\"
  "
  assert_success
  refute_output --partial "u/worktree/feature"
}

@test "print_section: branch with divergent slug is shown" {
  # Manual rename or custom checkout — branch can't be read off rel, so
  # show it (dim) to preserve the identifier.
  run bash -c "
    source '$POI'
    DIM=\$'\\033[2m' RESET=\$'\\033[0m'
    CWD=/tmp
    row=\$(printf 'keep\\trepo/feature\\tunrelated-name\\tin-use\\t/tmp/wt')
    print_section 'Kept' \"\$row\"
  "
  assert_success
  assert_output --partial "(unrelated-name)"
}

@test "print_section: remove-row detail with embedded comma stays one coloured atom" {
  run bash -c "
    source '$POI'
    BOLD=\$'\\033[1m' DIM=\$'\\033[2m' RESET=\$'\\033[0m'
    GREEN=\$'\\033[32m' BOLD_YELLOW=\$'\\033[1;33m'
    CWD=/tmp
    row=\$(printf 'remove\\tx/y\\tbranch\\tno commits, no PR\\t/tmp/wt')
    print_section 'Would remove' \"\$row\"
  "
  assert_success
  assert_output --partial "$(printf '\033[32mno commits, no PR\033[0m')"
}

# --- resolve_target: NAME → worktree path ---

# Bare directories with a .git file are enough: walk_worktrees and
# resolve_target only test names, never invoke git on the path.
_mk_stub_wt() {
  local p="$XDG_DATA_HOME/git-worktrees/$1"
  mkdir -p "$p"
  : >"$p/.git"
}

@test "resolve_target: bare petname across two repos errors with candidates" {
  _mk_stub_wt me/alpha/dup
  _mk_stub_wt me/beta/dup
  run bash -c 'source "$1"; resolve_target dup' _ "$POI"
  assert_failure
  assert_output --partial "alpha/dup"
  assert_output --partial "beta/dup"
}

@test "resolve_target: <repo>/<name> disambiguates the collision" {
  _mk_stub_wt me/alpha/dup
  _mk_stub_wt me/beta/dup
  run bash -c 'source "$1"; resolve_target alpha/dup' _ "$POI"
  assert_success
  assert_output --regexp '/me/alpha/dup$'
}

@test "resolve_target: unique petname resolves to its path" {
  _mk_stub_wt me/repo/solo
  run bash -c 'source "$1"; resolve_target solo' _ "$POI"
  assert_success
  assert_output --regexp '/me/repo/solo$'
}

@test "resolve_target: no match returns nonzero with a diagnostic" {
  _mk_stub_wt me/repo/solo
  run bash -c 'source "$1"; resolve_target nope' _ "$POI"
  assert_failure
  assert_output --partial "no worktree matches 'nope'"
}

# --- --force: override the keep verdict for named worktrees ---

# Real gh is absent in CI (other tests stub it), so the binary-presence check
# at the top of the script needs something on PATH. The forced paths below
# classify UNKNOWN — origin is a file:// bare repo, so github_slug bails and
# no gh call is made — leaving this stub uninvoked.
_stub_gh_absent() {
  local d="$TMPROOT/stubs"
  mkdir -p "$d"
  printf '#!/usr/bin/env bash\nexit 1\n' >"$d/gh"
  chmod +x "$d/gh"
  printf '%s' "$d"
}

@test "force without NAME is rejected" {
  run bash "$POI" -f
  assert_failure
  assert_output --partial "--force requires at least one worktree NAME"
}

@test "force removes a kept worktree and force-deletes its branch" {
  _mkworktree  # non-GitHub origin → PR state UNKNOWN → classifier keeps it
  local stub; stub=$(_stub_gh_absent)

  # Without force the target is kept, not removed.
  PATH="$stub:$PATH" run bash "$POI" -n feature
  assert_success
  assert_output --partial "Would keep"
  assert_output --partial "PR state unknown"
  [ -e "$WT" ]

  # With force it goes, branch and all.
  PATH="$stub:$PATH" run bash "$POI" -f feature
  assert_success
  assert_output --partial "Removed"
  [ ! -e "$WT" ]
  run git -C "$HOME/me/repo" rev-parse --verify --quiet refs/heads/feature
  assert_failure
}

@test "NAME scopes the run to the matched worktree" {
  _mkworktree
  git -C "$HOME/me/repo" worktree add -B other \
    "$XDG_DATA_HOME/git-worktrees/me/repo/other" >/dev/null 2>&1
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -n feature
  assert_success
  assert_output --partial "repo/feature"
  refute_output --partial "repo/other"
}

@test "force removes every named worktree in one run" {
  _mkworktree
  git -C "$HOME/me/repo" worktree add -B other \
    "$XDG_DATA_HOME/git-worktrees/me/repo/other" >/dev/null 2>&1
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -f feature other
  assert_success
  [ ! -e "$XDG_DATA_HOME/git-worktrees/me/repo/feature" ]
  [ ! -e "$XDG_DATA_HOME/git-worktrees/me/repo/other" ]
  run git -C "$HOME/me/repo" rev-parse --verify --quiet refs/heads/feature
  assert_failure
  run git -C "$HOME/me/repo" rev-parse --verify --quiet refs/heads/other
  assert_failure
}

@test "force acts on resolvable names and reports the unresolvable ones" {
  _mkworktree
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -f feature bogus
  # Partial run: feature removed, but a bad name makes the run a failure.
  assert_failure
  assert_output --partial "Removed"
  assert_output --partial "no worktree matches 'bogus'"
  [ ! -e "$WT" ]
}

@test "force with only unresolvable names removes nothing" {
  # Guards the load-bearing bail: an all-failed resolve must not fall through
  # to the full walk and force-remove every worktree.
  _mkworktree
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -f bogus
  assert_failure
  assert_output --partial "no worktree matches 'bogus'"
  [ -e "$WT" ]
}

@test "duplicate names resolve to one removal" {
  _mkworktree
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -n feature feature
  assert_success
  # One row, not two: dedup collapsed the repeated name.
  [ "$(grep -c 'repo/feature' <<<"$output")" -eq 1 ]
}

# --- trash: untracked files survive removal ---

# Ignores .env through the canonical's info/exclude, which every worktree
# shares, so the branch needs no .gitignore commit. A GitHub origin and a gh
# stub reporting a merged PR send $WT down the unattended remove path.
_mkmerged_with_env() {
  _mkworktree
  printf '.env\n' >>"$HOME/me/repo/.git/info/exclude"
  printf 'SECRET=1\n' >"$WT/.env"
  git -C "$HOME/me/repo" remote set-url origin "git@github.com:me/repo.git"

  STUB_DIR="$TMPROOT/stubs"
  mkdir -p "$STUB_DIR"
  cat >"$STUB_DIR/gh" <<'STUB'
#!/usr/bin/env bash
[[ "${1:-}" == api && "${2:-}" == graphql ]] || exit 1
printf 'pr0\t7\tMERGED\n'
STUB
  chmod +x "$STUB_DIR/gh"
}

@test "trash: pruning a merged worktree keeps its ignored .env recoverable" {
  _mkmerged_with_env

  PATH="$STUB_DIR:$PATH" run bash "$POI"
  assert_success
  assert_output --partial "PR #7 merged"
  assert_output --partial "Trashed"
  [ ! -e "$WT" ]

  local trashed
  trashed=$(find "$XDG_DATA_HOME/git-worktree-poi/trash/repo" -name .env)
  [ -n "$trashed" ]
  [ "$(cat "$trashed")" = "SECRET=1" ]
}

# Git collapses the wholly untracked scratch/ to one entry. notes/target is a
# file sharing a build directory's name, so it isn't build output.
_add_build_output() {
  printf 'node_modules/\ntarget\nscratch/\n' >>"$HOME/me/repo/.git/info/exclude"
  mkdir -p "$WT/node_modules/dep" "$WT/scratch/node_modules/dep" "$WT/notes"
  printf 'dep\n' >"$WT/node_modules/dep/index.js"
  printf 'dep\n' >"$WT/scratch/node_modules/dep/index.js"
  printf 'draft\n' >"$WT/scratch/draft.txt"
  printf 'keep\n' >"$WT/notes/target"
}

@test "trash: pruning deletes build directories at any depth and trashes the rest" {
  _mkmerged_with_env
  _add_build_output

  PATH="$STUB_DIR:$PATH" run bash "$POI"
  assert_success
  [ ! -e "$WT" ]

  local trash="$XDG_DATA_HOME/git-worktree-poi/trash/repo"
  [ -n "$(find "$trash" -name .env)" ]
  [ -n "$(find "$trash" -path '*/scratch/draft.txt')" ]
  [ -n "$(find "$trash" -type f -path '*/notes/target')" ]
  [ -z "$(find "$trash" -name node_modules)" ]
}

@test "trash: a worktree holding only build output leaves no trash behind" {
  _mkmerged_with_env
  rm "$WT/.env"
  printf 'node_modules/\n' >>"$HOME/me/repo/.git/info/exclude"
  mkdir -p "$WT/node_modules/dep"

  PATH="$STUB_DIR:$PATH" run bash "$POI"
  assert_success
  [ ! -e "$WT" ]
  refute_output --partial "Trashed"
  [ -z "$(find "$XDG_DATA_HOME/git-worktree-poi/trash/repo" -mindepth 1)" ]
}

@test "trash: dry run lists deleted and trashed paths separately" {
  _mkmerged_with_env
  _add_build_output

  PATH="$STUB_DIR:$PATH" run bash "$POI" -n
  assert_success
  local trashed deleted
  trashed=$(sed -n '/^Would trash/,/^$/p' <<<"$output")
  deleted=$(sed -n '/^Would delete/,/^$/p' <<<"$output")
  assert_regex "$trashed" 'repo/feature +\.env'
  assert_regex "$trashed" 'repo/feature +scratch/'
  refute_regex "$trashed" 'node_modules'
  assert_regex "$deleted" 'repo/feature +node_modules'
  assert_regex "$deleted" 'repo/feature +scratch/node_modules'
  refute_regex "$deleted" 'notes'
  [ -e "$WT/node_modules/dep/index.js" ]
}

@test "worktree entered after the in-use snapshot is kept" {
  _mkmerged_with_env
  # The gh call runs after the in-use snapshot, so a process it starts in
  # $WT is one that entered mid-run.
  cat >"$STUB_DIR/gh" <<'STUB'
#!/usr/bin/env bash
[[ "${1:-}" == api && "${2:-}" == graphql ]] || exit 1
(cd "$POI_TEST_WT" && exec sleep 30) </dev/null >/dev/null 2>&1 &
printf '%s\n' "$!" >"$POI_TEST_PID_FILE"
printf 'pr0\t7\tMERGED\n'
STUB

  PATH="$STUB_DIR:$PATH" POI_TEST_WT="$WT" POI_TEST_PID_FILE="$TMPROOT/pid" \
    run bash "$POI"
  kill "$(cat "$TMPROOT/pid")"
  assert_success
  assert_line --regexp 'repo/feature.*in-use, PR #7 merged'
  [ -e "$WT/.env" ]
}

# --- devcontainers: removed with their worktree ---

# A docker stub that lists one container for $WT's folder label and logs
# every call to $DOCKER_LOG.
_stub_docker() {
  DOCKER_LOG="$TMPROOT/docker.log"
  cat >"$STUB_DIR/docker" <<STUB
#!/usr/bin/env bash
printf '%s\n' "\$*" >>"$DOCKER_LOG"
[[ "\$1" == ps && "\$*" == *"label=devcontainer.local_folder=$WT "* ]] && printf 'dc-feature\n'
exit 0
STUB
  chmod +x "$STUB_DIR/docker"
}

@test "devcontainers: pruning a worktree removes its containers" {
  _mkmerged_with_env
  _stub_docker

  PATH="$STUB_DIR:$PATH" run bash "$POI"
  assert_success
  [ ! -e "$WT" ]
  run grep -x 'rm -f dc-feature' "$DOCKER_LOG"
  assert_success
}

@test "devcontainers: the CLI's attached docker run doesn't hold a worktree" {
  _mkmerged_with_env
  _stub_docker
  # `exec -a docker bash run …` gives the process the argv `docker run -l
  # devcontainer.local_folder=…`. The script starts sleep before its cd, so
  # only the holder has its cwd in $WT.
  printf 'sleep 30 &\necho "$!" >"$POI_TEST_PID_FILE"\ncd "$POI_TEST_WT" && wait\n' >"$TMPROOT/run"
  (cd "$TMPROOT" && POI_TEST_WT="$WT" POI_TEST_PID_FILE="$TMPROOT/pid" \
    exec -a docker bash run -l "devcontainer.local_folder=$WT") </dev/null >/dev/null 2>&1 &
  local holder=$!
  while [ "$(readlink "/proc/$holder/cwd")" != "$WT" ]; do sleep 0.1; done

  PATH="$STUB_DIR:$PATH" run bash "$POI"
  kill "$holder" "$(cat "$TMPROOT/pid")"
  assert_success
  refute_output --partial "in-use"
  [ ! -e "$WT" ]
}

@test "devcontainers: dry run lists containers and removes none" {
  _mkmerged_with_env
  _stub_docker

  PATH="$STUB_DIR:$PATH" run bash "$POI" -n
  assert_success
  assert_output --regexp $'Would remove containers\n +repo/feature +dc-feature'
  run grep '^rm' "$DOCKER_LOG"
  assert_failure
}

@test "trash: dry run names the ignored files a prune would trash" {
  _mkmerged_with_env

  PATH="$STUB_DIR:$PATH" run bash "$POI" -n
  assert_success
  assert_output --partial "Would trash"
  assert_output --regexp 'repo/feature +\.env'
  [ -e "$WT/.env" ]
  [ ! -e "$XDG_DATA_HOME/git-worktree-poi/trash" ]
}

@test "trash: forced removal trashes untracked files too" {
  _mkworktree
  printf 'draft\n' >"$WT/notes.txt"
  local stub; stub=$(_stub_gh_absent)

  PATH="$stub:$PATH" run bash "$POI" -f feature
  assert_success
  [ ! -e "$WT" ]
  [ -n "$(find "$XDG_DATA_HOME/git-worktree-poi/trash/repo" -name notes.txt)" ]
}

@test "purge_trash: deletes trash past retention and keeps recent trash" {
  local trash="$XDG_DATA_HOME/git-worktree-poi/trash/repo"
  mkdir -p "$trash/old-x" "$trash/new-x"
  touch -d '15 days ago' "$trash/old-x"
  touch -d '13 days ago' "$trash/new-x"

  run bash -c 'source "$1"; purge_trash' _ "$POI"
  assert_success
  [ ! -e "$trash/old-x" ]
  [ -e "$trash/new-x" ]
}

@test "restore_untracked: puts trashed paths back where they were" {
  # Runs when git worktree remove fails after trashing.
  _mkworktree
  mkdir -p "$WT/build/out"
  printf 'SECRET=1\n' >"$WT/.env"
  printf 'bin\n' >"$WT/build/out/a"
  mkdir -p "$WT/node_modules/dep"
  printf 'dep\n' >"$WT/node_modules/dep/index.js"

  run bash -c '
    source "$1"
    trash_untracked "$2" repo/feature
    [[ ! -e "$2/.env" ]] || exit 2
    restore_untracked "$2"
  ' _ "$POI" "$WT"
  assert_success
  [ "$(cat "$WT/.env")" = "SECRET=1" ]
  [ "$(cat "$WT/build/out/a")" = "bin" ]
  [ "$(cat "$WT/node_modules/dep/index.js")" = "dep" ]
}
