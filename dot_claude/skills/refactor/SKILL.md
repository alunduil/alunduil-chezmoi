---
name: refactor
description: Improve a pull request's diff, code and prose alike, by applying refactorings from Fowler's Refactoring catalog pass after pass until a pass finds nothing worth changing. Use when asked to refactor or improve a PR or branch with Fowler's refactorings, or to repeat refactoring passes to a fixed point. Commits one named, behaviour-preserving refactoring at a time.
---

# Refactor

Each pass, a fresh subagent names the smells in the diff, and this
session applies each one as a catalog refactoring with its own commit.
The loop ends at the fixed point: a pass that commits nothing.
`/simplify` is a single unnamed cleanup pass. This skill names every
step in Fowler's vocabulary and repeats until nothing changes.

## Input

- A PR number: `gh api repos/:owner/:repo/pulls/<N> --jq .base.ref`
  gives `<base>`. On someone else's PR, run one pass and hand its
  findings to the user to relay.
- No PR: `<base>` is the default branch.

Run `git fetch origin <base>` first. Every pass reads
`git diff origin/<base>...HEAD`, so it sees the commits earlier passes
made.

Scope is the lines the diff adds or changes. A refactoring that needs
edits outside them, such as renaming a symbol used elsewhere, goes in
the final report and stays unapplied.

## Discover sensors

Find the repo's sensors before the first pass: `just check`, `prek run
--all-files`, the test command in `CLAUDE.md`/`AGENTS.md`, or the CI
workflows. Run them once. A red baseline is the finding: report it and
stop, because a refactoring needs a green run to prove it preserved
behaviour.

## A pass

1. Spawn a new `general-purpose` subagent each pass with the prompt
   below. A fresh one has no memory of earlier passes, so it judges the
   current text instead of its own earlier proposals.
2. Skip a finding that matches one already rejected, declined, or out
   of scope in an earlier pass; it keeps its earlier reason.
3. Apply the rest in rank order, one at a time:
   1. Make the single change the finding names.
   2. Run the sensors.
   3. Green: commit with a subject naming the catalog entry and its
      target ("Extract function for page parsing", "Move statement on
      the retry limit to Remediation").
   4. Red: discard the change, new files included, and record the
      finding as rejected, with the failure.
   5. Decline a finding that would make the text worse for its readers,
      and record why.
4. Drop a finding that no longer applies because an earlier change in
   this pass removed or moved its text.

### Subagent prompt

Fill in the angle-bracket fields:

```text
Find refactoring opportunities in the lines this diff adds or changes,
using Martin Fowler's catalog (https://refactoring.com/catalog/) and
the smell names from Refactoring, 2nd edition, chapter 3. Report only.
Do not edit files.

Diff: `<diff command>`. Read surrounding code for context. Report only
findings whose current text and replacement both sit on changed
lines.

Readers: <who reads this code or prose and what they already know>.
Repo conventions: <CLAUDE.md/AGENTS.md path, and for prose any format
the docs require>.

For prose, use these equivalents:
- Move Statement / Move Function: a fact in the wrong section.
- Extract Function: a paragraph doing two jobs.
- Inline Function / Remove Dead Code: a section or bullet that adds
  nothing.
- Consolidate Duplicate Conditional Fragments: the same fact said twice.
- Rename Variable: one thing under several names.
- Split Phase: chronology tangled with analysis.
- Replace Magic Literal: an unexplained number.

For each finding give: file and line, the smell, the catalog
refactoring, the current text, and the replacement text. Rank by value.
Skip anything that is only a matter of taste. Keep the report under
400 words. An empty report is a valid answer.
```

## Stop

- **Fixed point**: a pass commits nothing.
- **Oscillation**: a finding would return text to a state an earlier
  pass left behind: Inline after Extract, a Move back to an earlier
  location, a Rename back to any earlier name. Stop without applying it
  and report the findings that form the cycle.

## Report

End with one entry per pass: smells found, refactorings committed with
their short SHAs, and each finding left unapplied with its reason
(rejected by a sensor, declined, outside the diff, or oscillation).
When the PR is ours, push the branch and regenerate its description
with the `pr-create` skill.
