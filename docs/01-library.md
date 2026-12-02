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

- Runs from `directory` with `uv run --no-project` to resolve the kit's inline dependencies. When `pyproject.toml` is present, wraps the call in `uv run --` so the tool's console script is on `PATH`, since the kit never installs the tool under test.
- Raises `SmartToolCreatorError` if `directory` is not a directory, `uv` is not on `PATH`, or the kit produces no valid verdict (network issue, `uv` failure, or contract change). The error includes the command to rerun manually and the kit's stderr.

### `check_spec_adherence`

**Model-backed.** Reviews a smart tool against the parts of the spec the conformance kit cannot check mechanically: library boundaries, skill completeness, output conventions, and error remedies.

```python
async def check_spec_adherence(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    intelligence: Intelligence | None = None,
) -> SpecAdherenceReport: ...
```

- `directory`: Tool's distribution root (defaults to the current directory). Must contain `smart-tool.json` directly; parent directories are not searched.
- `checks`: Specific check ids from `spec_checks()` to review, or `None` for the full checklist.
- `agent_provider`, `model`, `reasoning_effort`, `intelligence`: Provider and model settings; see [Agent Providers and Defaults](#agent-providers-and-defaults) (uses `DEFAULT_REVIEW_MODELS` and `DEFAULT_REVIEW_REASONING_EFFORT`).

Returns a `SpecAdherenceReport` holding the preliminary conformance report, one finding per reviewed check in checklist order, status counts, deviating check ids, and a formatted `output_message`. Each finding states whether the tool adheres, deviates, does not apply, or is unclear, along with file-and-line evidence and a suggested fix when it deviates.

Behavior:

- Runs `check_conformance()` first. If conformance fails, no reviewers run and the report tells the caller to fix the mechanical rules first, so model judgment is not spent on problems the kit already named.
- Raises `SmartToolCreatorError` if `smart-tool.json` is missing, a check id is unknown (naming the valid ones), `uv` is not on `PATH`, intelligence preflight fails, the kit produces no verdict, or a reviewer fails.

#### `spec_checks`

**Deterministic.** Returns the fixed review checklist grouped in review order without calling a model. Checklist files ship under `capabilities/check_spec_adherence/checks/`: each group has a `GROUP.md` with shared context and starting paths for a scaffolded layout, plus one Markdown file per check carrying the quoted spec sentence and reviewer guidance.

```python
def spec_checks() -> list[ReviewGroup]: ...
```

Groups and check ids:

```text
boundary                               lib.py, cli.py, every other surface
  library-holds-every-capability       nothing a wrapper does is missing from the library
  cli-is-thin                          commands parse arguments and do I/O, then call the library
  help-comes-from-library              what --help prints is produced by the library, the CLI adds nothing

smart-paths                            model-backed capabilities, help text, provider setup
  genuinely-model-backed               at least one capability does work a model does, not a template wrapper
  ai-capabilities-identifiable         caller can tell which capabilities consult a model
  no-provider-failure-names-remedy     missing provider says what to configure and never returns a lesser answer

self-description                       SMART_TOOL.md, capability skills, skills/<name>/SKILL.md, --help
  tool-skill-content                   when to use/not use, install, worked invocations, sharp edges, links; under 500 lines
  capability-skills-complete           every capability skill has arguments, worked invocation, and result
  agent-skill-is-thin                  shipped Agent Skill does not duplicate --help; frontmatter and triggers expected
  manifest-describes-the-tool          description and use_cases match actual capabilities

results                                capability inputs, outputs, and file locations
  context-accepted-as-data             context accepted as content at library level (paths fine for files/CLI/agent reads)
  stdout-results-stderr-diagnostics    results on stdout, progress and warnings on stderr
  artifact-location-named              a capability that writes a file says where
  files-outside-install-tree           state, caches, logs, temp files live outside the source tree

failures                               error types, preflight, exit codes, manifest requires
  failure-names-remedy                 every failure names what went wrong and how to fix it
  partial-results-are-failures         never silently returns the part that worked
  prerequisite-failures-match-manifest missing prerequisite errors agree with manifest requires
```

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
