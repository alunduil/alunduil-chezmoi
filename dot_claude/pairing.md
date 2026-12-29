# Pair-tab workflow

How agent sessions in Zellij pair tabs divide work and hand it to the
operator, the person at the keyboard.

## Every session

- One pair tab holds one worktree, one agent session, and one piece of
  work.
- Work only in the worktree the session started in. For work that
  belongs in another repository, file an issue there.
- A worktree is spent when its PR merges. From then on, the session
  only files issues.
- Record follow-up work as an issue that a new session can start from
  by its link alone.
- The operator marks PRs ready and merges them.
- End each message, after any summary, with the operator's next step,
  or say there is none.
  After starting background work, say whether you're waiting on the
  operator.
- Give the operator one short command per step. Prefer the repository's
  `just` recipes over spelled-out commands.

## Coordinating sessions

A coordinating session spreads work across pair tabs to keep each piece
of work in its own tab.

- Open, brief, and close your tabs without asking, choosing by what
  moves the goal. Your tabs are the ones you open and the ones the
  operator opens at your request. Leave every other tab alone.
- Send PR work to pair tabs. Send investigations, such as surveys,
  finding why a PR isn't merging, or milestone reviews, to read-only background
  subagents. Keep your own turns short so the operator's questions get
  quick answers.
- Brief each tab with one issue and one PR. A second change in the same
  repository waits for a free slot and gets its own tab and worktree.
- Open tabs one at a time, for a worktree that already exists, so they
  don't take focus while the operator types:
  `zellij action new-tab --layout pair --no-focus --cwd <worktree> --name "<repo> (<petname>)"`.
  It prints the new tab's ID; record it.
- Close a tab once the operator confirms its PR merged. Keep a tab whose
  PR is still open, even when idle.
- Close a tab only by its ID: `zellij action close-tab-by-id <TAB_ID>`.
  `zellij action list-tabs` maps names to IDs.

## This host

- Worktrees live under `~/.local/share/git-worktrees/`. Commit on the
  worktree's `<user>/worktree/<petname>` branch for every issue and
  task. Don't run `git switch -c` or `gh issue develop --checkout`.
- For work with no worktree yet, ask the operator to press Alt+/, which
  runs `git-repo-picker` to create a worktree and its pair tab.
- Alt+f toggles a floating pane in the current tab. Test a PR there with
  `gh pr checkout <n>`.
- A repository's `mise.toml` applies in its devcontainer and CI. Give
  the operator no `mise install` or `mise trust` step for it.
- Keep at most 7 tabs, counting the coordinator's and every tab the
  operator opened. More freezes the host. The operator's CLI tab, named
  `Tab #1` at position 0, doesn't count and is never touched.
- Renovate merges its own PRs once their checks pass. Report only the
  ones that are stuck.
