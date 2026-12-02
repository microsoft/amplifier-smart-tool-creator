`check-best-practices` reviews a smart tool for practices beyond the
[spec](https://github.com/microsoft/amplifier-smart-tools) that make it easier to adopt and
keep current: current models and SDKs, reach on every operating system, low version floors,
requirements a new user can meet, a clear README, and smart capabilities that get better as
models do. Its findings are suggestions for the tool's author, never failures. Use
`review-smart-tool` to run it together with the kit and the spec adherence review.

Up to `--max-parallel-reviews` reviewer runs go at once, each in the tool's root, and each
answers its checks with one finding per check. Reviewers change nothing in the tool. Each gets
a scratch directory of its own outside the tool for clones and downloads, removed when it
ends, and reads the web where a check asks what is current: a vendor's model list, a package
registry, an SDK's releases. Evidence from the web carries its URL and the date it was read.

```bash
smart-tool-creator check-best-practices --directory ~/src/incident-postmortem

# through Amplifier Agent, on another model
smart-tool-creator check-best-practices \
  --directory ~/src/incident-postmortem \
  --agent-provider amplifier-agent \
  --model anthropic/claude-opus-5-5

# only the models and SDKs, one reviewer run
smart-tool-creator check-best-practices \
  --directory ~/src/incident-postmortem \
  --check current-models \
  --check current-sdks
```

```python
import asyncio
from pathlib import Path

from smart_tool_creator.lib import check_best_practices

report = asyncio.run(
    check_best_practices(
        directory=Path("~/src/incident-postmortem").expanduser(),
        checks=["current-models", "current-sdks"],
    )
)
report.counts, report.suggestions, report.findings, report.output_message
```

## Arguments

- `--directory PATH`: the smart tool's distribution root; the current directory when
  omitted. It must hold a `smart-tool.json` at its root, and no parent is searched.
- `--check ID`: repeatable; a check id from the list below. Every check when omitted. An id
  that is not on the list is refused before anything runs, and the message names the ids that
  are.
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
- `--max-parallel-reviews N`: how many reviewer runs go at once, 1 or more; the rest wait
  their turn. Defaults to `{{ default_max_parallel_reviews }}`.
- `intelligence`, library only: the `Intelligence` implementation the reviewers run through,
  which wins over `agent_provider`; `resolve_intelligence(agent_provider)` when omitted. Tests
  inject a fake.

## Result

`BestPracticesReport` carries `root`, the reviewed tool's distribution root; `findings`, one
per check in the checklist's order, each with `id`, `title` (a short plain name for the
check), `status`, `summary` (one plain sentence: what could be better when there is a
suggestion, otherwise what is right or why the practice does not apply or stays unsettled),
`suggestion` (what the author could change, empty when the tool follows the practice),
`practice` (the practice it holds the tool to), `why` (what following it gives the tool's
users or its author), `skip_when` (when the author can reasonably leave it aside), and
`evidence` (a sentence each with its `path:line` reference or URL, dated where it matters);
`counts`, how many findings carry each status; `suggestions`, the ids with a suggestion; and
`output_message`, which is what the CLI prints: the optional suggestions, each with its
problem, suggestion, why, when to skip it, and evidence, then the practices already followed,
then the next step.

A status is `good`, `suggestion`, `not-applicable` (the practice concerns something the tool
does not have), or `unclear` (the evidence does not settle it, for instance a web source the
reviewer could not reach; a reviewer never answers from memory). A check its reviewer
returned no finding for is also `unclear`, with the evidence saying so. The CLI exits 0 on a
completed review, whatever the suggestions.

The checklist ships as Markdown under `capabilities/check_best_practices/checks/`: one file
per check, named by its id, carrying a plain title, the practice, why it helps, when it is
fine to skip, and the guidance that calibrates a reviewer. `lib.best_practice_checks()` returns it as `PracticeCheck` objects, in
order, without running anything. Checks naming the same `reviewer` are answered in one
reviewer run; every other check gets a run of its own.

The checklist, by reviewer run:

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

## Presenting the result

`output_message` opens with a paragraph for the calling agent; follow it. Present the result
in plain words, and lead with the count from its summary line. Nothing it lists is required:
each item is a best practice the author weighs, and the CLI exits 0 whatever it suggests.
Give one short paragraph per item: the problem, the suggestion, why it matters, and when it
is fine to skip. Leave out evidence paths and spec quotes unless the user asks, and offer
them. Do not paste the whole output, and do not state anything it does not say unless your own
investigation supports it.

## Failures

Model-backed: it runs through the agent provider `--agent-provider` names. `copilot` runs
through GitHub Copilot, signed in as the GitHub CLI's user, so `gh` must be installed and
`gh auth login` completed with an account that has a Copilot subscription. `amplifier-agent`
runs through Amplifier Agent and needs the credentials of the model provider `--model` names,
for instance `OPENAI_API_KEY` for `openai/...`; see
https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md. `codex` runs
through OpenAI Codex, with the Codex CLI signed in with ChatGPT or an API key; see
https://developers.openai.com/codex/auth. `claude` runs through the Claude Agent SDK and
needs `ANTHROPIC_API_KEY` or a cloud provider's credentials; see
https://code.claude.com/docs/en/agent-sdk/quickstart. An agent provider
that is not installed fails with the command that installs it. With nothing configured it
fails immediately and names what to set; it never falls back to a deterministic answer.

A failure prints its message to stderr and exits 1: the directory holds no `smart-tool.json`
(scaffold it with `init` first), a `--check` id is not on the checklist, the intelligence
preflight fails, or a reviewer fails. All of these but the last are found before any reviewer
runs. Every reviewer runs to its end before a failed one is reported. A bad invocation exits
2, as does a `--max-parallel-reviews` below 1; the library raises
`max-parallel-reviews-invalid` for it.
