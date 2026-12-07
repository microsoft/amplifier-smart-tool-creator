`check-spec-adherence` reviews a smart tool against the rules of the
[spec](https://github.com/microsoft/amplifier-smart-tools) the conformance kit cannot decide,
such as whether the library holds every capability. It does not run the kit; `review-smart-tool`
runs both and is the usual choice. Model reviewers read the tool and may read the web, each
with a scratch directory outside the tool that is removed afterwards; nothing in the tool
changes. It takes minutes.

```bash
smart-tool-creator check-spec-adherence --directory ~/src/incident-postmortem
smart-tool-creator check-spec-adherence --check library-first --check capability-help  # only these
```

From Python: `check_spec_adherence()` in `smart_tool_creator.lib`, async (`asyncio.run`).
`spec_checks()` returns the checklist without running anything.

## Arguments

- `--directory PATH`: the tool's distribution root, holding its `smart-tool.json` (parents are
  not searched). Default: the current directory.
- `--check ID`: repeatable; a check id from the checklist below. Default: every check.
- `--agent-provider NAME`: one of `{{ agent_providers | join: "`, `" }}`. Default: the first
  installed, in that order.
- `--model ID`: a model id of that agent provider (`<provider>/<model>` for `amplifier-agent`);
  `list-intelligence-models` lists them. Default: `{{ default_review_models.copilot }}` on
  `copilot`, `{{ default_review_models["amplifier-agent"] }}` on `amplifier-agent`,
  `{{ default_review_models.codex }}` on `codex`, `{{ default_review_models.claude }}` on `claude`.
- `--reasoning-effort LEVEL`: `low`, `medium`, `high`, `xhigh`, or `max`. Default:
  `{{ default_review_reasoning_effort }}`, or none for a model that takes none.
- `--max-parallel-reviews N`: how many reviewer runs go at once, 1 or more. Default:
  `{{ default_max_parallel_reviews }}`.
- `--timeout SECONDS`: how long each reviewer may take; one that runs out of time fails like any
  other reviewer. Default: no limit. Library: `timeout_seconds`.
- `intelligence`: library only; an `Intelligence` to run through instead of `agent_provider`,
  for tests.

## Checklist

Checks indented under a name share one reviewer run; every other check has its own.

```
library-first             the library holds every capability; the CLI and help only wrap it
is-smart                  at least one capability gets its result from a model
context-as-data           the library takes context as content, a path only at the CLI
stdout-and-stderr         results on stdout, diagnostics on stderr
state-changes-are-clear   every file and other change is named, none in the install tree
actions-and-next-steps    results say what was done and what next; partial results and failures are plain
minor
  capability-help           every capability's --help is enough to call it and read its result
  smart-capabilities-clear  a caller can tell which capabilities use AI
  unconfigured-smarts-fail  a smart path with nothing configured fails and names what to configure
  says-what-it-is-for       the manifest, the tool's --help, and any Agent Skill say what the tool is for
```

## Result

- `findings`: one per check, in checklist order, with `id`, `title`, `status`, `summary` (one
  sentence), `suggestion` (what to change; empty when the tool adheres), `why`, `spec` (the spec
  sentences, each with `file` and `sentence`), and `evidence` (each with a `path:line` or URL).
- `status`: `adheres`, `deviates`, `not-applicable` (the tool lacks what the check is about),
  or `unclear` (the evidence does not settle it, or the reviewer returned no finding).
- `deviating`: the ids that deviate. The CLI exits 1 when any do.
- `output_message`: the required fixes, the checks already met, and the next step; the CLI
  prints it.

## Presenting the result

Follow the paragraph `output_message` opens with. Lead with the count from its summary line.
Everything it lists is required: a spec rule the tool does not meet yet. Give one short
paragraph per item: the problem, the fix, and why it matters. Leave out evidence paths and spec
quotes unless the user asks, and offer them. Do not paste the whole output, and do not add
claims it does not make unless your own investigation supports them.

## Failures

The message goes to stderr and the exit code is 1. Found before any reviewer runs: no
`smart-tool.json` (run `init` first), an unknown `--check` id (the message lists the valid
ones), or an agent provider that is not installed or signed in (the message names what to
install or set; see Prerequisites in `smart-tool-creator --help`). A reviewer that fails fails
the run once the others finish; run it again. A bad invocation, including
`--max-parallel-reviews` or `--timeout` below 1, exits 2.
