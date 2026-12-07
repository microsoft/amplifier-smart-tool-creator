"""Top level entry point for the Smart Tool Creator library."""

from pathlib import Path

from smart_tool_creator.capabilities.build_smart_tool import activity as build_activity
from smart_tool_creator.capabilities.build_smart_tool import builds
from smart_tool_creator.capabilities.build_smart_tool import capability as build
from smart_tool_creator.capabilities.build_smart_tool.capability import BuildRun, DetachedBuildRun
from smart_tool_creator.capabilities.check_best_practices import capability as best_practices
from smart_tool_creator.capabilities.check_best_practices import checks as best_practices_checks
from smart_tool_creator.capabilities.check_conformance import capability as conformance
from smart_tool_creator.capabilities.check_spec_adherence import capability as adherence
from smart_tool_creator.capabilities.check_spec_adherence import checks as adherence_checks
from smart_tool_creator.capabilities.init import scaffold
from smart_tool_creator.capabilities.intelligence_models import intelligence_models
from smart_tool_creator.capabilities.review_smart_tool import capability as combined
from smart_tool_creator.core import manifest
from smart_tool_creator.core import skill as skill_module
from smart_tool_creator.intelligence.interface import Intelligence
from smart_tool_creator.schemas import (
    DEFAULT_MAX_PARALLEL_REVIEWS,
    DEFAULT_PROBE_TIMEOUT_SECONDS,
    AgentProvider,
    BestPracticesReport,
    BuildActivity,
    BuildDetail,
    BuildList,
    ConformanceReport,
    IntelligenceModels,
    Language,
    Manifest,
    PracticeCheck,
    ReasoningEffort,
    Scaffold,
    SmartToolReview,
    SpecAdherenceReport,
    SpecCheck,
    Tier,
)


def list_intelligence_models() -> IntelligenceModels:
    """The models of the installed agent providers, each with its reasoning efforts, and what runs when given none."""
    return intelligence_models.list_intelligence_models()


def load_manifest() -> Manifest:
    """The tool's manifest as structured data, read from the SMART_TOOL.md shipped inside the package."""
    return manifest.load_manifest()


def skill(capability: str | None = None) -> str:
    """The tool's skill, or the named capability's own skill, wrapped so a reader knows where the tool's files are."""
    return skill_module.skill(capability)


def skill_directory() -> Path:
    """The installed package root, where the files the skill names can be read."""
    return skill_module.skill_directory()


def skill_resources() -> list[str]:
    """The files the skill lists, as paths relative to the skill directory. Every one ships inside the package."""
    return skill_module.skill_resources()


def capability_skill_resources(capability: str) -> list[str]:
    """The files that capability's skill lists, as paths relative to the skill directory."""
    return skill_module.capability_skill_resources(capability)


def version() -> str:
    """The installed package's version, from its metadata."""
    return skill_module.version()


def repository_url() -> str | None:
    """The tool's canonical source, from the package metadata, or None when the package declares none."""
    return skill_module.repository_url()


def init(
    name: str,
    description: str,
    directory: Path | None = None,
    language: Language = "uv-python",
    agent_providers: list[AgentProvider] | None = None,
    skill: bool = False,
    repository: str | None = None,
    mcp_app: bool = False,
) -> Scaffold:
    """Scaffold a new smart tool: a git repository, synced, committed, and conforming to the spec.

    With `repository`, the URL it will be cloned from, the scaffold declares it in `pyproject.toml`, points every
    install instruction at it, and adds it as the `origin` remote; nothing is pushed.
    `agent_providers` are what its model-backed capabilities can run through: every one when None, and none, for a
    tool whose capabilities are all deterministic, when empty.
    With `mcp_app`, it also gets an MCP App's frontend in `app/`, built with pnpm into the package.
    """
    return scaffold.init(
        name,
        description,
        directory=directory,
        language=language,
        agent_providers=agent_providers,
        skill=skill,
        repository=repository,
        mcp_app=mcp_app,
    )


def check_conformance(
    directory: Path | None = None, timeout: float = DEFAULT_PROBE_TIMEOUT_SECONDS
) -> ConformanceReport:
    """Run the spec's conformance kit against a smart tool and return its verdict, rule by rule.

    `timeout` bounds each invocation the kit makes of the tool, in seconds.
    """
    return conformance.check_conformance(directory=directory, timeout=timeout)


async def check_spec_adherence(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
) -> SpecAdherenceReport:
    """Review a smart tool against the parts of the spec the conformance kit cannot decide, and suggest fixes.

    The kit does not run; `check_conformance` runs it.
    `checks` names the ids to review, from the checklist `spec_checks()` returns.
    `agent_provider` is the first installed one when omitted, and `model` that agent provider's default for a review.
    `max_parallel_reviews` is how many reviewer runs go at once; the rest wait their turn.
    `timeout_seconds` is how long each reviewer may take, no limit when omitted.
    """
    return await adherence.check_spec_adherence(
        directory=directory,
        checks=checks,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        max_parallel_reviews=max_parallel_reviews,
        timeout_seconds=timeout_seconds,
        intelligence=intelligence,
    )


def spec_checks() -> list[SpecCheck]:
    """The checklist check_spec_adherence reviews against, in its order, without running anything.

    Each check names its reviewer: checks naming the same one are answered in one reviewer run.
    """
    return list(adherence_checks.spec_checks())


async def check_best_practices(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
) -> BestPracticesReport:
    """Review a smart tool against practices beyond the spec, and suggest what its author may change.

    A suggestion is never a failure. Reviewers read the web for what is current, and cite it with the date read.
    `checks` names the ids to review, from the checklist `best_practice_checks()` returns.
    `agent_provider` is the first installed one when omitted, and `model` that agent provider's default for a review.
    `max_parallel_reviews` is how many reviewer runs go at once; the rest wait their turn.
    `timeout_seconds` is how long each reviewer may take, no limit when omitted.
    """
    return await best_practices.check_best_practices(
        directory=directory,
        checks=checks,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        max_parallel_reviews=max_parallel_reviews,
        timeout_seconds=timeout_seconds,
        intelligence=intelligence,
    )


def best_practice_checks() -> list[PracticeCheck]:
    """The checklist check_best_practices reviews against, in its order, without running anything.

    Each check names its reviewer: checks naming the same one are answered in one reviewer run.
    """
    return list(best_practices_checks.best_practice_checks())


async def review_smart_tool(
    directory: Path | None = None,
    tiers: list[Tier] | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
    previous: SmartToolReview | None = None,
) -> SmartToolReview:
    """Review a smart tool with the conformance kit, the spec adherence review, and the best practices review.

    With nothing selected, the kit runs first as a gate, then every reviewer of both tiers. `tiers` picks tiers, and
    `checks` picks exactly those check ids of either checklist; with `checks`, the kit runs only when `tiers` also
    names "conformance". When the kit fails, no reviewer runs. Both reviewer tiers share one `max_parallel_reviews`.
    `timeout_seconds` is how long each reviewer may take, no limit when omitted.
    When one reviewer tier fails, the other's report is still returned, and `incomplete` names the one that failed.

    `previous`, an earlier review of the same tool, makes this a re-review that confirms the fixes to it: the kit when
    it failed, otherwise the spec adherence checks it found deviating or unclear, and never the best practices. Only a
    problem still there or one the changes since brought in fails it. Every review is saved as JSON under the per-user
    state directory, and `saved_to` names the file.
    """
    return await combined.review_smart_tool(
        directory=directory,
        tiers=tiers,
        checks=checks,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        max_parallel_reviews=max_parallel_reviews,
        timeout_seconds=timeout_seconds,
        intelligence=intelligence,
        previous=previous,
    )


async def build_smart_tool(
    request: str,
    directory: Path | None = None,
    context: list[str] | None = None,
    resume: str | None = None,
    detach: bool = False,
    timeout_seconds: int | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    intelligence: Intelligence | None = None,
) -> BuildRun | DetachedBuildRun:
    """Start one agent that builds a new smart tool in `directory`, or extends the one there, and return its run.

    `directory` is empty or absent for a new tool, or holds a `smart-tool.json` for a tool to extend; the current
    directory when omitted. `context` holds or names what the agent should draw on. `resume`, an earlier build's
    `build_id`, continues that build's session in its directory. `timeout_seconds` is no limit when omitted.
    `agent_provider` is the first installed one when omitted, or the earlier build's with `resume`, and `model` that
    agent provider's default. Follow the build with the run's `events()`, steer it with `steer()`, stop it with
    `cancel()`, and wait for its `BuildResult` with `result()`, in the event loop that started it: the build runs in
    that loop and ends with it.

    With `detach`, the build runs in a process of its own that outlives this one, and this returns a `DetachedBuildRun`
    once its agent runs; its `output_message` says how to follow the build from any process. It takes no
    `intelligence`.
    """
    return await build.build_smart_tool(
        request,
        directory=directory,
        context=context,
        resume=resume,
        detach=detach,
        timeout_seconds=timeout_seconds,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


def steer_build(build_id: str, message: str) -> None:
    """Send a message to a running build's agent, from any process; the build's events show when it lands."""
    build.steer_build(build_id, message)


def cancel_build(build_id: str) -> None:
    """Cancel a running build, from any process; its session can still be continued."""
    build.cancel_build(build_id)


def read_build_activity(
    build_id: str,
    after_event: int | None = None,
    before_event: int | None = None,
    tail_events: int | None = None,
    truncate: bool = True,
) -> BuildActivity:
    """A build as it stands and its events, from any process, each with its id, its line in events.jsonl.

    `after_event` and `before_event` keep only events with a larger or smaller id; past the last event, `after_event`
    raises `event-not-found`. `tail_events` keeps only the last that many of those, 0 for none. With `truncate` False,
    each event is whole, as events.jsonl keeps it.
    """
    return build_activity.read_build_activity(
        build_id, after_event=after_event, before_event=before_event, tail_events=tail_events, truncate=truncate
    )


def list_builds(directory: Path | None = None) -> BuildList:
    """Every build on this machine, newest first, or only those of the tool in `directory`.

    The build folders whose record cannot be read are in `unreadable`, each with why and what to do.
    """
    return builds.list_builds(directory=directory)


def read_build(build_id: str) -> BuildDetail:
    """One build as it stands: its record, its report, how to continue it, and the builds it resumed or that resumed
    it."""
    return builds.read_build(build_id)


def researching_a_domain_skill() -> str:
    """The skill for finding what should shape a smart tool: past sessions, the expertise today, and other tools."""
    return skill_module.skill("researching-a-domain-skill")


def designing_a_smart_tool_skill() -> str:
    """The skill for designing a smart tool from findings and the reference smart tools, with its questions."""
    return skill_module.skill("designing-a-smart-tool-skill")


def building_capabilities_skill() -> str:
    """The skill for building one capability, deterministic or model-backed, in a smart tool."""
    return skill_module.skill("building-capabilities-skill")
