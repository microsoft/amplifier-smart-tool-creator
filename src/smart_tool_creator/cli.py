"""Command line entry point for the Smart Tool Creator."""

import asyncio
from collections.abc import Callable
import io
import json
from pathlib import Path
import sys
from typing import Annotated, Any

from pydantic import ValidationError
import typer

# Typer 0.27 vendors Click, so a command that overrides Click's own hooks has to speak the vendored types.
from typer._click import Context, Parameter
from typer._coercion import bool_flag_type_descriptor
from typer.core import TyperCommand, TyperOption
from typer.models import CommandFunctionType

from smart_tool_creator import lib
from smart_tool_creator.core.skill import DISTRIBUTION
from smart_tool_creator.schemas import (
    AGENT_PROVIDERS,
    DEFAULT_INTELLIGENCE_MODELS,
    DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    DEFAULT_MAX_PARALLEL_REVIEWS,
    DEFAULT_PROBE_TIMEOUT_SECONDS,
    DEFAULT_REVIEW_MODELS,
    DEFAULT_REVIEW_REASONING_EFFORT,
    TIERS,
    AgentProvider,
    Language,
    ReasoningEffort,
    SmartToolCreatorError,
    SmartToolReview,
    Tier,
)

AGENT_PROVIDER_HELP = (
    "What the model-backed work runs through: copilot (GitHub Copilot, signed in as the GitHub CLI's user), "
    "amplifier-agent (Amplifier Agent, with the model provider's credentials), codex (OpenAI Codex, with the "
    "Codex sign-in), or claude (Claude Agent SDK). The first installed, in that order, when omitted."
)


def _reasoning_effort_help(verb: str, default: ReasoningEffort) -> str:
    return (
        f"How hard the model thinks before it {verb}. Applies to every agent provider. When omitted, follows the "
        f"model: {default}, or none for a model that takes none."
    )


def _model_help(defaults: dict[AgentProvider, str]) -> str:
    named = "; ".join(f"{agent_provider}: {model}" for agent_provider, model in defaults.items())
    return (
        "A Copilot model id for copilot, <provider>/<model> for amplifier-agent, a Codex model id for codex, a "
        f"Claude model id for claude. Defaults to {named}."
    )


class CapabilityCommand(TyperCommand):
    """Every capability answers `-h` with the generated summary and `--help` with its skill from the library."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["add_help_option"] = False
        super().__init__(*args, **kwargs)

    def get_params(self, ctx: Context) -> list[Parameter]:
        def short(ctx: Context, param: Parameter, value: bool) -> None:
            if value and not ctx.resilient_parsing:
                typer.echo(ctx.get_help())
                ctx.exit()

        def capability_skill(ctx: Context, param: Parameter, value: bool) -> None:
            if value and not ctx.resilient_parsing:
                typer.echo(lib.skill(self.name))
                ctx.exit()

        return [
            *super().get_params(ctx),
            TyperOption(
                param_decls=["-h"],
                type_descriptor=bool_flag_type_descriptor(),
                is_flag=True,
                is_eager=True,
                expose_value=False,
                callback=short,
                help="Terse summary of this capability.",
            ),
            TyperOption(
                param_decls=["--help"],
                type_descriptor=bool_flag_type_descriptor(),
                is_flag=True,
                is_eager=True,
                expose_value=False,
                callback=capability_skill,
                help="This capability's skill, for an agent about to call it.",
            ),
        ]


class SmartToolTyper(typer.Typer):
    """A Typer whose commands are CapabilityCommand by default, so a capability added later inherits the help split."""

    def command(
        self, *args: Any, cls: type[TyperCommand] | None = None, **kwargs: Any
    ) -> Callable[[CommandFunctionType], CommandFunctionType]:
        return super().command(*args, cls=cls or CapabilityCommand, **kwargs)


app = SmartToolTyper(
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
    # `-h` is the terse summary and `--help` is the skill, at both scopes. On the root, the callback's parameter
    # claims `--help` and Click drops a help option name a parameter already took, which leaves the generated
    # summary on `-h`; on a capability, CapabilityCommand splits the two itself.
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _print_skill(value: bool) -> None:
    """Answer the root `--help` with the skill the library composes, leaving `-h` to Typer."""
    if value:
        typer.echo(lib.skill())
        raise typer.Exit()


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"{DISTRIBUTION} {lib.version()}")
        raise typer.Exit()


@app.callback()
def cli(
    version: Annotated[
        bool,
        typer.Option("--version", "-V", is_eager=True, callback=_print_version, help="Print the version and exit."),
    ] = False,
    help: Annotated[
        bool,
        typer.Option(
            "--help", is_eager=True, callback=_print_skill, help="This tool's skill, for an agent driving it."
        ),
    ] = False,
) -> None:
    """Create, validate, and evaluate smart tools."""


@app.command()
def manifest() -> None:
    """Print the tool's manifest as JSON. Deterministic."""
    typer.echo(lib.load_manifest().model_dump_json(indent=2))


@app.command()
def list_intelligence_models() -> None:
    """Print the models the model-backed capabilities run on, with their reasoning efforts, as JSON. Deterministic."""
    typer.echo(lib.list_intelligence_models().model_dump_json(indent=2))


@app.command()
def init(
    name: Annotated[str, typer.Argument(help="The tool's slug: lowercase alphanumeric and hyphens.")],
    description: Annotated[str, typer.Option("--description", help="What the tool is for and when to reach for it.")],
    directory: Annotated[
        Path | None,
        typer.Option("--directory", help="Where to create it; the name under the current directory when omitted."),
    ] = None,
    language: Annotated[Language, typer.Option("--language", help="The language the tool is written in.")] = (
        "uv-python"
    ),
    # Typer cannot parse a list of Literal values, so the names are checked against AGENT_PROVIDERS here.
    agent_provider: Annotated[
        list[str] | None,
        typer.Option(
            "--agent-provider",
            help="Repeatable; an agent provider its model-backed capabilities can run through: copilot, "
            "amplifier-agent, codex, or claude. Every one when omitted.",
        ),
    ] = None,
    no_agent_providers: Annotated[
        bool,
        typer.Option(
            "--no-agent-providers", help="Ship no agent provider, for a tool whose capabilities are all deterministic."
        ),
    ] = False,
    skill: Annotated[
        bool, typer.Option("--skill", help="Also ship an Agent Skill that teaches an agent to drive the tool.")
    ] = False,
    repository: Annotated[
        str | None,
        typer.Option(
            "--repository",
            help="The https:// URL the tool will be cloned from. Declared in pyproject.toml, used by every install "
            "instruction, and added as the origin remote; nothing is pushed.",
        ),
    ] = None,
    mcp_app: Annotated[
        bool,
        typer.Option("--mcp-app", help="Also ship an MCP App: a view of the tool, built with pnpm into the package."),
    ] = False,
) -> None:
    """Scaffold a new smart tool: a git repository holding a spec-conforming tool that passes the conformance kit. Deterministic."""
    if no_agent_providers and agent_provider:
        raise typer.BadParameter("Give --agent-provider or --no-agent-providers, not both.")
    scaffold = lib.init(
        name,
        description,
        directory=directory,
        language=language,
        agent_providers=[] if no_agent_providers else _agent_providers(agent_provider),
        skill=skill,
        repository=repository,
        mcp_app=mcp_app,
    )
    typer.echo(scaffold.output_message)


def _agent_providers(names: list[str] | None) -> list[AgentProvider] | None:
    if names is None:
        return None
    chosen: list[AgentProvider] = []
    for name in names:
        match = next((agent_provider for agent_provider in AGENT_PROVIDERS if agent_provider == name), None)
        if match is None:
            raise typer.BadParameter(
                f"'{name}' is not one of {', '.join(AGENT_PROVIDERS)}.", param_hint="'--agent-provider'"
            )
        chosen.append(match)
    return chosen


@app.command()
def check_conformance(
    directory: Annotated[
        Path | None,
        typer.Option("--directory", help="The smart tool's distribution root; the current directory when omitted."),
    ] = None,
    timeout: Annotated[
        float, typer.Option("--timeout", help="Seconds allowed for each invocation the kit makes of the tool.")
    ] = DEFAULT_PROBE_TIMEOUT_SECONDS,
) -> None:
    """Run the spec's conformance kit against a smart tool and print its verdict, rule by rule. Deterministic."""
    report = lib.check_conformance(directory=directory, timeout=timeout)
    typer.echo(report.output_message)
    if report.verdict == "FAIL":
        raise typer.Exit(1)


@app.command()
def check_spec_adherence(
    directory: Annotated[
        Path | None,
        typer.Option("--directory", help="The smart tool's distribution root; the current directory when omitted."),
    ] = None,
    check: Annotated[
        list[str] | None,
        typer.Option("--check", help="Repeatable; a check id to review, from the checklist; every check when omitted."),
    ] = None,
    agent_provider: Annotated[
        AgentProvider | None,
        typer.Option("--agent-provider", help=AGENT_PROVIDER_HELP),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help=f"The model the reviewers run on. {_model_help(DEFAULT_REVIEW_MODELS)}"),
    ] = None,
    reasoning_effort: Annotated[
        ReasoningEffort | None,
        typer.Option("--reasoning-effort", help=_reasoning_effort_help("answers", DEFAULT_REVIEW_REASONING_EFFORT)),
    ] = None,
    max_parallel_reviews: Annotated[
        int,
        typer.Option(
            "--max-parallel-reviews", min=1, help="How many reviewer runs go at once; the rest wait their turn."
        ),
    ] = DEFAULT_MAX_PARALLEL_REVIEWS,
) -> None:
    """Review a smart tool against the parts of the spec the conformance kit cannot decide, and suggest fixes. Model-backed: runs through GitHub Copilot, Amplifier Agent, Codex, or Claude, whichever --agent-provider names."""
    report = asyncio.run(
        lib.check_spec_adherence(
            directory=directory,
            checks=check,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
            max_parallel_reviews=max_parallel_reviews,
        )
    )
    typer.echo(report.output_message)
    if report.deviating:
        raise typer.Exit(1)


@app.command()
def check_best_practices(
    directory: Annotated[
        Path | None,
        typer.Option("--directory", help="The smart tool's distribution root; the current directory when omitted."),
    ] = None,
    check: Annotated[
        list[str] | None,
        typer.Option("--check", help="Repeatable; a check id to review, from the checklist; every check when omitted."),
    ] = None,
    agent_provider: Annotated[
        AgentProvider | None,
        typer.Option("--agent-provider", help=AGENT_PROVIDER_HELP),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help=f"The model the reviewers run on. {_model_help(DEFAULT_REVIEW_MODELS)}"),
    ] = None,
    reasoning_effort: Annotated[
        ReasoningEffort | None,
        typer.Option("--reasoning-effort", help=_reasoning_effort_help("answers", DEFAULT_REVIEW_REASONING_EFFORT)),
    ] = None,
    max_parallel_reviews: Annotated[
        int,
        typer.Option(
            "--max-parallel-reviews", min=1, help="How many reviewer runs go at once; the rest wait their turn."
        ),
    ] = DEFAULT_MAX_PARALLEL_REVIEWS,
) -> None:
    """Review a smart tool against practices beyond the spec, and suggest what its author may change; never a failure. Model-backed: runs through GitHub Copilot, Amplifier Agent, Codex, or Claude, whichever --agent-provider names."""
    report = asyncio.run(
        lib.check_best_practices(
            directory=directory,
            checks=check,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
            max_parallel_reviews=max_parallel_reviews,
        )
    )
    typer.echo(report.output_message)


@app.command()
def review_smart_tool(
    directory: Annotated[
        Path | None,
        typer.Option("--directory", help="The smart tool's distribution root; the current directory when omitted."),
    ] = None,
    # Typer cannot parse a list of Literal values, so the names are checked against TIERS here.
    tier: Annotated[
        list[str] | None,
        typer.Option(
            "--tier",
            help="Repeatable; a tier to run: conformance, spec-adherence, or best-practices. Every tier when omitted.",
        ),
    ] = None,
    check: Annotated[
        list[str] | None,
        typer.Option(
            "--check",
            help="Repeatable; a check id from either checklist. Exactly those checks run, and the kit only with "
            "--tier conformance.",
        ),
    ] = None,
    agent_provider: Annotated[
        AgentProvider | None,
        typer.Option("--agent-provider", help=AGENT_PROVIDER_HELP),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help=f"The model the reviewers run on. {_model_help(DEFAULT_REVIEW_MODELS)}"),
    ] = None,
    reasoning_effort: Annotated[
        ReasoningEffort | None,
        typer.Option("--reasoning-effort", help=_reasoning_effort_help("answers", DEFAULT_REVIEW_REASONING_EFFORT)),
    ] = None,
    max_parallel_reviews: Annotated[
        int,
        typer.Option(
            "--max-parallel-reviews",
            min=1,
            help="How many reviewer runs of both tiers go at once; the rest wait their turn.",
        ),
    ] = DEFAULT_MAX_PARALLEL_REVIEWS,
    previous_review: Annotated[
        Path | None,
        typer.Option(
            "--previous-review",
            help="An earlier review's JSON, the file its output names. Re-reviews only what it found, to confirm the "
            "fixes; takes no --tier or --check.",
        ),
    ] = None,
) -> None:
    """Review a smart tool: the conformance kit as a gate, then the spec adherence and best practices reviews. Model-backed: runs through GitHub Copilot, Amplifier Agent, Codex, or Claude, whichever --agent-provider names."""
    review = asyncio.run(
        lib.review_smart_tool(
            directory=directory,
            tiers=_tiers(tier),
            checks=check,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
            max_parallel_reviews=max_parallel_reviews,
            previous=_previous_review(previous_review),
        )
    )
    typer.echo(review.output_message)
    if review.failed:
        raise typer.Exit(1)


def _previous_review(path: Path | None) -> SmartToolReview | None:
    if path is None:
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise SmartToolCreatorError(
            code="previous-review-unreadable",
            message=f"Could not read the earlier review at {path}: {error.strerror or error}.",
            remedy='Pass the JSON file an earlier review-smart-tool run names after "Saved to".',
        ) from None
    try:
        return SmartToolReview.model_validate_json(text)
    except ValidationError as error:
        saved_by = _saved_by(text)
        if saved_by is not None and saved_by != lib.version():
            raise SmartToolCreatorError(
                code="previous-review-other-version",
                message=f"{path} was saved by smart-tool-creator {saved_by}, and {lib.version()} cannot read it: "
                f"{error.errors()[0]['msg']}.",
                remedy="Run a full review without --previous-review; its output names the file to re-review against.",
            ) from None
        raise SmartToolCreatorError(
            code="previous-review-invalid",
            message=f"{path} is not a review-smart-tool review: {error}",
            remedy='Pass the JSON file an earlier review-smart-tool run names after "Saved to", unchanged.',
        ) from None


def _saved_by(text: str) -> str | None:
    """The smart-tool-creator version a saved review names, None when the text names none."""
    try:
        saved = json.loads(text)
    except ValueError:
        return None
    version = saved.get("creator_version") if isinstance(saved, dict) else None
    return version if isinstance(version, str) else None


def _tiers(names: list[str] | None) -> list[Tier] | None:
    if names is None:
        return None
    chosen: list[Tier] = []
    for name in names:
        match = next((tier for tier in TIERS if tier == name), None)
        if match is None:
            raise typer.BadParameter(f"'{name}' is not one of {', '.join(TIERS)}.", param_hint="'--tier'")
        chosen.append(match)
    return chosen


@app.command()
def add_smart_capability(
    request: Annotated[
        str, typer.Argument(help="What the capability does, for whom, and what it takes in and gives back.")
    ],
    directory: Annotated[
        Path | None, typer.Option("--directory", help="The smart tool to work in; the current directory when omitted.")
    ] = None,
    context: Annotated[
        list[str] | None,
        typer.Option("--context", help="Repeatable; text, or paths the agent should read before it designs anything."),
    ] = None,
    agent_provider: Annotated[
        AgentProvider | None,
        typer.Option("--agent-provider", help=AGENT_PROVIDER_HELP),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option("--model", help=f"The model the agent runs on. {_model_help(DEFAULT_INTELLIGENCE_MODELS)}"),
    ] = None,
    reasoning_effort: Annotated[
        ReasoningEffort | None,
        typer.Option("--reasoning-effort", help=_reasoning_effort_help("acts", DEFAULT_INTELLIGENCE_REASONING_EFFORT)),
    ] = None,
) -> None:
    """Add one model-backed capability to an existing smart tool: library, CLI, tests, and docs, verified against the tool's own checks. Model-backed: runs through GitHub Copilot, Amplifier Agent, Codex, or Claude, whichever --agent-provider names."""
    added = asyncio.run(
        lib.add_smart_capability(
            request,
            directory=directory,
            context=context,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
        )
    )
    typer.echo(added.output_message)
    if any(check.status == "failed" for check in added.checks):
        raise typer.Exit(1)


def main() -> int:
    # A Windows console or pipe defaults to a legacy code page, which cannot encode much of what a tool prints.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    try:
        app()
    except SmartToolCreatorError as error:
        typer.echo(error, err=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
