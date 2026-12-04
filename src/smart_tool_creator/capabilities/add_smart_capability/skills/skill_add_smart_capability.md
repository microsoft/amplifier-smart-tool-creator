`add-smart-capability` adds one model-backed capability to an existing smart tool. An agent
implements it in the tool's library, exposes it from the CLI, writes its tests and docs, then
runs the tool's checks (`uv run pytest`, `prek run --all-files`, and the conformance kit) and
fixes what fails. It edits the tool's files in place and commits nothing, so review the result
with `git diff`.

```bash
smart-tool-creator add-smart-capability \
  "Given an incident id, draft a blameless postmortem from its chat transcript and alert timeline: summary, impact, contributing factors, and action items with owners" \
  --directory ~/src/incident-postmortem \
  --context "Fetch through the client in src/incident_postmortem/platform.py" \
  --context ~/notes/postmortem-template.md
```

From Python: `add_smart_capability()` in `smart_tool_creator.lib`, async (`asyncio.run`).
`context` is a list of strings.

## Arguments

- `REQUEST`: the whole brief for one capability: what it does, for whom, and what it takes in
  and gives back. Required.
- `--directory PATH`: the smart tool to extend. Default: the current directory. It must hold a
  `smart-tool.json` at its root (parents are not searched) and an `Intelligence` interface at
  `src/<package>/intelligence/interface.py`, which a tool made with `--no-agent-providers` lacks.
- `--context TEXT`: repeatable; notes, or paths to files the agent reads before it designs
  anything. Name paths rather than pasting their contents.
- `--agent-provider NAME`: one of `{{ agent_providers | join: "`, `" }}`. Default: the first
  installed, in that order.
- `--model ID`: a model id of that agent provider (`<provider>/<model>` for `amplifier-agent`);
  `list-intelligence-models` lists them. Default: `{{ default_intelligence_models.copilot }}`
  on `copilot`, `{{ default_intelligence_models["amplifier-agent"] }}` on `amplifier-agent`,
  `{{ default_intelligence_models.codex }}` on `codex`, `{{ default_intelligence_models.claude }}`
  on `claude`.
- `--reasoning-effort LEVEL`: `low`, `medium`, `high`, `xhigh`, or `max`. Default:
  `{{ default_intelligence_reasoning_effort }}`, or none for a model that takes none.
- `intelligence`: library only; an `Intelligence` to run through instead of `agent_provider`,
  for tests.

## Result

- `report`: the agent's final message: the capability, the files it touched, the command to
  try it, and caveats.
- `checks`: one per check with `name`, `command`, `status` (`passed`, `failed`, or
  `skipped`), and `output` (the end of a failure's output, or why it was skipped). prek is
  skipped when the tool has no `.pre-commit-config.yaml` or `prek` is not on `PATH`; the
  conformance kit is skipped when it could not run.
- `fix_rounds`: extra agent runs spent on failing checks, at most 2.
- `output_message`: all of this for the calling agent; the CLI prints it.

When a check still fails at the end, the CLI exits 1. The edits stay in the working tree either
way, as they do when the call is cancelled or interrupted with Ctrl-C.

## Failures

The message goes to stderr and the exit code is 1. Found before the agent starts: no
`smart-tool.json` (run `init` first), no `Intelligence` interface, an empty request, `uv` not
on `PATH`, or an agent provider that is not installed or signed in (the message names what to
install or set; see Prerequisites in `smart-tool-creator --help`). If the agent itself fails,
check `git status` in the tool for partial edits. A bad invocation exits 2.
