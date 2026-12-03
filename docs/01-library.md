# Library Reference

Every capability lives in `smart_tool_creator.lib`. The CLI and any other surface are thin wrappers over it and add no capability of their own.

- Deterministic capabilities need no model provider. Model-backed capabilities run through `copilot`, `amplifier-agent`, `codex`, or `claude`.
- Model-backed capabilities are `async def`; cancelling one cancels its agents.
- Expected failures raise `SmartToolCreatorError` with a stable `code` to branch on, a `message`, and a `remedy`.
- Exact Pydantic return models, type aliases, and default constants live in [`src/smart_tool_creator/schemas.py`](../src/smart_tool_creator/schemas.py).

## Capabilities

### `init`

**Deterministic.** Scaffolds a new smart tool as a synced, committed git repository that passes the conformance kit before any domain code is written.

```python
def init(
    name: str,
    description: str,
    directory: Path | None = None,
    language: Language = "uv-python",
    agent_providers: list[AgentProvider] | None = None,
    skill: bool = False,
    repository: str | None = None,
    mcp_app: bool = False,
) -> Scaffold: ...
```

- `name`: Tool slug (lowercase alphanumeric and hyphens). Becomes the manifest name, CLI command, and package name.
- `description`: Manifest description explaining what the tool is for and when to reach for it.
- `directory`: Where to create the tool (defaults to `./<name>`). Must not exist, or must be empty.
- `language`: Project stack; can be changed later. Currently supports `uv-python` (a [uv](https://docs.astral.sh/uv/) project on Python 3.13 with `ruff`, `ty`, `pytest`, and `prek`).
- `agent_providers`: Providers to wire into the new tool. Omit (`None`) to ship all four in canonical order, pass an empty list for a deterministic-only tool (no `intelligence/` package, extras, or provider prerequisites), or pass a subset (kept in canonical order; `codex` runs with full access in scaffolded tools).
- `skill`: Also ships an [Agent Skill](https://agentskills.io/specification) at `skills/<name>/SKILL.md` so coding agents know how to drive the tool.
- `repository`: The `https://` clone URL for the tool. Declared in `pyproject.toml`, added as the `origin` remote (nothing is pushed), and used across all install, update, and uninstall commands. When omitted, a `https://github.com/<owner>/<name>` placeholder is used with no remote, and `output_message` warns to replace it before publishing.
- `mcp_app`: Also ships an MCP App, a view of the tool for a person, with its frontend in `app/`. Needs `pnpm` and Node 22 or newer. `smart-tool-creator init --help` says when to add one.

Returns a `Scaffold` with the created root, written file paths, cloned reference repositories, and an `output_message` summarizing what was created and what to do next. Next steps start with `docs/00-vision.md` and `docs/01-library.md` because they frame everything implemented afterward; surfaces wrapping `init` should pass `output_message` on to the caller.

Behavior:

- Leaves a working tool rather than a bare template: syncs the environment (`uv sync --all-extras` when providers are included), makes the first git commit, and verifies `<name> manifest` runs.
- Mirrors this repository's shape: manifest and descriptor, library with a thin CLI, docs, `AGENTS.md`, and an `Intelligence` interface when at least one provider is selected.
- Clones shallow, gitignored reference repositories (the spec and the SDKs the chosen options use) into `reference/` so agents developing the tool read them rather than recall them. `setup-for-dev.py` restores any missing clones.
- Raises `SmartToolCreatorError` on an invalid argument, a non-empty `directory`, a missing prerequisite, a failed clone, or a failed app build.

### `check_conformance`

**Deterministic.** Runs the spec's [conformance kit](https://github.com/microsoft/amplifier-smart-tools/tree/main/conformance) against a smart tool and returns its verdict untouched. The kit is fetched from the spec repository on every run and never vendored, so results always reflect the current spec.

```python
def check_conformance(
    directory: Path | None = None,
    timeout: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
) -> ConformanceReport: ...
```

- `directory`: Tool's distribution root (defaults to the current directory). A directory without `smart-tool.json` fails the `descriptor-present` rule rather than raising, since deciding whether a directory holds a smart tool is the kit's job.
- `timeout`: Seconds the kit allows per invocation of the tool under test (`20.0` by default).

Returns a `ConformanceReport` carrying the kit's rule-by-rule outcomes, counts, overall verdict, and a formatted `output_message`. Any failing rule fails the verdict; skipped rules record why they could not be evaluated and never fail a tool.

Behavior:

- Runs from `directory` with `uv run --no-project` to resolve the kit's inline dependencies. When `pyproject.toml` is present, wraps the call in `uv run --` so the tool's console script is on `PATH`, since the kit never installs the tool under test. That outer `uv run` may create the tool's `.venv` and sync its `uv.lock`; nothing else is written to the tool.
- Raises `SmartToolCreatorError` if `directory` is not a directory, `uv` is not on `PATH`, or the kit produces no valid verdict (network issue, `uv` failure, or contract change). The error includes the command to rerun manually and the kit's stderr.

### `check_spec_adherence`

**Model-backed.** Reviews a smart tool against the parts of the spec the conformance kit cannot check mechanically: the library boundary, self-description, output conventions, state changes, and failure remedies. It does not run the kit; `check_conformance` does, and `review_smart_tool` runs both.

```python
async def check_spec_adherence(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    intelligence: Intelligence | None = None,
) -> SpecAdherenceReport: ...
```

- `directory`: Tool's distribution root (defaults to the current directory). Must contain `smart-tool.json` directly; parent directories are not searched.
- `checks`: Specific check ids from `spec_checks()` to review, or `None` for the full checklist.
- `agent_provider`, `model`, `reasoning_effort`, `intelligence`: Provider and model settings; see [Agent Providers and Defaults](#agent-providers-and-defaults) (uses `DEFAULT_REVIEW_MODELS` and `DEFAULT_REVIEW_REASONING_EFFORT`).
- `max_parallel_reviews`: How many reviewer runs go at once (`4` by default); the rest wait their turn.

Returns a `SpecAdherenceReport` holding one finding per reviewed check in checklist order, status counts, deviating check ids, and a formatted `output_message`. Each finding carries the check's `title` and `why`, its `status` (adheres, deviates, does not apply, or unclear), a one-sentence plain `summary`, a `suggestion` when it deviates, the spec sentences it quotes, and `path:line` or URL evidence. The `output_message` lists the required fixes in plain words for a calling agent to present to a person, and leaves the spec sentences to the findings.

Behavior:

- Each reviewer run is one agent in the tool's root, told to change nothing there. It gets a scratch directory of its own outside the tool for clones and downloads, removed when the run ends, and may read the web.
- Every reviewer runs to its end before a failed one is raised. A check its reviewer did not answer is `unclear`.
- Raises `SmartToolCreatorError` if `smart-tool.json` is missing, a check id is unknown (naming the valid ones), `max_parallel_reviews` is below 1, intelligence preflight fails, or a reviewer fails. All but the last are raised before any reviewer runs.

#### `spec_checks`

**Deterministic.** Returns the checklist in report order without calling a model. Checklist files ship under `capabilities/check_spec_adherence/checks/`, one Markdown file per check named by its id. The frontmatter carries its `order`, a plain `title`, `why` it matters to someone using the tool, an optional `reviewer`, and `spec`, the sentences it quotes verbatim; the body is the reviewer's guidance, ending with where to look. Checks naming the same `reviewer` are answered in one reviewer run.

```python
def spec_checks() -> list[SpecCheck]: ...
```

Check ids, by reviewer run:

```text
library-first                the library holds every capability; the CLI and help only wrap it
is-smart                     at least one capability gets its result from a model
context-as-data              the library takes context as content, a path only at the CLI
stdout-and-stderr            results on stdout, diagnostics on stderr
state-changes-are-clear      every file and other change is named, none in the install tree
actions-and-next-steps       results say what was done and what next; partial results and failures are plain
minor
  capability-help            every capability's --help has its arguments, an invocation, and the result
  smart-capabilities-clear   a caller can tell which capabilities use AI
  unconfigured-smarts-fail   a smart path with nothing configured fails and names what to configure
  says-what-it-is-for        the manifest, the tool's --help, and any Agent Skill say what the tool is for
```

### `check_best_practices`

**Model-backed.** Reviews a smart tool against practices beyond the spec that make it easier to adopt and keep current. Its findings are suggestions for the author, never failures.

```python
async def check_best_practices(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    intelligence: Intelligence | None = None,
) -> BestPracticesReport: ...
```

Arguments are those of `check_spec_adherence`, with `checks` taken from `best_practice_checks()`.

Returns a `BestPracticesReport` holding one finding per reviewed check in checklist order (`good`, `suggestion`, `not-applicable`, or `unclear`, with the check's `title`, `practice`, `why`, and `skip_when`, a one-sentence plain `summary`, evidence, and a suggestion), status counts, the ids with a suggestion, and a formatted `output_message`.

Behavior:

- Reviewers run as in `check_spec_adherence`. Checks about what is current read the vendor's model list, the package registry, or an SDK's releases on the web, and cite the URL and the date read; a source they cannot reach makes the finding `unclear`.
- Raises `SmartToolCreatorError` for the same reasons as `check_spec_adherence`, never for a suggestion.

#### `best_practice_checks`

**Deterministic.** Returns the best practices checklist in report order, from `capabilities/check_best_practices/checks/`. Each check's frontmatter carries `order`, a plain `title`, an optional `reviewer`, `practice`, `why`, and `skip_when`, when an author can reasonably leave the suggestion aside.

```python
def best_practice_checks() -> list[PracticeCheck]: ...
```

```text
models-and-sdks
  current-models             default models are the current generation of their family
  current-sdks               AI and agent SDKs are recent, with a routine that keeps them so
cross-platform               installs and runs on Windows, macOS, and Linux
low-minimums                 version floors no newer than needed, caps at the next major
accessible-requirements      a new user can meet the requirements, or has a second route
user-facing-area             the README gets a person from what it is to a first result in minutes
scales-with-models           no structure that a better model would need rewritten
```

### `review_smart_tool`

**Model-backed** when a reviewer tier is selected. The default way to check a smart tool: the conformance kit, then the spec adherence and best practices reviews.

```python
async def review_smart_tool(
    directory: Path | None = None,
    tiers: list[Tier] | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    intelligence: Intelligence | None = None,
    previous: SmartToolReview | None = None,
) -> SmartToolReview: ...
```

- `tiers`: Any of `"conformance"`, `"spec-adherence"`, `"best-practices"`, or `None` for all three.
- `checks`: Check ids from either checklist; exactly those run. The kit then runs only when `tiers` also names `"conformance"`. A check whose tier `tiers` leaves out is refused.
- `max_parallel_reviews`: One limit across the reviewer runs of both tiers.
- `previous`: An earlier review of the same tool, which makes this a re-review that confirms the fixes to it. It decides what runs, so it takes no `tiers` or `checks`.
- Other arguments are those of `check_spec_adherence`.

Returns a `SmartToolReview` holding the report of each tier that ran (`conformance`, `spec_adherence`, `best_practices`), `incomplete` (each reviewer tier that failed, with its error's `code`, `message`, and `remedy`), `failed` (the kit failed, a spec check deviates, or a tier did not finish; suggestions never set it), `commit` (the tool's git `HEAD` when the review started, `None` outside a git repository), `saved_to` (the JSON file the review was saved to, `None` when it could not be), `creator_version` (the smart-tool-creator version that made it, which a re-review compares with its own and names when they differ), and an `output_message` that leads with a summary line, then lists the required fixes (failing kit rules and spec deviations) apart from the optional suggestions, then what is already fine, tiers that did not finish, where the review was saved, and the next step, in plain words for a calling agent to present to a person. With deviations, the next step is the re-review that confirms their fixes.

Behavior:

- Preflight for every selected tier, including the kit's need for `uv`, runs before the kit or any reviewer.
- The kit is a gate: when it fails, no reviewer runs.
- When one reviewer tier fails, the other's report is still returned and `incomplete` names the failed one. When nothing finished, the first failure is raised.
- Every returned review is saved as JSON to `<per-user state directory>/smart-tool-creator/reviews/<tool folder name>-<hash of its path>/<UTC time>.json`, outside the tool. A review that cannot be saved is still returned, and its message says why.
- A re-review runs the kit when `previous` failed it, otherwise the spec adherence checks it found deviating or unclear, and never the best practices. Each reviewer is given the earlier review and its `commit` to see the changes since, committed or in the working tree. Only a problem still there, or a new one those changes brought in, deviates. A problem already there that the earlier review did not report goes in the finding's `also_seen`, which never fails the review; each finding also carries its `earlier_status`. The message lists what is fixed and keeps "Also seen" apart. When only the kit ran and passes now, the next step is a full review.
- Raises `SmartToolCreatorError` before anything runs when `previous` is of another tool, comes with `tiers` or `checks`, or leaves nothing to re-review.

### `add_smart_capability`

**Model-backed.** Runs an agent inside an existing smart tool repository to add one model-backed capability (library code, CLI wrapper, tests, and docs), then validates the result against the tool's own checks.

```python
async def add_smart_capability(
    request: str,
    directory: Path | None = None,
    context: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    intelligence: Intelligence | None = None,
) -> AddedCapability: ...
```

- `request`: Brief describing one capability: what it does, who calls it, and what it takes in and returns.
- `directory`: Target smart tool root (defaults to the current directory). Must contain `smart-tool.json` directly; parent directories are never searched so a workspace with several tools cannot be extended by accident.
- `context`: Repeatable free-text hints, usually paths to notes, transcripts, or exemplars. Name paths rather than pasting contents so the agent can read them directly.
- `agent_provider`, `model`, `reasoning_effort`, `intelligence`: Provider and model settings; see [Agent Providers and Defaults](#agent-providers-and-defaults) (uses `DEFAULT_INTELLIGENCE_MODELS` and `DEFAULT_INTELLIGENCE_REASONING_EFFORT`).

Returns an `AddedCapability` containing the tool root, the agent's final summary (capability name, touched files, how to try it, and caveats), the verification check outcomes, the number of fix rounds run, and a formatted `output_message`.

Behavior:

- After the agent finishes, runs `uv run pytest`, `prek run --all-files` (skipped if there is no `.pre-commit-config.yaml` or `prek` is not on `PATH`), and `check_conformance` (skipped if the kit cannot run).
- While any check fails, runs up to `MAX_FIX_ROUNDS` (2) fix attempts, resuming the implementation session so the agent keeps what it just learned about the repository.
- Returns checks that still fail after the fix rounds rather than raising, so the caller can decide what the partial work is worth. Leaves git untouched: nothing is committed and a clean working tree is not required.
- Raises `SmartToolCreatorError` if `smart-tool.json` or `src/<package>/intelligence/interface.py` is missing, `request` is empty, `uv` is not on `PATH`, preflight fails, or the agent itself fails (which may leave partial edits in the working tree).

### `list_intelligence_models`

**Deterministic.** Lists the models the model-backed capabilities can run on for the installed agent providers, with their reasoning efforts, and the default. Needs no sign-in.

```python
def list_intelligence_models() -> IntelligenceModels: ...
```

The list is `INTELLIGENCE_MODELS` in `schemas.py`.

## Manifest, Skills, and Metadata

All functions in this section are deterministic.

```python
def load_manifest() -> Manifest: ...
def skill(capability: str | None = None) -> str: ...
def skill_directory() -> Path: ...
def skill_resources() -> list[str]: ...
def capability_skill_resources(capability: str) -> list[str]: ...
def version() -> str: ...
def repository_url() -> str | None: ...
```

- `load_manifest()`: Parses the packaged `SMART_TOOL.md` into structured data (YAML frontmatter as fields and the Markdown below it as the body).
- `skill(capability=None)`: Returns the tool skill (`None`) or one capability's skill, wrapped with the package directory, repository URL, version, and resource list. The CLI prints this output verbatim for `--help`. Raises `SmartToolCreatorError` for unknown capability names.
- `skill_directory()`: Installed package root resolved at runtime, where files referenced by skills can be read.
- `skill_resources()` / `capability_skill_resources(capability)`: Package-relative paths listed under `<skill_resources>` (every listed file ships inside the package so paths resolve after installation). Raises `SmartToolCreatorError` on an unknown capability.
- `version()`: Installed package version from distribution metadata.
- `repository_url()`: Canonical source URL from `[project.urls]` `Repository`, or `None` if undeclared. Included in skills so callers that can run the tool without filesystem access can still reach the docs.
- A single `CAPABILITIES` registry in `core/skill.py` drives both `skill()` and the CLI so they cannot drift apart. Each capability's Markdown skill file omits frontmatter, title, and deterministic/model-backed line because the renderer supplies them.

## Agent Providers and Defaults

Model-backed capabilities support four shipped providers, each installed through an optional extra of the same name (`amplifier-smart-tool-creator[<provider>]` or `[all]`):

- `copilot` (`CopilotIntelligence`): Built on the [GitHub Copilot SDK](https://github.com/github/copilot-sdk) and authenticated through the GitHub CLI (`gh`).
- `amplifier-agent` (`AmplifierAgentIntelligence`): Built on [Amplifier Agent](https://github.com/microsoft/amplifier-agent). Expects `<provider>/<model>` names.
- `codex` (`CodexIntelligence`): Built on the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python), using the user's Codex sign-in and `~/.codex/config.toml`.
- `claude` (`ClaudeIntelligence`): Built on the [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python), using Claude Code settings and credentials (see [docs](https://code.claude.com/docs/en/agent-sdk/quickstart)).

Selection and defaults:

- When `agent_provider` is omitted, the library picks the first installed provider in order: `copilot`, `amplifier-agent`, `codex`, `claude`. If the requested provider (or every provider) is missing, it raises `SmartToolCreatorError` with the install command.
- Passing an `intelligence` object directly overrides `agent_provider`, which is how tests inject fakes.
- Reasoning effort accepts `low`, `medium`, `high`, `xhigh`, or `max` and when omitted defaults to `high`, or none for a model that takes none (`reasoning_effort_for`).
- Default models (used by both `DEFAULT_INTELLIGENCE_MODELS` and `DEFAULT_REVIEW_MODELS`): `gpt-6.2-sol` on `copilot` and `codex`, `openai/gpt-6.2-sol` on `amplifier-agent`, and `claude-opus-5-5` on `claude`.

## Intelligence Protocol

Model-backed capabilities depend only on the `Intelligence` protocol in `smart_tool_creator.intelligence.interface`, never on an SDK directly, so swapping or adding a provider is a new module rather than a rewrite:

```python
class Intelligence(Protocol):
    implementation: str
    steering: Steering

    def preflight(self) -> None: ...
    async def start(self, request: AgentRequest) -> AgentRun: ...


class AgentRun(Protocol):
    @property
    def session_id(self) -> str | None: ...
    def events(self) -> AsyncIterator[AgentEvent]: ...
    async def steer(self, message: str) -> None: ...
    async def cancel(self) -> None: ...
    async def result(self) -> AgentResult: ...


def resolve_intelligence(
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
) -> Intelligence: ...
```

- `preflight()` checks credentials and environment setup before any work starts, raising `SmartToolCreatorError` naming what to configure if the provider cannot run.
- `start(request)` starts one agent and returns an `AgentRun` to stream its events, steer it, cancel it (its session stays resumable), or await its result.
- Request, event, and result models live in [`src/smart_tool_creator/intelligence/schemas.py`](../src/smart_tool_creator/intelligence/schemas.py). Every agent runs with full access; without a workspace it runs in a new temporary folder that is removed when the run ends. A failed run returns an error string rather than raising.
- To ship a new built-in provider, implement `Intelligence` in a new module and add a branch in `resolve_intelligence()`.
