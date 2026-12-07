`review-smart-tool` is the default way to check a smart tool. It runs the spec's conformance
kit first, as a gate; when the kit passes, it runs the spec adherence and best practices
reviews together. For only one of them, use `check-conformance`, `check-spec-adherence`, or
`check-best-practices`. The kit is fetched over the network and may create the tool's `.venv`
and sync its `uv.lock`; the model reviewers change nothing in the tool. It takes minutes. Each
review is saved as JSON, at the path the output names after "Saved to", under:

- Linux: `~/.local/state/smart-tool-creator/reviews/`
- macOS: `~/Library/Application Support/smart-tool-creator/reviews/`
- Windows: `%LOCALAPPDATA%\smart-tool-creator\reviews\`

```bash
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem --tier conformance --tier spec-adherence  # no best practices
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem --check library-first --check current-models  # only these, no kit
```

From Python: `review_smart_tool()` in `smart_tool_creator.lib`, async (`asyncio.run`).

## Confirming fixes

A full review after a fix starts fresh, so it can report problems that were there all along.
To confirm the fixes instead, pass the earlier review's saved file with `--previous-review`.
This re-review runs only what was left open: the kit if it failed, otherwise the spec adherence
checks that deviated or were unclear, never the best practices. Its reviewers read the earlier
review and the changes since its `commit`, committed or not. It fails only on a problem still
there or one those changes brought in. Older problems it notices are listed under "Also seen"
and never fail it.

```bash
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem
#   Saved to ~/.local/state/smart-tool-creator/reviews/incident-postmortem-1a2b3c4d5e6f/20261203T101530123456Z.json
# after fixing the required items:
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem \
  --previous-review ~/.local/state/smart-tool-creator/reviews/incident-postmortem-1a2b3c4d5e6f/20261203T101530123456Z.json
```

Each review's "Next" line names the file to confirm against next. When the earlier kit failed
and now passes, run a full review next, since no reviewer ran before.

From Python, pass `previous=` a `SmartToolReview`: the one an earlier call returned, or
`SmartToolReview.model_validate_json` of the saved file.

## Arguments

- `--directory PATH`: the tool's distribution root, holding its `smart-tool.json` (parents are
  not searched). Default: the current directory.
- `--tier TIER`: repeatable; `conformance`, `spec-adherence`, or `best-practices`. Default:
  every tier. Library: `tiers`, a list.
- `--check ID`: repeatable; a check id from either checklist (see
  `smart-tool-creator check-spec-adherence --help` and `check-best-practices --help`). Exactly
  those checks run, and the kit only when `--tier conformance` is also given. Each check's tier
  must be among the selected tiers.
- `--agent-provider NAME`: one of `{{ agent_providers | join: "`, `" }}`. Default: the first
  installed, in that order.
- `--model ID`: a model id of that agent provider (`<provider>/<model>` for `amplifier-agent`);
  `list-intelligence-models` lists them. Default: `{{ default_review_models.copilot }}` on
  `copilot`, `{{ default_review_models["amplifier-agent"] }}` on `amplifier-agent`,
  `{{ default_review_models.codex }}` on `codex`, `{{ default_review_models.claude }}` on `claude`.
- `--reasoning-effort LEVEL`: `low`, `medium`, `high`, `xhigh`, or `max`. Default:
  `{{ default_review_reasoning_effort }}`, or none for a model that takes none.
- `--max-parallel-reviews N`: how many reviewer runs go at once, across both review tiers, 1 or
  more. Default: `{{ default_max_parallel_reviews }}`.
- `--timeout SECONDS`: how long each reviewer may take; one that runs out of time fails like any
  other reviewer. Default: no limit. Library: `timeout_seconds`.
- `--previous-review PATH`: the saved JSON of an earlier review of the same tool; makes this a
  re-review. Not with `--tier` or `--check`.
- `intelligence`: library only; an `Intelligence` to run through instead of `agent_provider`,
  for tests.

## Result

- `failed`: true when the kit failed, a spec check deviates, or a tier did not finish; the CLI
  then exits 1. Suggestions and "Also seen" never fail it.
- `conformance`, `spec_adherence`, `best_practices`: the reports `check-conformance`,
  `check-spec-adherence`, and `check-best-practices` return (see their `--help`). Null when the
  tier was not selected, had no check selected, did not finish, or the kit failed first.
- `incomplete`: each tier that did not finish, with `tier`, `code`, `message`, and `remedy`.
  The other tier still finishes and its report is returned. When nothing finished, the first
  failure is raised instead.
- `commit`: the tool's git `HEAD` when the review started; null outside a git repository.
- `saved_to`: the saved JSON file; null when it could not be saved, which the message explains.
  The review still stands.
- `output_message`: what the CLI prints: a summary line counting required fixes and optional
  suggestions, then each of those, what is fine, where it was saved, and the next step.

In a re-review, the summary line counts only required fixes, the message adds "Fixed since the
earlier review" and "Also seen, not part of this re-review", and each spec adherence finding
also carries `earlier_status` and `also_seen`. When another version of smart-tool-creator made
the earlier review, the message says so, since its checks may differ.

## Presenting the result

Follow the paragraph `output_message` opens with. Lead with the count from its summary line.
Keep required fixes and optional suggestions apart and say which is which: required means a
spec rule (the CLI exits 1), optional means a best practice the author weighs. Give one short
paragraph per item: the problem, the fix, and why it matters, and for a suggestion also when it
is fine to skip. In a re-review, say what is fixed, and present "Also seen" apart, as problems
that were already there and are not required. Leave out evidence paths and spec quotes unless
the user asks, and offer them. Do not paste the whole output, and do not add claims it does not
make unless your own investigation supports them.

## Failures

The message goes to stderr and the exit code is 1. Found before anything is spent: an unknown
check, a check whose tier is left out, a missing directory, `uv` not on `PATH` when the kit
runs, no `smart-tool.json` when a reviewer runs (run `init` first), or an agent provider that
is not installed or signed in (the message names what to install or set; see Prerequisites in
`smart-tool-creator --help`). With `--previous-review`, also: a review of another tool,
`--tier` or `--check` given with it, or a file that cannot be read or is not a review. When the
earlier review leaves nothing to re-review, or another version saved it and this one cannot
read it, run a full review instead. Later: the kit gave no verdict, or every selected review
tier failed. A bad invocation, including an unknown `--tier`, or `--max-parallel-reviews` or
`--timeout` below 1, exits 2.
