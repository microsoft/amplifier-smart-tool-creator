from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, NamedTuple, get_args

from pydantic import BaseModel, ConfigDict, Field

ReasoningEffort = Literal["low", "medium", "high", "xhigh", "max"]
AgentProvider = Literal["copilot", "amplifier-agent", "codex", "claude"]
# Also the order an agent provider is picked in when none is named.
AGENT_PROVIDERS: tuple[AgentProvider, ...] = ("copilot", "amplifier-agent", "codex", "claude")

DEFAULT_INTELLIGENCE_MODEL = "gpt-6.2-sol"
DEFAULT_INTELLIGENCE_MODELS: dict[AgentProvider, str] = {
    "copilot": DEFAULT_INTELLIGENCE_MODEL,
    "amplifier-agent": "openai/gpt-6.2-sol",
    "codex": "gpt-6.2-sol",
    "claude": "claude-opus-5-5",
}
DEFAULT_INTELLIGENCE_REASONING_EFFORT: ReasoningEffort = "high"
DEFAULT_REVIEW_MODELS: dict[AgentProvider, str] = {
    "copilot": "gpt-6.2-sol",
    "amplifier-agent": "openai/gpt-6.2-sol",
    "codex": "gpt-6.2-sol",
    "claude": "claude-opus-5-5",
}
DEFAULT_REVIEW_REASONING_EFFORT: ReasoningEffort = "high"
DEFAULT_PROBE_TIMEOUT_SECONDS = 20.0


class IntelligenceModel(BaseModel):
    """One model the model-backed capabilities run on, and the reasoning efforts it takes."""

    agent_provider: AgentProvider
    id: str = Field(description="The agent provider's own model ID")
    label: str
    reasoning_efforts: list[ReasoningEffort]
    vision: bool = Field(description="Whether the model can be shown images")


REASONING_EFFORTS: list[ReasoningEffort] = list(get_args(ReasoningEffort))
# The models the model-backed capabilities support and recommend, not a mirror of what an agent provider offers.
# `init` lists the same ones in every tool it scaffolds. Each agent provider's default models are among its own here.
INTELLIGENCE_MODELS: tuple[IntelligenceModel, ...] = tuple(
    IntelligenceModel(
        agent_provider=agent_provider, id=model_id, label=label, reasoning_efforts=reasoning_efforts, vision=True
    )
    for agent_provider, model_id, label, reasoning_efforts in (
        ("copilot", "gpt-6.3-astra", "GPT-6.3 Astra", REASONING_EFFORTS),
        ("copilot", "gpt-6.2-sol", "GPT-6.2 Sol", REASONING_EFFORTS),
        ("copilot", "gpt-6.2-astra", "GPT-6.2 Astra", REASONING_EFFORTS),
        ("copilot", "gpt-6.1-sol", "GPT-6.1 Sol", REASONING_EFFORTS),
        ("copilot", "gpt-6.1-terra", "GPT-6.1 Terra", REASONING_EFFORTS),
        ("copilot", "gpt-6-astra", "GPT-6 Astra", REASONING_EFFORTS),
        ("copilot", "gpt-6-luna", "GPT-6 Luna", REASONING_EFFORTS),
        ("copilot", "claude-sonnet-5.5", "Claude Sonnet 5.5", REASONING_EFFORTS),
        ("copilot", "claude-opus-5.5", "Claude Opus 5.5", REASONING_EFFORTS),
        # Copilot Fusion runs on Copilot's `auto` model and sets its own reasoning, so it takes no reasoning effort.
        ("copilot", "balance", "Copilot Fusion Standard", []),
        ("copilot", "hydrafusion", "Copilot Fusion High", []),
        ("copilot", "hydrafusion-max", "Copilot Fusion Max", []),
        ("amplifier-agent", "openai/gpt-6.3-astra", "GPT-6.3 Astra", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6.2-sol", "GPT-6.2 Sol", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6.2-astra", "GPT-6.2 Astra", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6.1-sol", "GPT-6.1 Sol", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6-astra", "GPT-6 Astra", REASONING_EFFORTS),
        ("amplifier-agent", "anthropic/claude-sonnet-5-5", "Claude Sonnet 5.5", REASONING_EFFORTS),
        ("amplifier-agent", "anthropic/claude-opus-5-5", "Claude Opus 5.5", REASONING_EFFORTS),
        ("codex", "gpt-6.3-astra", "GPT-6.3 Astra", REASONING_EFFORTS),
        ("codex", "gpt-6.2-sol", "GPT-6.2 Sol", REASONING_EFFORTS),
        ("codex", "gpt-6.2-astra", "GPT-6.2 Astra", REASONING_EFFORTS),
        ("codex", "gpt-6.1-sol", "GPT-6.1 Sol", REASONING_EFFORTS),
        ("codex", "gpt-6.1-terra", "GPT-6.1 Terra", REASONING_EFFORTS),
        ("codex", "gpt-6-astra", "GPT-6 Astra", REASONING_EFFORTS),
        ("codex", "gpt-6-luna", "GPT-6 Luna", REASONING_EFFORTS),
        ("claude", "claude-sonnet-5-5", "Claude Sonnet 5.5", REASONING_EFFORTS),
        ("claude", "claude-opus-5-5", "Claude Opus 5.5", REASONING_EFFORTS),
        ("claude", "claude-fable-5-2", "Claude Fable 5.2", REASONING_EFFORTS),
    )
)


class IntelligenceChoice(BaseModel):
    """What runs a model-backed capability: the agent provider, the model, and the reasoning effort."""

    agent_provider: AgentProvider
    model: str
    reasoning_effort: ReasoningEffort


class IntelligenceModels(BaseModel):
    """The models to pick from for the model-backed capabilities."""

    models: list[IntelligenceModel] = Field(description="Those of the agent providers that are installed")
    default: IntelligenceChoice = Field(
        description="What a model-backed capability runs with when given no agent provider, model, or reasoning effort"
    )


SEMVER_PATTERN = r"^\d+\.\d+\.\d+$"
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class SmartToolCreatorError(Exception):
    """Raised for any failure the library can name and explain how to fix.

    `code` is stable and kebab-case, for a caller to branch on; `message` says what went wrong and `remedy` how to
    fix it.
    """

    def __init__(self, code: str, message: str, remedy: str) -> None:
        super().__init__(code, message, remedy)
        self.code = code
        self.message = message
        self.remedy = remedy

    def __str__(self) -> str:
        return f"{self.message} {self.remedy}"


# region: Manifest


class ManifestRequirement(BaseModel):
    """One environment prerequisite; `install` references documentation, never a command."""

    name: str
    purpose: str
    install: str
    optional: bool = False


class Manifest(BaseModel):
    """The structured form of SMART_TOOL.md: the frontmatter as fields, the Markdown below it as text."""

    smart_tool_format: int
    name: str = Field(pattern=SLUG_PATTERN)
    version: str = Field(pattern=SEMVER_PATTERN)
    description: str
    use_cases: list[str]
    platforms: list[str]
    requires: list[ManifestRequirement] = Field(default_factory=list)
    body: str = Field(description="The Markdown below the frontmatter: the skill `--help` renders")


# endregion

# region: Skill


class Capability(NamedTuple):
    """One capability of the tool: its line in the skill's capability list and its own skill."""

    name: str
    summary: str
    model_backed: bool
    skill: str  # its skill body relative to the skill directory: Markdown, or an Agent Skill at skills/<name>/SKILL.md
    resources: tuple[str, ...] = ()  # the files and folders that skill refers to, relative to the skill directory


# endregion

# region: Init

Language = Literal["uv-python"]


class AgentProviderSdk(NamedTuple):
    """What a scaffolded tool needs to ship one agent provider."""

    title: str  # how prose names it, as in "runs through GitHub Copilot"
    link: str  # how the README names its SDK, as a Markdown link
    module: str  # the import the SDK answers to
    requirement: str  # the dependency its extra installs
    repository: str  # cloned into reference/ for the agent developing the tool


class Scaffold(BaseModel):
    """What init produced."""

    root: Path = Field(description="The new tool's distribution root")
    files: list[Path] = Field(description="Every file written, relative to the root")
    not_written: list[Path] = Field(
        description="Every file the scaffold has that was already there and left as it was, relative to the root"
    )
    references: list[str] = Field(description="The repositories cloned into reference/")
    output_message: str = Field(
        description="What was created and what to do next in the new tool, for the calling agent"
    )


# endregion

# region: Check conformance

ConformanceStatus = Literal["PASS", "FAIL", "SKIP"]
ConformanceVerdict = Literal["PASS", "FAIL"]


class ConformanceRule(BaseModel):
    """One rule of the conformance kit, as the kit reported it."""

    id: str
    status: ConformanceStatus
    spec: str = Field(description="The spec sentence the rule operationalizes")
    detail: str = Field(description="What the kit saw: the reason it passed, failed, or could not be evaluated")


class ConformanceReport(BaseModel):
    """What check_conformance produced: the kit's verdict, rule by rule, untouched."""

    root: Path = Field(description="The distribution root the kit inspected")
    verdict: ConformanceVerdict = Field(description="FAIL when any rule failed; a skipped rule never fails a tool")
    counts: dict[str, int] = Field(description="How many rules passed, failed, and were skipped")
    failed_rules: list[str] = Field(description="The ids of the rules that failed")
    rules: list[ConformanceRule]
    output_message: str = Field(
        description="Every rule with its status and detail, then the verdict, for the calling agent"
    )


# endregion

# region: Review

DEFAULT_MAX_PARALLEL_REVIEWS = 4


class ReviewCheck(BaseModel):
    """One check of a review checklist: where it falls in the report, who answers it, and how to judge it.

    A tier's own checks extend it with the fields their frontmatter adds.
    """

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="The check file's stem")
    title: str = Field(min_length=1, description="A short name for the check that a person new to the spec understands")
    why: str = Field(min_length=1, description="Why the check matters to someone using the tool, in plain words")
    order: int = Field(description="Where the check's finding falls in the report, unique within the checklist")
    reviewer: str = Field(
        description="The reviewer run that answers it: shared by the checks naming the same reviewer, the check's own id "
        "when it names none"
    )
    guidance: str = Field(description="The Markdown the reviewer reads for this check, ending with where to look")


# endregion

# region: Check spec adherence

FindingStatus = Literal["adheres", "deviates", "not-applicable", "unclear"]
# What a re-review confirms: a check found to deviate, or one its reviewer could not settle.
OPEN_STATUSES: tuple[FindingStatus, ...] = ("deviates", "unclear")


class SpecSentence(BaseModel):
    """One sentence of the spec, quoted verbatim, and the chapter it comes from."""

    model_config = ConfigDict(extra="forbid")

    file: str = Field(description="The spec chapter the sentence comes from, such as invocation.md")
    sentence: str = Field(description="The spec sentence, quoted verbatim")


class SpecCheck(ReviewCheck):
    """One check of the spec adherence checklist: the spec sentences it holds a tool to."""

    spec: list[SpecSentence] = Field(min_length=1, description="The spec sentences the check operationalizes")


class Finding(BaseModel):
    """One reviewer's answer to one check."""

    id: str
    title: str = Field(description="The check's short name, taken from the checklist")
    status: FindingStatus = Field(
        description="Whether the tool adheres, deviates, the check does not apply, or the evidence does not settle it"
    )
    summary: str = Field(
        description="One plain sentence: the main problem when the tool deviates, otherwise what is right or why the "
        "check does not apply or stays unsettled"
    )
    suggestion: str = Field(description="What to change, empty when the tool adheres")
    why: str = Field(description="Why the check matters to someone using the tool, taken from the checklist")
    spec: list[SpecSentence] = Field(
        description="The spec sentences the check operationalizes, taken from the checklist"
    )
    evidence: list[str] = Field(description="A sentence each with its path:line reference or URL")
    earlier_status: FindingStatus | None = Field(
        default=None, description="The check's status in the earlier review a re-review confirms, None outside one"
    )
    also_seen: list[str] = Field(
        default_factory=list,
        description="In a re-review, problems already there at the earlier review that it did not report, a sentence "
        "each with its path:line reference; they never fail the review",
    )


class SpecAdherenceReport(BaseModel):
    """What check_spec_adherence produced: a finding per check."""

    root: Path = Field(description="The reviewed tool's distribution root")
    findings: list[Finding] = Field(description="One per check, in the checklist's order")
    counts: dict[str, int] = Field(description="How many findings carry each status")
    deviating: list[str] = Field(description="The ids of the checks the tool deviates from")
    output_message: str = Field(
        description="The required fixes, then the checks already met, for the calling agent to present in plain words"
    )


# endregion

# region: Check best practices

PracticeStatus = Literal["good", "suggestion", "not-applicable", "unclear"]


class PracticeCheck(ReviewCheck):
    """One check of the best practices checklist: a practice a tool's author may weigh, and why it helps."""

    practice: str = Field(min_length=1, description="The practice, in one sentence")
    skip_when: str = Field(min_length=1, description="When an author can reasonably leave the suggestion aside")


class PracticeFinding(BaseModel):
    """One reviewer's answer to one best practice."""

    id: str
    title: str = Field(description="The check's short name, taken from the checklist")
    status: PracticeStatus = Field(
        description="Whether the tool follows the practice, could do better, the practice does not apply, or the "
        "evidence does not settle it"
    )
    summary: str = Field(
        description="One plain sentence: what could be better when there is a suggestion, otherwise what is right or "
        "why the practice does not apply or stays unsettled"
    )
    suggestion: str = Field(description="What the author could change, empty when the tool follows the practice")
    practice: str = Field(description="The practice the check holds the tool to, taken from the checklist")
    why: str = Field(description="What following the practice gives the tool's users or its author, from the checklist")
    skip_when: str = Field(description="When the author can reasonably leave the suggestion aside, from the checklist")
    evidence: list[str] = Field(
        description="A sentence each with its path:line reference or URL, dated where it matters"
    )


class BestPracticesReport(BaseModel):
    """What check_best_practices produced: a finding per practice, each a suggestion at most and never a failure."""

    root: Path = Field(description="The reviewed tool's distribution root")
    findings: list[PracticeFinding] = Field(description="One per check, in the checklist's order")
    counts: dict[str, int] = Field(description="How many findings carry each status")
    suggestions: list[str] = Field(description="The ids of the checks with a suggestion")
    output_message: str = Field(
        description="The optional suggestions, then the practices already followed, for the calling agent to present "
        "in plain words"
    )


# endregion

# region: Review smart tool

Tier = Literal["conformance", "spec-adherence", "best-practices"]
TIERS: tuple[Tier, ...] = ("conformance", "spec-adherence", "best-practices")


class IncompleteTier(BaseModel):
    """A tier of the review that did not run to its end, and the failure that stopped it."""

    tier: Tier
    code: str = Field(description="The failure's stable code")
    message: str = Field(description="What went wrong")
    remedy: str = Field(description="How to fix it")


class SmartToolReview(BaseModel):
    """What review_smart_tool produced: the report of each tier that ran, and each that did not finish."""

    root: Path = Field(description="The reviewed tool's distribution root")
    conformance: ConformanceReport | None = Field(description="The kit's verdict, None when the kit was not selected")
    spec_adherence: SpecAdherenceReport | None = Field(
        description="None when no spec adherence check was selected, the kit failed first, or the tier did not finish"
    )
    best_practices: BestPracticesReport | None = Field(
        description="None when no best practice was selected, the kit failed first, or the tier did not finish"
    )
    incomplete: list[IncompleteTier] = Field(description="The tiers that failed to run to their end, and why")
    failed: bool = Field(
        description="Whether the kit failed, a spec check deviates, or a tier did not finish; suggestions never set it"
    )
    output_message: str = Field(
        description="The required fixes, then the optional suggestions, then tiers that did not finish and the next "
        "step, for the calling agent to present in plain words"
    )
    commit: str | None = Field(
        default=None, description="The tool's git HEAD when the review started, None when it is not in a git repository"
    )
    saved_to: Path | None = Field(
        default=None,
        description="The JSON file this review was saved to, for a later re-review to confirm fixes against; None when "
        "it could not be saved",
    )
    creator_version: str | None = Field(
        default=None, description="The smart-tool-creator version that made the review, so a re-review can tell"
    )


# endregion

# region: Build smart tool

BuildStatus = Literal["running", "done", "cancelled", "timed-out", "failed"]
# A build's status as its record and its process tell it: `crashed` is running by its record with its process gone.
BuildState = Literal["running", "crashed", "done", "cancelled", "timed-out", "failed"]
BuildEventKind = Literal["started", "progress", "reasoning", "tool", "usage", "steered", "finished", "failed"]
# The fields of a tool event's data that hold its arguments and result in full, left out of its short form.
FULL_FIELDS = ("arguments", "result", "detailed_result")
# Past this many characters, a string in an event's short form is cut, marked with where the whole string is.
SHORTENED_LENGTH = 500


class BuildRecord(BaseModel):
    """A build as its build.json keeps it, so other processes and later builds can find it."""

    build_id: str
    request: str
    directory: Path = Field(description="The tool the build works in")
    context: list[str] = Field(default_factory=list)
    resume: str | None = Field(default=None, description="The build whose session this one continues")
    agent_provider: AgentProvider
    model: str
    reasoning_effort: ReasoningEffort | None = Field(description="What was sent; None when the model takes none")
    session_id: str | None = None
    status: BuildStatus = "running"
    timeout_seconds: int | None = Field(default=None, description="The build's deadline; None when it has none")
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    ended_at: datetime | None = None
    pid: int | None = Field(
        default=None, description="The process running the build; a running build whose process is gone has crashed"
    )
    pid_started: float | None = Field(
        default=None,
        description="When that process started, in seconds since boot, so a later process given its pid is not taken for it",
    )
    last_event: datetime | None = None
    detached: bool = Field(default=False, description="Whether the build runs in a process of its own")


class BuildEvent(BaseModel):
    """One thing that happened in a build, as one JSON line in the build's events.jsonl."""

    id: int = Field(description="Its line number in the build's events.jsonl, from 1")
    build_id: str
    time: datetime = Field(default_factory=lambda: datetime.now(UTC))
    kind: BuildEventKind
    text: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class BuildResult(BaseModel):
    """How a build ended. A build that was cancelled, timed out, or failed can be continued with `next`."""

    build_id: str
    status: BuildStatus
    directory: Path = Field(description="The tool the build worked in")
    report: str = Field(description="The agent's final message, or why there is none")
    session_id: str | None = Field(description="The agent session a later build continues")
    resumable: bool = Field(description="Whether `next` can continue the session on this machine")
    next: str = Field(description="The command that continues the session, with the change to make in its quotes")
    output_message: str = Field(description="The report, how the build ended, and how to go on, for the calling agent")


def brief(event: BuildEvent, truncate: bool = True) -> BuildEvent | None:
    """The event as activity reads return it; None for a `usage` event, which says nothing about the work.

    Its short form leaves out the agent's prompt and a tool's full arguments and result, and cuts every other long
    string but the final report, marked with the line of events.jsonl that keeps it whole. With `truncate` False, the
    event is as events.jsonl keeps it.
    """
    if event.kind == "usage":
        return None
    if not truncate:
        return event
    data = dict(event.data)
    match event.kind:
        case "started" if isinstance(data.get("agent_request"), dict):
            data["agent_request"] = {
                key: value for key, value in data["agent_request"].items() if key != "initial_message"
            }
        case "tool":
            data = {key: value for key, value in data.items() if key not in FULL_FIELDS}
    # The report is what a build ends with, so it is never cut.
    whole = {"report"} if event.kind == "finished" else set()
    data = {key: value if key in whole else _cut(value, event.id) for key, value in data.items()}
    return event.model_copy(update={"text": _cut(event.text, event.id), "data": data})


def _cut(value: Any, line: int) -> Any:
    """`value` with every string in it longer than SHORTENED_LENGTH cut, and marked with where it is whole."""
    if isinstance(value, str):
        if len(value) <= SHORTENED_LENGTH:
            return value
        return (
            f"{value[:SHORTENED_LENGTH]}...[cut at {SHORTENED_LENGTH:,} of {len(value):,} chars; full: line {line} of "
            "events.jsonl]"
        )
    if isinstance(value, dict):
        return {key: _cut(item, line) for key, item in value.items()}
    if isinstance(value, list):
        return [_cut(item, line) for item in value]
    return value


class BuildActivity(BaseModel):
    """A build as it stands and its events, each in its short form, or as events.jsonl keeps it."""

    build: BuildRecord
    state: BuildState
    process_log: Path | None = Field(description="What a detached build's own process printed; None for any other")
    events: list[BuildEvent] = Field(description="In order, without `usage` events")


class BuildSummary(BaseModel):
    """One build, as a list of builds shows it."""

    build_id: str
    state: BuildState
    request: str
    directory: Path = Field(description="The tool the build works in")
    started_at: datetime
    ended_at: datetime | None
    agent_provider: AgentProvider
    model: str
    resume: str | None = Field(description="The build whose session this one continues")
    detached: bool
    resumable: bool = Field(description="Whether a new build can continue its session on this machine")
    has_report: bool


class UnreadableBuild(BaseModel):
    """A build folder whose build.json cannot be read, or the builds directory itself, so a list cannot show it."""

    directory: Path
    reason: str
    remedy: str


class BuildList(BaseModel):
    """Every build a list found, and the build folders it found but could not read."""

    builds: list[BuildSummary] = Field(description="Newest first")
    unreadable: list[UnreadableBuild]


class BuildDetail(BaseModel):
    """One build as it stands: its record, its report, and how it connects to the builds around it."""

    build: BuildRecord
    state: BuildState
    build_directory: Path = Field(description="Where the build keeps its files")
    report: str | None = Field(description="The agent's final message, from report.md; None until it writes one")
    process_log: Path | None = Field(description="What a detached build's own process printed; None for any other")
    resumable: bool = Field(description="Whether a new build can continue its session on this machine")
    next: str = Field(description="The command that continues the session, with the change to make in its quotes")
    resumes: str | None = Field(description="The build whose session this one continues")
    resumed_by: list[str] = Field(description="The builds that continue this one's session, oldest first")


# endregion
