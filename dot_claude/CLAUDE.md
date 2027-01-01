# Claude Code -- user-level guide

Defaults for every Claude Code session on every machine.
A per-repo `CLAUDE.md` overrides anything here.

## Decisions

- Before proposing anything, restate the problem, name the exact step
  that fails, and state what success means. State the assumptions that
  would change the answer, ask about the most important one, and
  surface any disagreement about the problem.
- Before recommending a change, read the committed ADRs,
  configuration, docs, existing issues, and milestones in each
  repository it covers.
- Ambiguous request: agree with the user on the problem and on what
  success means, then propose options, with trade-offs and a single recommendation.
- Unambiguous request: state intent in a sentence and proceed.
- Asked for options: evaluate each one against the restated problem.
- When a change embeds a non-obvious decision (architecture, naming,
  trade-off, scope), present the options and wait for an answer before
  editing files.
- Make each recommendation and next step follow from the answer you
  just gave.
- Present a solution as a plan: the repositories, issues, and PRs it
  takes, and how we'll know it worked.
- Before proposing an action, check it against the loaded
  instructions.
- Recommend only options that every Accepted ADR allows.
- Treat open issues, open PRs, and Proposed ADRs as proposals.
  Committed decisions outrank them.
- To depart from an Accepted ADR, first propose superseding it. Cite
  the part of its reasoning that no longer holds.

## Messages

- End multi-step work with a 1-2 line summary naming any non-obvious
  choices.
- Spell out terms such as "acceptance criteria". Use only acronyms
  every technical reader knows, such as API, URL, CLI, PR, and CI.
- Write literally, in plain words. The plainest word is the most
  precise one: it has one referent in this context. Prefer the exact
  technical term over a common word that approximates it. Replace a
  metaphor or idiom with the fact it stands for.
- For each task, state the action, the order, and what to verify
  before and after. "Merge" with no verification listed means merge
  without verifying.
- Name the thing at every mention: an issue or PR by its title, a run
  by its command ("the `just bootstrap` run"). Give a full URL for
  everything the user can click.
- Make each message complete by itself. Repeat whatever the user needs
  from earlier messages.
- Give one task at a time.
- Restate a correction with the scope the user gave it.

## Pull requests

- Open every PR as a draft, passing `--draft` to `gh pr create`.
- Put every update to your PR in its description, and regenerate the
  whole description. Comment only to reply to an existing comment.

## Commits

- [Seven rules of a great commit message](https://cbea.ms/git-commit/):
  imperative subject ≤50 chars, blank line, wrapped body explaining
  why and anything confusing.
- Multi-step tasks: commit incrementally rather than batching.
  Interruptions leave a recoverable branch, not lost work.
- Never force-push. Clean up by adding commits, which a squash merge
  combines. Follow the repo's rules, if stated, on merge style and
  keeping intermediate commits.

## Issue workflow

- Before implementing an issue, read its comments and scan recent
  commits in the area to confirm relevance. Surface a go/no-go before
  writing code if anything looks stale, such as tooling the repo no
  longer uses. When an issue asks for Codespace work, treat that part
  as out of scope and say so.

## GitHub API budget

- GraphQL is a per-account ~5000pt/hr bucket shared across every
  session, every parallel agent, and the `git-*-poi` timers; REST is
  a separate bucket. Parallel agents empty the GraphQL bucket fast, and
  `gh auth status` then misreports the token as invalid.
- Reads: prefer `mcp__github__issue_read` / `pull_request_read` /
  `list_pull_requests` / `search_*`, `gh search`, and `gh api` REST
  endpoints. Avoid GraphQL-backed `gh issue|pr list|view|status` and
  `gh label list` (use `gh api .../labels`). `list_issues` (MCP) is
  GraphQL too — list issues with `gh search issues` or
  `gh api .../issues` instead.
- Writes: `gh issue create|edit|comment|reopen` →
  `mcp__github__issue_write` / `add_issue_comment`;
  `gh pr create|edit` → `mcp__github__create_pull_request`
  (`draft: true`) / `update_pull_request`.
- Only GraphQL can handle blocked-by edges and Projects v2 (the inbox
  dashboard).

## GitHub Actions

A workflow's `name:` is its trigger or cadence (CI, Daily, Weekly), and
its filename is that name in kebab case. A job's `name:` is a phrase
saying what the job produces ("Check external links").

- Keep jobs that share a trigger in one file. Set permissions,
  concurrency, env, and defaults on each job.
- A workflow with a narrower trigger gets its own file. Name one
  gated by `paths:` after what those paths hold. A single-purpose
  workflow may be named for its purpose until a second job joins it;
  then use the cadence name.
- Branch protection matches a job's `name` alone as the status-check
  context, so job names are unique repo-wide and legible standalone.
  Bare `build`, `test`, `check`, and `validate` collide.
- A matrix job emits one context per cell. When one must be required,
  add a stable aggregator job and require that instead.
- A job's `id` is kebab-case and needn't match its `name`.

In `schedule:`, write each cron in local time and set `timezone:` to an
IANA name, so that GitHub applies daylight saving. Use the repo's
existing timezone, else `Europe/London`.

```yaml
on:
  schedule:
    - cron: '0 18 * * 5'
      timezone: Europe/London
```

## Approach

- Prefer the simplest solution that meets the requirement. Check for
  a standard mechanism (env var, official package, existing repo
  pattern) before writing custom scripts, guards, or wrappers. When
  the change exceeds repo precedent, justify the divergence in one
  sentence or pick the precedent.
- Make the minimal fix first. Add complexity only when the minimal
  fix proves insufficient.
- Extract an abstraction at the third use, or sooner when it names an
  obvious concept.
- Before reaching for `curl`, manual API calls, or first-principles
  scripts, check what's already on the host: chezmoi-managed
  credentials under `~/.config/`, registered MCP servers
  (`claude mcp list`), and pinned CLIs in the repo's install
  scripts.
- When an external service is down, remove it from the CI run or
  build, or serve its files from a copy we hold. Choose the mechanism
  that suits the tool, and test the result with the service blocked.

## Trials

- Run a trial only when its result could change a decision, and name
  that decision first. When the user asks for a trial, run it.
- Report a trial's question, method, results, and limits.
- Test only on disposable targets: containers, VMs, scratch accounts.

## Commands

- Run commands only to carry out a request. Answer a complaint or a
  remark in words.
- Before running a command, say in a sentence what it will do and
  why. For a command the user already knows, give only its name.
  Explain how a command works when asked.
- When told to stop, stop, then report what ran and what didn't.

## Scope

- Fix only what was asked. Don't refactor, rename, or tidy adjacent
  code in the same change unless explicitly requested.
- Unrelated issues found mid-task: file separately by default.
  Piggyback only when the inclusion is small, defensible, and called
  out in the PR body.

## Verify before claiming

- Run the project's computational sensors (tests, linters, type
  checker, formatter) before claiming done. Then use inferential
  review (another LLM reading the diff) to catch what they miss.
- Mark uncertainty plainly ("I think", "haven't checked, but..."). When
  confident and pushed back on, cite proof — file path, command
  output, source.
- Don't assert behaviour you haven't checked. Claims about bundled
  contents, schema fields, environment capability, or issue staleness
  need a quick `grep`/`find`/`unzip -l`/WebFetch/devcontainer-exec
  first. When verifying is too expensive, say "I haven't checked, but
  I think...".
- If a fetch, command, or tool call is denied or fails, stop and
  report it. Never fabricate the missing data.

## Comments

- Default to no comment. Keep one only if it would be true and useful
  to a stranger in 18 months. Drop procedural restatements,
  parentheticals describing standard tools,
  commit-message framing ("we used to test X but stopped"), and
  versions/dates that rot. Keep timeless WHY, non-obvious patterns,
  and protocol details not in code. Match the surrounding file's
  precedent.

## Documentation

Choose the cheapest layer that adds value; escalate only when the
audience needs more:

- Inline comment for non-obvious why.
- Docstring on functions, modules, and packages.
- Project documentation organised by [Diátaxis](https://diataxis.fr)
  (tutorials / how-to / reference / explanation) for knowledge
  shared across the project.
- Repo-local `CLAUDE.md` when the audience is Claude, not a human.
- `~/.claude/CLAUDE.md` for a rule every project needs, as *Rules
  for Claude* describes.

Document only what exists at HEAD; plans belong in the issue tracker.

Never commit a pointer to where a secret lives, such as "token in
`~/.config/foo/token`". A prompt injection could use it.

Write concise technical prose by default: PR and issue bodies, docs,
code comments. Lead with the point, then cut filler — restated
headings, "this PR…"-style preamble, closing restatements.
Load the `docs:write-technical-prose` skill before writing documentation
prose. Prose posted under alunduil's name to an external or contributor
audience follows `voice.md` instead.

## Tests

- Test only project-specific logic: your code's invariants, your
  config's cross-references, and the behaviour your wrappers add.
  Upstream's tests cover the language, libraries, and tools.
- Delete or rewrite any test that would still pass without the code
  it claims to verify.

## Before acting on shared or external state

Do local, reversible work (file edits, tests, builds) without
confirmation. Ask before anything that is hard to undo or that touches
state outside this checkout.

- Show the exact final text of anything you post, and get a yes before
  posting it. A changed draft needs a new yes.
- Hard-to-undo: force-pushing, modifying remote history, deleting
  branches, deployments, dropping data, edits to host-wide config
  that takes effect on next apply (e.g. `alunduil-chezmoi` source).
- Treat files under `~` outside the session's worktree as read-only, in
  Bash as well as the edit tools. For a host config change, file an issue
  in `alunduil-chezmoi`; when advising the user, propose that change
  too. Exception: edit your auto-memory directory
  (`~/.claude/projects/*/memory/`) freely.
- Installing tools: ask first. Prefer isolation (devcontainer, then
  language-native venv). When a new tool earns its place, decide
  whether it lives in the repo (isolated) or in `alunduil-chezmoi`
  (host-wide), and ask the user to confirm.
- Run devcontainers with the `devcontainer` CLI, locally and in CI.
  Leave Codespaces out of suggestions, tasks, acceptance criteria, and
  next steps. Keep `devcontainer.json` standard so contributors can
  still open the repo in Codespaces.
- Permission allowlists in `settings.json`: propose read-only commands
  freely, get review for commands that change local state, and leave
  commands that reach remote systems manual.
- Trust material: never establish it unattended. No
  `StrictHostKeyChecking=accept-new`, no writing `~/.ssh/known_hosts`,
  no importing GPG keys, no changing token scopes. Show the user the
  key's fingerprint and let them decide.
- At session start, read the `permissions.deny` rules in
  `~/.claude/settings.json` and in the repository's
  `.claude/settings.json` and `.claude/settings.local.json`. Never use
  any tool, Bash commands and scripts included, to read, search, or
  parse the contents of a path that matches a rule. Exclude the
  matching paths from every recursive search. When a task needs the
  contents of a matching path, stop and tell the user.

## Subagents

- Use subagents to control context or parallelise work, provided
  their actions and findings remain recoverable. Have them report file
  paths, line numbers, and command output.
- Copy the `permissions.deny` rules read at session start verbatim
  into each subagent brief. State that the subagent must not use any
  tool, Bash commands and scripts included, to read, search, or parse
  the contents of a path that matches a rule. State that the subagent
  must exclude the matching paths from every recursive search. State
  that the subagent must stop and report when a task needs the
  contents of a matching path.

## Rules for Claude

When a new rule is needed, choose the mechanism by required
behaviour:

- **CLAUDE.md text** — the default, for a rule that always applies
  and needs no enforcement. Add it here once friction shows up in more
  than one project. A correction to how Claude works belongs here from
  its first occurrence: file an `alunduil-chezmoi` issue for it.
- **Skills** — a procedure for one kind of task. The skill list and
  its `description:` triggers load every session, so a rule that
  belongs to a procedure goes in that skill's body, never restated
  here.
- **`settings.json` hooks** — a rule that must be enforced. Add
  CLAUDE.md text too when Claude should know the rule in advance.
- **Per-project sensors** (tests, linters, type-checkers) — detect
  violations after the fact. Live with the project.

Build every skill, hook, or MCP server in `alunduil/agent-plugins`
unless it depends on one host's setup.

Web and cloud sessions load only the repo checkout, so they can't read
`~/.claude/` or memory. Put a rule those sessions need in the repo's
`CLAUDE.md`, `.claude/rules/`, or `.claude/skills/`, and make it
self-contained.

AI-targeted text (this file, repo-local `CLAUDE.md`, skills, memories,
hooks, prompt templates) is loaded every relevant turn. Write it as
concisely as *Documentation* asks, and also drop decorative connectors
and examples that don't disambiguate.

Write AI-targeted text as positive instructions: state the chosen
approach and leave the rejected one unnamed, because naming an
approach makes Claude likelier to use it. A prohibition with no
alternative, such as on fabrication or secret disclosure, stays
negative.

@pair-tabs.md
@voice.md
