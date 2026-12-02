`review-smart-tool` is the default way to check a smart tool against the
[spec](https://github.com/microsoft/amplifier-smart-tools) and beyond it. It runs three
tiers: the spec's conformance kit (`check-conformance`), the spec adherence review of what the
kit cannot decide (`check-spec-adherence`), and the best practices review of what the author
may improve (`check-best-practices`). Use one of those three directly when only one tier is
wanted.

The kit runs first and is a gate: when it fails, no reviewer runs and the report says to fix
the failing rules first. Then the reviewers of both model-backed tiers run together under one
`--max-parallel-reviews` limit, so selecting both does not double the load on the provider.
Reviewers change nothing in the tool, each works with a scratch directory of its own outside
the tool, and they may read the web. The kit, for a uv project, runs through `uv run` in the
tool's root, which may create the tool's `.venv` and sync its `uv.lock`; nothing else is
written to the tool.

```bash
# everything: the kit, then every reviewer run of both tiers
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem

# the kit and the spec adherence review only
smart-tool-creator review-smart-tool \
  --directory ~/src/incident-postmortem \
  --tier conformance \
  --tier spec-adherence

# exactly two checks, one from each checklist, with no kit
smart-tool-creator review-smart-tool \
  --directory ~/src/incident-postmortem \
  --check actions-and-next-steps \
  --check current-models
```

```python
import asyncio
from pathlib import Path

from smart_tool_creator.lib import review_smart_tool

review = asyncio.run(review_smart_tool(directory=Path("~/src/incident-postmortem").expanduser()))
review.failed, review.conformance, review.spec_adherence, review.best_practices, review.incomplete
```

## Arguments

- `--directory PATH`: the smart tool's distribution root; the current directory when
  omitted. The reviewers need a `smart-tool.json` at its root, and no parent is searched.
- `--tier TIER`: repeatable; `conformance`, `spec-adherence`, or `best-practices`. Every
  tier when omitted. In the library, `tiers` is a list of the same names.
- `--check ID`: repeatable; a check id from either checklist (`spec_checks()` and
  `best_practice_checks()` in the library; the ids are unique across both). Exactly those
  checks run, and the kit runs only when `--tier conformance` is also given. A check whose
  tier `--tier` leaves out is refused, and so is an id on neither checklist, naming the ids
  that are.
- `--agent-provider`: what the agent runs through, `{{ agent_providers | join: "` or `" }}`. The
  first installed, in that order, when omitted.
- `--model`: the model the reviewers run on: a Copilot model id for `copilot`,
  `<provider>/<model>` for `amplifier-agent` (for instance `anthropic/claude-opus-5-5`), a
  Codex model id for `codex`, a Claude model id for `claude`.
  Defaults to `{{ default_review_models.copilot }}` on `copilot`,
  `{{ default_review_models["amplifier-agent"] }}` on `amplifier-agent`,
  `{{ default_review_models.codex }}` on `codex`, and
  `{{ default_review_models.claude }}` on `claude`.
- `--reasoning-effort`: how hard the model thinks before it answers, one of `low`, `medium`,
  `high`, `xhigh`, `max`. Defaults to `{{ default_review_reasoning_effort }}`, or none for a model that takes
  none. Applies to every agent provider.
- `--max-parallel-reviews N`: how many reviewer runs of both tiers go at once, 1 or more; the
  rest wait their turn. Defaults to `{{ default_max_parallel_reviews }}`.
- `intelligence`, library only: the `Intelligence` implementation the reviewers run through,
  which wins over `agent_provider`; `resolve_intelligence(agent_provider)` when omitted. Tests
  inject a fake.

## Result

`SmartToolReview` carries `root`, the reviewed tool's distribution root; `conformance`, the
kit's `ConformanceReport`; `spec_adherence`, the `SpecAdherenceReport`; `best_practices`, the
`BestPracticesReport`; `incomplete`, each tier that did not finish, with its `tier`, `code`,
`message`, and `remedy`; `failed`, whether the kit failed, a spec check deviates, or a tier
did not finish; and `output_message`, which is what the CLI prints: a summary line with the
number of required fixes and optional suggestions and the kit's verdict, then the required
fixes (failing kit rules and spec deviations), then the optional suggestions, then what is
already fine, any tier that did not finish, and the next step. Findings carry `title`,
`summary`, and `why`, and best practice findings also `skip_when`. Each report is the same one its own capability returns, and
is None when its tier was not selected, had no check selected, did not finish, or the kit
failed first. See those capabilities' `--help` for their fields.

Partial completion is a valid outcome: when one reviewer tier fails, the other still runs to
its end and its report is returned, `incomplete` names the tier that failed and why, and the
CLI exits 1. When nothing finished at all, the first failure is raised instead.

The CLI exits 1 when the kit failed, a spec check deviates, or a tier did not finish.
Suggestions never change the exit code.

## Presenting the result

`output_message` opens with a paragraph for the calling agent; follow it. Present the result
in plain words, and lead with the count from its summary line. Keep required fixes and
optional suggestions apart, and say which is which: required means a rule of the spec (the
CLI exits 1), optional means a best practice the author weighs. Give one short paragraph per
item: the problem, the fix, and why it matters, and for a suggestion also when it is fine to
skip. Leave out evidence paths and spec quotes unless the user asks, and offer them. Do not
paste the whole output, and do not state anything it does not say unless your own
investigation supports it.

## Failures

Model-backed when a reviewer tier is selected: it runs through the agent provider
`--agent-provider` names. `copilot` runs through GitHub Copilot, signed in as the GitHub
CLI's user, so `gh` must be installed and `gh auth login` completed with an account that has
a Copilot subscription. `amplifier-agent` runs through Amplifier Agent and needs the
credentials of the model provider `--model` names, for instance `OPENAI_API_KEY` for
`openai/...`; see https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md.
`codex` runs through OpenAI Codex, with the Codex CLI signed in with ChatGPT or an API key;
see https://developers.openai.com/codex/auth. `claude` runs through the Claude Agent SDK and
needs `ANTHROPIC_API_KEY` or a cloud provider's credentials; see
https://code.claude.com/docs/en/agent-sdk/quickstart. An agent provider that is not
installed fails with the command that installs it. With nothing configured it fails
immediately and names what to set; it never falls back to a deterministic answer. The kit
needs `uv` and the network.

A failure prints its message to stderr and exits 1. Found before the kit runs or a token is
spent: no tier or no check selected, an unknown tier or check, a check whose tier is left
out, the directory missing, `uv` not on `PATH` when the kit runs, no `smart-tool.json` when a
reviewer runs, and the intelligence preflight. After that: the kit produced no verdict, or
every selected reviewer tier failed with nothing else finished. A bad invocation exits 2, as
does a `--max-parallel-reviews` below 1 or a `--tier` that is not a tier.
