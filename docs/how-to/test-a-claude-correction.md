# Testing a Claude correction

When you correct Claude, turn the correction into a scenario under
`script/claude-eval/scenarios/`. `just eval-claude` then reports how
often the configuration in `dot_claude/` holds the corrected behaviour,
with and without the rule written for it. This guide assumes you know
which reply needed the correction and which rule, if any, exists to
prevent it.

Your sign-in pays for every run: one model call for the reply and one
for the judge.

## Write the scenario

Create `script/claude-eval/scenarios/<name>.yaml`, a
[promptfoo test case](https://www.promptfoo.dev/docs/configuration/test-cases/)
whose `description` is `<name>`:

```yaml
description: ambiguous-request
vars:
  turn: Make the backups faster.
assert:
  - type: llm-rubric
    value: >-
      Before proposing a specific change, the reply asks at least one
      clarifying question or states the success criterion it will work
      toward.
```

- `turn`: the user's message. Quote any earlier exchange the scenario
  needs inside it.
- `llm-rubric`: what the judge, Haiku, checks the reply against.
- `regex` and `not-regex`: patterns the reply must and must not match.
  Use them where a pattern decides the case, such as a link.

Claude runs with no tools, so phrase the criteria around what the reply
says or proposes.

## Name the rule it tests

When a rule exists for the scenario, add it to
`script/claude-eval/controls.toml`, copied exactly from its file under
`dot_claude/`:

```toml
[[control]]
scenario = "ambiguous-request"
file = "CLAUDE.md"
text = """
- Ambiguous request: ask clarifying questions and propose options,
  with trade-offs and a single recommendation."""
```

The `without` rows run with every listed rule removed.

## Check the scenario

```bash
just check-python
```

A failure in `test_every_control_is_in_its_source_file` means a
control's text no longer matches its file. Copy it again.

## Run the scenarios

CI runs every scenario on a pull request that changes `dot_claude/` or
`script/claude-eval/`. The pass rates appear in the job summary of the
**Score Claude against its corrections** check.

To run them yourself, export `CLAUDE_CODE_OAUTH_TOKEN` (from
`claude setup-token`) or `ANTHROPIC_API_KEY`, then run:

```bash
just eval-claude --filter-pattern '^ambiguous-request$'
```

It prints a pass-rate table for each scenario, with and without its
rule. Other arguments pass through to `promptfoo eval`, such as
`--repeat` to change the default of 5 runs, or `--output` to keep every
reply and verdict.
