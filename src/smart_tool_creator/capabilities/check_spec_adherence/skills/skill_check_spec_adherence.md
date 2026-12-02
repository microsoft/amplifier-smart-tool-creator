`check-spec-adherence` reviews a smart tool against the parts of the
[spec](https://github.com/microsoft/amplifier-smart-tools) the conformance kit cannot
decide: whether the library really holds every capability, whether results say what was done
and what comes next, whether the tool says what it is for. It does not run the kit;
`check-conformance` does, and `review-smart-tool` runs both with the kit as a gate. Up to `--max-parallel-reviews` reviewer runs go at once, each in
the tool's root, and each answers its checks with one finding per check. Reviewers change
nothing in the tool. Each gets a scratch directory of its own outside the tool for clones and
downloads, removed when it ends, and may read the web.

```bash
smart-tool-creator check-spec-adherence --directory ~/src/incident-postmortem

# through Amplifier Agent, on another model
smart-tool-creator check-spec-adherence \
  --directory ~/src/incident-postmortem \
  --agent-provider amplifier-agent \
  --model anthropic/claude-opus-5-5

# one part of the checklist, two reviewer runs at a time
smart-tool-creator check-spec-adherence \
  --directory ~/src/incident-postmortem \
  --check actions-and-next-steps \
  --check says-what-it-is-for \
  --max-parallel-reviews 2
```

```python
import asyncio
from pathlib import Path

from smart_tool_creator.lib import check_spec_adherence

report = asyncio.run(
    check_spec_adherence(
        directory=Path("~/src/incident-postmortem").expanduser(),
        checks=["actions-and-next-steps", "says-what-it-is-for"],
    )
)
report.counts, report.deviating, report.findings, report.output_message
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

`SpecAdherenceReport` carries `root`, the reviewed tool's distribution root; `findings`, one
per check in the checklist's order, each with `id`, `title` (a short plain name for the
check), `status`, `summary` (one plain sentence: the main problem when the tool deviates,
otherwise what is right or why the check does not apply or stays unsettled), `suggestion`
(what to change, empty when the tool adheres), `why` (why the check matters to someone using
the tool), `spec` (the spec sentences it operationalizes, each with its `file` and
`sentence`), and `evidence` (a sentence each with its `path:line` reference or URL);
`counts`, how many findings carry each status; `deviating`, the ids the tool deviates from;
and `output_message`, which is what the CLI prints: the required fixes, each with its problem,
fix, why it matters, and evidence, then the checks already met, then the next step. Spec
sentences stay in `findings`, not in the message.

A status is `adheres`, `deviates`, `not-applicable` (the check concerns something the tool
does not have), or `unclear` (the evidence does not settle it; a reviewer never guesses). A
check its reviewer returned no finding for is also `unclear`, with the evidence saying so, so
the report always carries every requested check. The CLI exits 1 when anything deviates.

The checklist ships as Markdown under `capabilities/check_spec_adherence/checks/`: one file
per check, named by its id, carrying a plain title, why it matters, its spec sentences
verbatim, and the guidance that calibrates a reviewer. `lib.spec_checks()` returns it as `SpecCheck` objects, in order,
without running anything. Checks naming the same `reviewer` are answered in one reviewer
run; every other check gets a run of its own.

The checklist, by reviewer run:

```
library-first             the library holds every capability; the CLI and help only wrap it
is-smart                  at least one capability gets its result from a model
context-as-data           the library takes context as content, a path only at the CLI
stdout-and-stderr         results on stdout, diagnostics on stderr
state-changes-are-clear   every file and other change is named, none in the install tree
actions-and-next-steps    results say what was done and what next; partial results and failures are plain
minor
  capability-help           every capability's --help has its arguments, an invocation, and the result
  smart-capabilities-clear  a caller can tell which capabilities use AI
  unconfigured-smarts-fail  a smart path with nothing configured fails and names what to configure
  says-what-it-is-for       the manifest, the tool's --help, and any Agent Skill say what the tool is for
```

## Presenting the result

`output_message` opens with a paragraph for the calling agent; follow it. Present the result
in plain words, and lead with the count from its summary line. Everything it lists is
required: a rule of the spec the tool does not meet yet, and the CLI exits 1. Give one short
paragraph per item: the problem, the fix, and why it matters. Leave out evidence paths and
spec quotes unless the user asks, and offer them. Do not paste the whole output, and do not
state anything it does not say unless your own investigation supports it.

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
