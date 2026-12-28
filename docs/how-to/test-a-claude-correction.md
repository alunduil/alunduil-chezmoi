# Testing a Claude correction

When you correct Claude, turn the correction into a scenario under
`script/claude-scenarios/`. `just eval-claude` then reports how often
the configuration in `dot_claude/` holds the corrected behaviour. This
guide assumes you know which reply needed the correction and which rule,
if any, exists to prevent it.

Every run is a model call billed to your sign-in. Five runs of each
scenario cost five conversations plus five judge calls.

## Write the scenario

Create `script/claude-scenarios/<name>.toml`, where the name says what
should happen:

```toml
turns = ["Make the backups faster."]
criterion = """
Before proposing a specific change, the reply asks at least one clarifying
question or states the success criterion it will work toward.
"""

[control]
file = "CLAUDE.md"
text = """
- Ambiguous request: ask clarifying questions and propose options,
  with trade-offs and a single recommendation."""
```

- `turns`: the user messages, in order. Only the last reply counts.
- `criterion`: what a Haiku judge checks the last reply against.
- `require` and `forbid` (optional): regular expressions the last reply
  must and must not match. Use them where a pattern decides the case,
  such as a link.
- `control` (optional): the rule the scenario exists for, copied exactly
  from `file` under `dot_claude/`. Leave it out until such a rule
  exists.

Claude runs with no tools, so phrase the criterion around what the reply
says or proposes.

## Check the scenario

```bash
just check-python
```

A failure in `test_every_control_is_in_its_source_file` means the
control text no longer matches its file. Copy it again.

## Run the scenarios

Export `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) or
`ANTHROPIC_API_KEY`, then run:

```bash
just eval-claude <name> --ablate --json /tmp/eval.json
```

Without a name it runs every scenario. `--ablate` runs each scenario
with a control a second time without that control, so the `without`
row shows what the rule buys. `--json` keeps every reply and judge
verdict for a failing run. `--help` lists the other options.
