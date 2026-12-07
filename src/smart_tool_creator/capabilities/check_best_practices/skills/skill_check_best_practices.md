`check-best-practices` reviews a smart tool for practices beyond the
[spec](https://github.com/microsoft/amplifier-smart-tools) that make it easier to adopt and
keep current, such as current models and SDKs and a clear README. Its findings are suggestions
for the author, never failures. `review-smart-tool` runs it with the kit and the spec adherence
review and is the usual choice. Model reviewers read the tool and the web (model lists, package
registries, SDK releases), each with a scratch directory outside the tool that is removed
afterwards; nothing in the tool changes. It takes minutes.

```bash
smart-tool-creator check-best-practices --directory ~/src/incident-postmortem
smart-tool-creator check-best-practices --check current-models --check current-sdks  # only these
```

From Python: `check_best_practices()` in `smart_tool_creator.lib`, async (`asyncio.run`).
`best_practice_checks()` returns the checklist without running anything.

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
models-and-sdks
  current-models            default models are the current generation of their family
  current-sdks              AI and agent SDKs are recent, with a routine that keeps them so
cross-platform              installs and runs on Windows, macOS, and Linux
low-minimums                version floors no newer than needed, caps at the next major
accessible-requirements     a new user can meet the requirements, or has a second route
user-facing-area            the README gets a person from what it is to a first result in minutes
scales-with-models          no structure that a better model would need rewritten
```

## Result

- `findings`: one per check, in checklist order, with `id`, `title`, `status`, `summary` (one
  sentence), `suggestion` (what to change; empty when the tool follows the practice),
  `practice`, `why`, `skip_when` (when the author can reasonably leave it aside), and
  `evidence` (each with a `path:line` or a URL and the date it was read).
- `status`: `good`, `suggestion`, `not-applicable` (the tool lacks what the practice is about),
  or `unclear` (the evidence does not settle it, for example an unreachable web source, or the
  reviewer returned no finding).
- `suggestions`: the ids with a suggestion. The CLI exits 0 on a finished review, whatever it
  suggests.
- `output_message`: the suggestions, the practices already followed, and the next step; the
  CLI prints it.

## Presenting the result

Follow the paragraph `output_message` opens with. Lead with the count from its summary line.
Nothing it lists is required: each item is a practice the author weighs. Give one short
paragraph per item: the problem, the suggestion, why it matters, and when it is fine to skip.
Leave out evidence paths unless the user asks, and offer them. Do not paste the whole output,
and do not add claims it does not make unless your own investigation supports them.

## Failures

The message goes to stderr and the exit code is 1. Found before any reviewer runs: no
`smart-tool.json` (run `init` first), an unknown `--check` id (the message lists the valid
ones), or an agent provider that is not installed or signed in (the message names what to
install or set; see Prerequisites in `smart-tool-creator --help`). A reviewer that fails fails
the run once the others finish; run it again. A bad invocation, including
`--max-parallel-reviews` or `--timeout` below 1, exits 2.
