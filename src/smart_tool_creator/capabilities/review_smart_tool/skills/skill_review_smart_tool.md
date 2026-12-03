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
written to the tool. Each review is saved as JSON outside the tool, and its output names the
file after "Saved to". The reviews of a tool share a folder under:

- Linux: `~/.local/state/smart-tool-creator/reviews/`
- macOS: `~/Library/Application Support/smart-tool-creator/reviews/`
- Windows: `%LOCALAPPDATA%\smart-tool-creator\reviews\`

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

# after fixing what it found, confirm the fixes
confirmed = asyncio.run(review_smart_tool(directory=review.root, previous=review))
```

## Confirming fixes

Running a full review again after a fix starts fresh, so it can report problems that were
there all along. To confirm the fixes instead, re-review: pass the earlier review with
`--previous-review`. A re-review runs only what the earlier review left open: the kit when it
failed, otherwise the spec adherence checks that deviated or were unclear, never the best
practices. Its reviewers read the earlier review and the changes since its `commit`,
committed or still in the working tree. It fails only on a problem that is still there, or a
new one those changes brought in. A problem that was already there, which the earlier review
did not report, is listed under "Also seen" and never fails it; a full review weighs it.

```bash
# 1. the review finds that library-first deviates, and names the file it saved
smart-tool-creator review-smart-tool --directory ~/src/incident-postmortem
#   Saved to ~/.local/state/smart-tool-creator/reviews/incident-postmortem-1a2b3c4d5e6f/20261203T101530123456Z.json
#   Next: fix the required items, then confirm with `smart-tool-creator review-smart-tool --directory ... --previous-review ...`.

# 2. after the fix, only library-first is reviewed again
smart-tool-creator review-smart-tool \
  --directory ~/src/incident-postmortem \
  --previous-review ~/.local/state/smart-tool-creator/reviews/incident-postmortem-1a2b3c4d5e6f/20261203T101530123456Z.json
#   Fixed since the earlier review: Everything works from the library.
#   Next: nothing to fix.
```

When a re-review still finds a required item, its own "Next" line names its own saved file to
confirm with next. When the earlier kit failed and passes now, the next step is a full review,
since no reviewer ran before.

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
- `--previous-review PATH`: an earlier review of the same tool, the JSON file its output names
  after "Saved to". Makes this a re-review (see Confirming fixes), which takes no `--tier` or
  `--check`. In the library, `previous` takes the `SmartToolReview` itself: the one an earlier
  call returned, or `SmartToolReview.model_validate_json` of the file. An open check no longer
  on the checklist is skipped, and the message names it.
- `intelligence`, library only: the `Intelligence` implementation the reviewers run through,
  which wins over `agent_provider`; `resolve_intelligence(agent_provider)` when omitted. Tests
  inject a fake.

## Result

`SmartToolReview` carries `root`, the reviewed tool's distribution root; `conformance`, the
kit's `ConformanceReport`; `spec_adherence`, the `SpecAdherenceReport`; `best_practices`, the
`BestPracticesReport`; `incomplete`, each tier that did not finish, with its `tier`, `code`,
`message`, and `remedy`; `failed`, whether the kit failed, a spec check deviates, or a tier
did not finish; `commit`, the tool's git `HEAD` when the review started, None outside a git
repository; `saved_to`, the JSON file the review was saved to, None when it could not be
saved (the message then says why, and the review still stands); `creator_version`, the
smart-tool-creator version that made it; and `output_message`, which
is what the CLI prints: a summary line with the
number of required fixes and optional suggestions and the kit's verdict, then the required
fixes (failing kit rules and spec deviations), then the optional suggestions, then what is
already fine, any tier that did not finish, where the review was saved, and the next step.
Findings carry `title`,
`summary`, and `why`, and best practice findings also `skip_when`. Each report is the same one its own capability returns, and
is None when its tier was not selected, had no check selected, did not finish, or the kit
failed first. See those capabilities' `--help` for their fields.

In a re-review, the summary line counts only required fixes, and the message adds a "Fixed
since the earlier review" line and an "Also seen, not part of this re-review" section apart
from the required fixes. Each spec adherence finding then carries `earlier_status`, its
status in the earlier review, and `also_seen`, a sentence each with its `path:line`. When
another version of smart-tool-creator made the earlier review, the message says so, since
its checks may have changed since.

Partial completion is a valid outcome: when one reviewer tier fails, the other still runs to
its end and its report is returned, `incomplete` names the tier that failed and why, and the
CLI exits 1. When nothing finished at all, the first failure is raised instead.

The CLI exits 1 when the kit failed, a spec check deviates, or a tier did not finish.
Suggestions and "Also seen" never change the exit code.

## Presenting the result

`output_message` opens with a paragraph for the calling agent; follow it. Present the result
in plain words, and lead with the count from its summary line. Keep required fixes and
optional suggestions apart, and say which is which: required means a rule of the spec (the
CLI exits 1), optional means a best practice the author weighs. Give one short paragraph per
item: the problem, the fix, and why it matters, and for a suggestion also when it is fine to
skip. In a re-review, say what is fixed, and present "Also seen" apart from the required
fixes, as problems that were already there and are not required. Leave out evidence paths and
spec quotes unless the user asks, and offer them. Do not paste the whole output, and do not state anything it does not say unless your own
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
reviewer runs, and the intelligence preflight. With `--previous-review`, also: an earlier
review of another tool, `--tier` or `--check` given with it, or an earlier review that leaves
nothing to re-review, whose remedy is a full review; and, at the CLI, a file that cannot be
read or is not a review, named with its path, or one another version saved and this one
cannot read, whose remedy is a full review. After that: the kit produced no verdict, or
every selected reviewer tier failed with nothing else finished. A bad invocation exits 2, as
does a `--max-parallel-reviews` below 1 or a `--tier` that is not a tier.
