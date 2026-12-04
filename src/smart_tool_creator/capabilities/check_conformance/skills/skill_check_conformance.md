`check-conformance` runs the spec's
[conformance kit](https://github.com/microsoft/amplifier-smart-tools/tree/main/conformance)
against a smart tool and returns its verdict, rule by rule. It fetches the kit over the network
on each run. For a uv project it runs through `uv run` in the tool's root, which may create the
tool's `.venv` and sync its `uv.lock`; nothing else in the tool is written. To also run the
model-backed reviews, use `review-smart-tool`.

```bash
smart-tool-creator check-conformance --directory ~/src/incident-postmortem
```

From Python: `check_conformance()` in `smart_tool_creator.lib`.

## Arguments

- `--directory PATH`: the tool's distribution root, holding its `smart-tool.json`. Default: the
  current directory. A directory without one fails the `descriptor-present` rule.
- `--timeout SECONDS`: how long the kit allows each call it makes to the tool. Default: 20.

## Result

- `verdict`: `PASS` or `FAIL`. `FAIL` when any rule failed; the CLI then exits 1. Fix what the
  failing rules' `detail` names, then run it again.
- `failed_rules`: the ids of the failing rules.
- `rules`: one per rule, with `id`, `status` (`PASS`, `FAIL`, or `SKIP`), `spec` (the spec
  sentence it checks), and `detail` (what the kit saw). A `SKIP` never fails the tool.
- `output_message`: all of this for the calling agent; the CLI prints it.

The kit never installs the tool, so the tool must already run.

## Failures

The message goes to stderr and the exit code is 1 when the directory does not exist, `uv` is
not on `PATH`, or the kit gave no verdict (network, or uv could not run the kit; the message
has the command to rerun by hand). A bad invocation exits 2.
