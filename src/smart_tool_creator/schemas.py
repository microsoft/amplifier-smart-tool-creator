from pathlib import Path
from typing import Literal, NamedTuple, get_args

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
        ("amplifier-agent", "openai/gpt-6.2-sol", "GPT-6.2 Sol", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6.2-astra", "GPT-6.2 Astra", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6.1-sol", "GPT-6.1 Sol", REASONING_EFFORTS),
        ("amplifier-agent", "openai/gpt-6-astra", "GPT-6 Astra", REASONING_EFFORTS),
        ("amplifier-agent", "anthropic/claude-sonnet-5-5", "Claude Sonnet 5.5", REASONING_EFFORTS),
        ("amplifier-agent", "anthropic/claude-opus-5-5", "Claude Opus 5.5", REASONING_EFFORTS),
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
    skill: str  # the capability's skill body, a Markdown file relative to the skill directory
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

# region: Add smart capability


class Check(BaseModel):
    """One of the extended tool's own checks, as it stood after the agent finished."""

    name: str
    command: list[str]
    status: Literal["passed", "failed", "skipped"]
    output: str = Field(
        description="The tail of the combined output when it failed, the reason when it was skipped, empty when it passed"
    )


class AddedCapability(BaseModel):
    """What add_smart_capability produced."""

    root: Path = Field(description="The extended tool's distribution root")
    report: str = Field(description="The agent's final message: what it added, how to try it, caveats")
    checks: list[Check] = Field(description="The tool's own checks, run after the work finished")
    fix_rounds: int = Field(description="Extra agent runs spent on failing checks")
    output_message: str = Field(
        description="The report, the checks, what to do next, and any check still failing, for the calling agent"
    )


# endregion
