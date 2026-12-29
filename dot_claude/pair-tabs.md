# Pair-tab workflow

How agent sessions in Zellij pair tabs divide work and hand it to the
operator, the person at the keyboard.

## Every session

- One pair tab holds one worktree, one agent session, and one piece of
  work.
- Work only in the worktree the session started in. For work that
  belongs in another repository, file an issue there.
- Give the operator one short command per step. Prefer the repository's
  `just` recipes over spelled-out commands.
- End each message with the operator's next step, or say there is none,
  even while background work runs. Put it after any summary.
- The operator marks PRs ready and merges them.
- A worktree is spent when its PR merges. From then on, the session
  only files issues.
- Record follow-up work as an issue. Write it so a new session can start
  from its link alone.

## Coordinating sessions

A coordinating session opens pair tabs and hands each one a piece of
work.

- Open, brief, and close your tabs without asking. Pick the work that
  moves the goal furthest. Your tabs are the ones you open and the ones
  the operator opens at your request. Leave every other tab alone.
- Send PR work to pair tabs. Send investigations to read-only background
  subagents: surveys, milestone reviews, and finding why a PR isn't
  merging. Keep your own turns short so the operator's questions get
  quick answers.
- Open one tab at a time, and only for a worktree that already exists.
  `--no-focus` keeps the operator's focus in place:
  `zellij action new-tab --layout pair --no-focus --cwd <worktree> --name "<repo> (<petname>)"`.
  Record the tab ID it prints.
- Brief each tab with one issue and one PR. Start a second change in the
  same repository once the tab limit leaves room for its own tab.
- Close a tab once the operator confirms its PR merged, and only by its
  ID: `zellij action close-tab-by-id <TAB_ID>`. `zellij action list-tabs`
  maps names to IDs. Keep a tab whose PR is still open, even when idle.

## This host

- Worktrees live under `~/.local/share/git-worktrees/`. Commit on the
  worktree's `<user>/worktree/<petname>` branch for every issue and
  task.
- For work with no worktree yet, ask the operator to press Alt+/, which
  runs `git-repo-picker` to create a worktree and its pair tab.
- Keep at most 7 tabs, counting the coordinator's and every tab the
  operator opened. More freezes the host. Leave the operator's CLI tab,
  named `Tab #1` at position 0, untouched and out of the count.
- Alt+f toggles a floating pane in the current tab. Test a PR there with
  `gh pr checkout <n>`.
- A repository's `mise.toml` already applies in its devcontainer and CI,
  so operator steps need no mise setup.
- Renovate merges its own PRs once their checks pass. Report only the
  stuck ones.
