---
name: pr-create
description: Open a GitHub PR with a tight body — why this change, what'll surprise the reviewer, how we know it's correct — or add a pull_request_template to a repo. Use when asked to open, create, or draft a pull request, compose or regenerate a PR description, or scaffold a repo's PR template. Composes the Summary/Gotchas/Verification structure, detects an existing template first, and watches the PR until its checks pass and it merges cleanly.
---

# PR create

Compose before opening. The body is the squash-merge commit
context — write it for the reviewer first, the future reader of
`git log` second.

## Pre-flight

```bash
# REST reads — see ~/.claude/CLAUDE.md "GitHub API budget".
branch=$(git branch --show-current)
gh api repos/:owner/:repo/pulls \
  --jq ".[] | select(.head.ref==\"$branch\") | {number, state, url}"  # existing PR for this branch?
git log --oneline main..HEAD          # what this PR actually contains
gh api repos/:owner/:repo/pulls/<N> --jq '{title, body}'   # iterating? read the current title and body
```

- Existing PR for the branch → iterate on it, don't open a second.
- Find the issue this resolves (branch name, commit trailers, the
  task). A PR that closes one carries `Closes #<N>` in the body.

## Detect repo template

```bash
ls .github/pull_request_template.md \
   .github/PULL_REQUEST_TEMPLATE.md \
   .github/PULL_REQUEST_TEMPLATE/ \
   docs/pull_request_template.md 2>/dev/null
```

Template present → fill its sections; don't swap its structure for
ours. Absent → use the structure below.

## Body structure (no template)

Three short blocks. A reviewer should grasp all three in one read; a
block that runs past a few lines is carrying detail the diff already
shows.

- **Summary** — *why this change.* Prose, 1-2 sentences leading with
  the user-visible outcome ("X now works"), not the diff ("set Y to
  Z"). Surface mechanism only when the choice isn't obvious. Link the
  issue; don't re-explain it.
  Bad: "Set `format_space \"#[bg=16]\"` in pair.kdl."
  Good: "Bar paints uniformly black across the format gap, closing the
  lighter strip from #68."
- **Gotchas** — *what'll surprise the reviewer.* A bullet per pointer:
  where to spend attention and why, not an exhaustive risk dump.
  Typical: off-diff state (a label/secret/setting changed remotely), a
  silent-failure mode, a non-obvious constraint, something that reads
  like a typo. Litmus: a gotcha completes "watch out — `___`", not "I
  chose `___` because `___`"; rationale goes to Summary or gets cut.
  Omit when nothing surprises.
  Bad: "Split into two workflows so each trigger is self-documenting."
  Good: "Labeling pins `.../autolabeler@<sha>`, a subpath of the same
  action — not a typo."
- **Verification** — *how we know it's correct.* A bullet per material
  check beyond CI, past tense ("ran X, confirmed Y"). Skip trivial
  steps. Omit the section when CI covers everything; unverified items
  go in Gotchas, not here.

## House rules

- **Draft only.** `draft: true`; the user promotes to ready.
- **Regenerate, don't append.** Adding commits to an open PR → rewrite
  the body from scratch for the new merge state and retitle when the
  outcome changed, via `mcp__github__update_pull_request`. Appending
  each round drifts toward changelog narration. Before the update,
  `diff -u` the live title and body against Claude's last write this
  session, else against the new ones. If they differ, show the diff
  and ask: merge the edits in, overwrite, or stop.
- **Description, not comments.** Carry updates in the body — the single
  source of truth. The only allowed PR comment is a direct reply to an
  existing comment on that PR.
- **External repos use a different voice.** On a repo the user doesn't
  own, the description follows `~/.claude/voice.md` (conversational,
  hedged, first-person) — not the structured blocks above, which are
  for our own repos.

## Open the PR

Propose the body before submitting — a PR is shared state.

Push the branch, then open with `mcp__github__create_pull_request`:

- `title` — imperative subject that names the outcome and parses on
  first read.
- `body` — the blocks above, ending with `Closes #<N>`.
- `head`, `base` — this branch and the repo's default branch; neither
  is inferred.
- `draft: true` — `pr-draft-guard.sh` blocks the call without it.

On a repo the user controls, assign the new PR to the authenticated
login:

```bash
gh api repos/:owner/:repo/issues/<PR#>/assignees \
  -f "assignees[]=$(gh api user --jq .login)" --jq '[.assignees[].login]'
```

Confirm the login appears in the output, because GitHub silently
ignores the request without push access.

## Watch until green

After every push to the PR, watch it until every check passes and it
merges cleanly with its base. Run the wait as a background Bash command
(`run_in_background: true`). Right after a push no check runs exist
yet, and a conflicting PR fires no `pull_request` workflows, so the loop
waits for a workflow run on the head SHA and a known `mergeable` before
reading zero pending as done. `gh event listen` wakes it on each
finished check suite or a new conflict; its timeout catches events
missed between reads and commit statuses, which send no event.

```bash
pr=<N>
url=$(gh api "repos/:owner/:repo/pulls/$pr" --jq .html_url 2>/dev/null)
result="timed out"
while [ "$SECONDS" -lt 3600 ]; do
  read -r sha mergeable state < <(gh api "repos/:owner/:repo/pulls/$pr" \
    --jq '"\(.head.sha) \(.mergeable) \(.state)"' 2>/dev/null)
  [ "$state" = open ] || { result="$state"; break; }
  [ "$mergeable" = false ] && { result=conflict; break; }
  [ "$mergeable" = null ] && { sleep 10; continue; }
  runs=$(gh api "repos/:owner/:repo/actions/runs?head_sha=$sha" --jq .total_count 2>/dev/null)
  pending=$(gh api --paginate "repos/:owner/:repo/commits/$sha/check-runs" \
    --jq '.check_runs[] | select(.status != "completed") | .name' 2>/dev/null | wc -l)
  pending_status=$(gh api "repos/:owner/:repo/commits/$sha/status" \
    --jq '[.statuses[] | select(.state == "pending")] | length' 2>/dev/null)
  [ "${runs:-0}" -gt 0 ] && [ "$pending" -eq 0 ] && [ "${pending_status:-1}" -eq 0 ] &&
    { result=settled; break; }
  gh event listen --resource "$url" --timeout 5m --event \
    com.github.pull_request.check_suite.status.changed.v1,com.github.pull_request.merge_conflict.v1 \
    >/dev/null 2>&1 || true
done
echo "$result at $sha"
gh api --paginate "repos/:owner/:repo/commits/$sha/check-runs" \
  --jq '.check_runs[] | {id, name, conclusion, details_url}'
gh api "repos/:owner/:repo/commits/$sha/status" --jq '.statuses[] | {context, state}'
```

`settled` is green when every check run is `success`, `neutral`, or
`skipped`, and every status is `success`, advisory ones such as
`codecov/patch` included. Fewer check runs than on the PR's previous
head means workflows didn't fire: find out why before calling it green.
A repo whose checks all run outside GitHub Actions never settles; read
its checks directly.

- **`conflict`** → `git fetch origin` and `git merge origin/<base>`
  into the branch, resolve, run the repo's sensors, push, watch again.
- **Failed Actions check** → read the job log:
  `gh api repos/:owner/:repo/actions/jobs/<id>/logs | tail -200` (the
  check run's `id` is the job's). Other checks: read `details_url`.
- **Fix the mechanism that made the check red**: when a generator
  demands rows, fix the generator. Run the sensors, commit, push,
  regenerate the body if the outcome changed, and watch again. File
  what would have caught or prevented the failure, amending the issue
  that owns that automation.
- **Red for a cause outside the PR's scope** → reshape the PR so it
  goes green, or record it as blocked by the issue that fixes the cause
  and end the watch.
- **Red `renovate/*` PR** → leave its branch to Renovate. Carry the
  update over on the session's own branch as a draft PR, and close the
  Renovate PR with "Superseded by #N".
- **Stop and ask** when the same check fails three times, the fix needs
  a decision, or the loop reports `timed out`.
- **`closed`** → end the watch.

Every fix lands as a new commit on a normal push. The watch ends at
green, reported in one line; the user marks the PR ready and merges it.

## Scaffold a repo template

When asked to add a PR template to a repo, write
`.github/pull_request_template.md` — the same three blocks as
HTML-comment prompts the author fills in and deletes:

```markdown
## Summary

<!-- Why this change. Lead with the user-visible outcome, not the diff.
     Link the issue. -->

## Gotchas

<!-- One bullet per surprise: where to spend attention and why.
     Completes "watch out — ___", not "I chose ___ because ___".
     Delete this section if nothing surprises. -->

-

## Verification

<!-- One bullet per material check beyond CI, past tense.
     Delete this section if CI covers everything. -->

-
```

Commit and PR it like any change. Match the repo's existing casing if
it already uses `PULL_REQUEST_TEMPLATE.md` for other GitHub files.

## Procedure

1. Pre-flight: existing PR? what's in `main..HEAD`? which issue closes?
2. Detect a repo template; fill it, else use the standard structure.
3. Compose the three blocks; surface non-obvious choices.
4. Open as a draft with `Closes #<N>`; capture the URL.
5. Assign the PR.
6. Watch until green; fix failures and conflicts, then watch again.
7. Iterating later → check the live title and body for edits, then
   regenerate the whole body and retitle if needed, never append.
   Watch again after the push.
