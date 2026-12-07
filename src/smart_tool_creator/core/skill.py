"""Skill: what the tool tells an agent that has decided to drive it."""

from importlib.metadata import metadata
from importlib.metadata import version as distribution_version
from pathlib import Path

from liquid import Environment, StrictUndefined

from smart_tool_creator.capabilities.init.scaffold import MCP_APP_DEPENDENCIES
from smart_tool_creator.core.manifest import MANIFEST_PATH, load_manifest
from smart_tool_creator.schemas import (
    AGENT_PROVIDERS,
    DEFAULT_INTELLIGENCE_MODELS,
    DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    DEFAULT_MAX_PARALLEL_REVIEWS,
    DEFAULT_REVIEW_MODELS,
    DEFAULT_REVIEW_REASONING_EFFORT,
    INTELLIGENCE_MODELS,
    Capability,
    SmartToolCreatorError,
)

DISTRIBUTION = "amplifier-smart-tool-creator"

# One table drives the skill's capability list, so it cannot drift from what the CLI exposes.
# Every capability added to the library gets a row here, naming the capability's own skill:
# the Markdown in the `skills/` folder beside its code, at `capabilities/<name>/skills/skill_<capability>.md`. A skill
# for building a smart tool is its own capability's skill: `skills/<name>/SKILL.md`, in the Agent Skills format.
CAPABILITIES = (
    Capability(
        "manifest", "Print the tool's manifest as JSON.", model_backed=False, skill="core/skills/skill_manifest.md"
    ),
    Capability(
        "list-intelligence-models",
        "Print the models the model-backed capabilities run on, with their reasoning efforts, as JSON.",
        model_backed=False,
        skill="capabilities/intelligence_models/skills/skill_list_intelligence_models.md",
    ),
    Capability(
        "init",
        "Scaffold a new smart tool: a git repository holding a spec-conforming tool that passes the conformance kit.",
        model_backed=False,
        skill="capabilities/init/skills/skill_init.md",
        resources=("capabilities/init/templates/uv-python/mcp-app", "capabilities/init/templates/uv-python/base"),
    ),
    Capability(
        "review-smart-tool",
        "Review a smart tool: the conformance kit, then the spec adherence and best practices reviews together.",
        model_backed=True,
        skill="capabilities/review_smart_tool/skills/skill_review_smart_tool.md",
    ),
    Capability(
        "check-conformance",
        "Run the spec's conformance kit against a smart tool and return its verdict, rule by rule.",
        model_backed=False,
        skill="capabilities/check_conformance/skills/skill_check_conformance.md",
    ),
    Capability(
        "check-spec-adherence",
        "Review a smart tool against the parts of the spec the conformance kit cannot decide, with suggestions.",
        model_backed=True,
        skill="capabilities/check_spec_adherence/skills/skill_check_spec_adherence.md",
    ),
    Capability(
        "check-best-practices",
        "Review a smart tool against practices beyond the spec, with suggestions for its author; never a failure.",
        model_backed=True,
        skill="capabilities/check_best_practices/skills/skill_check_best_practices.md",
    ),
    Capability(
        "build-smart-tool",
        "Build a new smart tool, or extend one, with one agent that has the creator's skills; continue it later.",
        model_backed=True,
        skill="capabilities/build_smart_tool/skills/skill_build_smart_tool.md",
    ),
    Capability(
        "steer-build",
        "Send a message to a running build's agent, from any process.",
        model_backed=False,
        skill="capabilities/build_smart_tool/skills/skill_steer_build.md",
    ),
    Capability(
        "cancel-build",
        "Cancel a running build, from any process; its session can still be continued.",
        model_backed=False,
        skill="capabilities/build_smart_tool/skills/skill_cancel_build.md",
    ),
    Capability(
        "read-build-activity",
        "Print a build's state and what its agent has done, as JSON.",
        model_backed=False,
        skill="capabilities/build_smart_tool/skills/skill_read_build_activity.md",
    ),
    Capability(
        "list-builds",
        "Print every build on this machine, newest first, or the builds of one tool, as JSON.",
        model_backed=False,
        skill="capabilities/build_smart_tool/skills/skill_list_builds.md",
    ),
    Capability(
        "read-build",
        "Print a build with its report and the command that continues it, as JSON.",
        model_backed=False,
        skill="capabilities/build_smart_tool/skills/skill_read_build.md",
    ),
    Capability(
        "researching-a-domain-skill",
        "Print the skill for finding what should shape a smart tool: past sessions, the expertise, other tools.",
        model_backed=False,
        skill="skills/researching-a-domain/SKILL.md",
    ),
    Capability(
        "designing-a-smart-tool-skill",
        "Print the skill for designing a smart tool from findings and the reference smart tools, with its questions.",
        model_backed=False,
        skill="skills/designing-a-smart-tool/SKILL.md",
    ),
    Capability(
        "building-capabilities-skill",
        "Print the skill for building one capability, deterministic or model-backed, in a smart tool.",
        model_backed=False,
        skill="skills/building-capabilities/SKILL.md",
    ),
)

# Paths relative to the skill directory. Both ship inside the package, so both resolve after installation.
SKILL_RESOURCES = ("SMART_TOOL.md", "lib.py")
AGENT_SKILL = "SKILL.md"

ENVIRONMENT = Environment(undefined=StrictUndefined)
# Capability skills are Liquid templates so what they say about defaults cannot drift from the code that applies them.
SKILL_VARIABLES = {
    "agent_providers": AGENT_PROVIDERS,
    "default_intelligence_models": DEFAULT_INTELLIGENCE_MODELS,
    "default_review_models": DEFAULT_REVIEW_MODELS,
    "default_intelligence_reasoning_effort": DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    "default_review_reasoning_effort": DEFAULT_REVIEW_REASONING_EFFORT,
    "default_max_parallel_reviews": DEFAULT_MAX_PARALLEL_REVIEWS,
    "intelligence_models": [model.model_dump() for model in INTELLIGENCE_MODELS],
    "mcp_app_dependencies": MCP_APP_DEPENDENCIES,
}


def skill_directory() -> Path:
    """The installed package root, resolved at runtime, where the tool's own files live."""
    return MANIFEST_PATH.parent.resolve()


def version() -> str:
    """The installed package's version, from its metadata."""
    return distribution_version(DISTRIBUTION)


def repository_url() -> str | None:
    """The tool's canonical source, from the package metadata, or None when the package declares none."""
    for entry in metadata(DISTRIBUTION).get_all("Project-URL") or []:
        label, _, url = str(entry).partition(",")
        if label.strip().lower() == "repository":
            return url.strip()
    return None


def capability(name: str) -> Capability:
    """The capability that answers to `name`, as the skill and the CLI both present it."""
    for entry in CAPABILITIES:
        if entry.name == name:
            return entry
    known = ", ".join(entry.name for entry in CAPABILITIES)
    raise SmartToolCreatorError(
        code="unknown-capability",
        message=f"'{name}' is not a capability of this tool.",
        remedy=f"Name one of: {known}.",
    )


def skill_resources() -> list[str]:
    """The files the skill lists, as paths relative to the skill directory."""
    return _installed(SKILL_RESOURCES)


def capability_skill_resources(name: str) -> list[str]:
    """The files and folders a capability's skill lists, as paths relative to the skill directory."""
    return _installed(capability(name).resources)


def skill(capability: str | None = None) -> str:
    """The tool's skill, or one capability's skill when named."""
    if capability is None:
        return _tool_skill()
    return _capability_skill(capability)


def _tool_skill() -> str:
    """The tool's skill: the manifest body, the capability list, and where the tool's files are."""
    manifest = load_manifest()
    body = [
        manifest.body,
        "",
        "## Capabilities",
        "",
        f"Each has its own skill: `{manifest.name} <capability> --help`.",
        "",
    ]
    for entry in CAPABILITIES:
        kind = "model-backed" if entry.model_backed else "deterministic"
        body.append(f"- `{entry.name}` [{kind}] -- {entry.summary}")
    return _document(manifest.name, [], manifest.name, body, skill_resources())


def _capability_skill(name: str) -> str:
    """One capability's skill: the same shape as the tool's, scoped to what it takes, returns, and fails on."""
    entry = capability(name)
    tool = load_manifest().name
    # The body and the resources are checked together, so neither can name a file the package does not ship.
    body_path, *resources = _installed((entry.skill, *entry.resources))
    kind = "Model-backed." if entry.model_backed else "Deterministic."
    body = [kind, "", skill_body(body_path)]
    return _document(
        f"{tool} {entry.name}",
        [f"Part of `{tool}`; `{tool} --help` is the tool's skill."],
        f"{tool} {entry.name}",
        body,
        resources,
    )


def skill_body(path: str) -> str:
    """The body of a capability's skill: its Liquid template rendered, or an Agent Skill without its frontmatter.

    An agent is handed an Agent Skill's file as it is, so it is printed as it is and never rendered.
    """
    text = (skill_directory() / path).read_text(encoding="utf-8")
    if Path(path).name == AGENT_SKILL:
        return text.split("---", 2)[2].strip()
    return ENVIRONMENT.render(text, **SKILL_VARIABLES).strip()


def _document(name: str, header: list[str], heading: str, body: list[str], resources: list[str]) -> str:
    """Render one skill, so the tool's and a capability's cannot drift apart in shape."""
    repository = repository_url()
    lines = [f'<skill_content name="{name}">', f"Skill directory: {skill_directory()}"]
    # A caller that can run the tool cannot always read its files, so the canonical source stands in for them.
    if repository:
        lines.append(f"Repository: {repository}")
    lines.append(f"Version: {version()}")
    lines.append("Relative paths in this skill are relative to the skill directory.")
    lines += header
    lines += ["", f"# {heading}", "", *body]
    if resources:
        lines += ["", "<skill_resources>"]
        lines += [f"  <file>{path}</file>" for path in resources]
        lines.append("</skill_resources>")
    lines.append("</skill_content>")
    return "\n".join(lines)


def _installed(paths: tuple[str, ...]) -> list[str]:
    """The given paths, checked against the installed package so a skill can never name a path that is not there."""
    root = skill_directory()
    missing = [path for path in paths if not (root / path).exists()]
    if missing:
        raise SmartToolCreatorError(
            code="skill-file-missing",
            message=f"The skill names paths that are not in the installed package: {', '.join(missing)}.",
            remedy=f"Ship them under {root} or drop them from the skill.",
        )
    return list(paths)
