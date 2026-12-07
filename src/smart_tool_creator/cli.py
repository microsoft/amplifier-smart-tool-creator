"""Command line entry point for the Smart Tool Creator."""

import asyncio
from collections.abc import Callable, Coroutine, Generator
import contextlib
import io
import json
from pathlib import Path
import signal
import sys
from types import FrameType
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
    BuildEvent,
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

# Every signal that ends the process, so a build it runs is cancelled and its session stays whole.
CANCELLING_SIGNALS = ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK")
# Past this many characters, an event's text on stderr is cut; events.jsonl keeps it whole.
EVENT_TEXT_LENGTH = 300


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
        typer.Option(
            "--directory",
            help="Where to create it; the name under the current directory when omitted. Files already there are "
            "left as they are and not committed.",
        ),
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
    timeout: Annotated[
        int | None,
        typer.Option("--timeout", min=1, help="Seconds each reviewer may take. No limit when omitted."),
    ] = None,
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
            timeout_seconds=timeout,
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
    timeout: Annotated[
        int | None,
        typer.Option("--timeout", min=1, help="Seconds each reviewer may take. No limit when omitted."),
    ] = None,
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
            timeout_seconds=timeout,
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
    timeout: Annotated[
        int | None,
        typer.Option("--timeout", min=1, help="Seconds each reviewer may take. No limit when omitted."),
    ] = None,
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
            timeout_seconds=timeout,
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
def build_smart_tool(
    request: Annotated[
        str, typer.Argument(help="What the tool is for, or what to change in it, in the words of whoever wants it.")
    ],
    directory: Annotated[
        Path | None,
        typer.Option(
            "--directory",
            help="An empty or new directory for a new tool, one holding other files to build a new tool among them, or "
            "one holding a smart-tool.json to extend; the current directory when omitted, or the earlier build's with "
            "--resume.",
        ),
    ] = None,
    context: Annotated[
        list[str] | None,
        typer.Option(
            "--context",
            help="Repeatable; text that holds or names what the agent should draw on: notes, a design, files, "
            "directories, repositories, URLs, where past sessions are.",
        ),
    ] = None,
    resume: Annotated[
        str | None,
        typer.Option("--resume", help="An earlier build's id; continues its session, in its directory."),
    ] = None,
    detach: Annotated[
        bool,
        typer.Option(
            "--detach",
            help="Run the build in a process of its own that outlives this one; print how to follow it and exit "
            "once its agent runs.",
        ),
    ] = False,
    timeout: Annotated[
        int | None,
        typer.Option(
            "--timeout",
            min=1,
            help="Seconds the build may take; the agent is told to wrap up at 85%. No limit when omitted.",
        ),
    ] = None,
    agent_provider: Annotated[
        AgentProvider | None,
        typer.Option("--agent-provider", help=f"{AGENT_PROVIDER_HELP} With --resume, the earlier build's."),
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
    """Build a new smart tool, or extend one, with one agent that has the creator's skills; continue it with --resume. Model-backed: runs through GitHub Copilot, Amplifier Agent, Codex, or Claude, whichever --agent-provider names."""
    exit_code = asyncio.run(
        _build(
            lib.build_smart_tool(
                request,
                directory=directory,
                context=context,
                resume=resume,
                detach=detach,
                timeout_seconds=timeout,
                agent_provider=agent_provider,
                model=model,
                reasoning_effort=reasoning_effort,
            )
        )
    )
    if exit_code:
        raise typer.Exit(exit_code)


async def _build(starting: Coroutine[Any, Any, lib.BuildRun | lib.DetachedBuildRun]) -> int:
    """Run a build to its end, its events on stderr as they come and its output message on stdout, and the exit code
    its end calls for.

    A detached build goes on in its own process, so only how to follow it is printed.
    """
    run = await starting
    if isinstance(run, lib.DetachedBuildRun):
        typer.echo(run.output_message)
        return 0
    with _cancelled_by_signals(run):
        async for event in run.events():
            _print_event(event)
        result = await run.result()
    typer.echo(result.output_message)
    return 0 if result.status == "done" else 1


def _print_event(event: BuildEvent) -> None:
    if event.kind == "usage":
        return
    text = " ".join(event.text.split())
    if len(text) > EVENT_TEXT_LENGTH:
        text = f"{text[:EVENT_TEXT_LENGTH]}... [event {event.id} of events.jsonl has all of it]"
    typer.echo(f"{event.id} {event.kind}: {text}".rstrip(), err=True)


@contextlib.contextmanager
def _cancelled_by_signals(run: lib.BuildRun) -> Generator[None]:
    """Cancel the build on every signal that ends the process, so its session is drained and can be continued."""
    loop = asyncio.get_running_loop()
    cancelling: set[asyncio.Task[None]] = set()

    def cancel() -> None:
        task = asyncio.ensure_future(run.cancel())
        cancelling.add(task)
        task.add_done_callback(cancelling.discard)

    def handler(signum: int, frame: FrameType | None) -> None:
        loop.call_soon_threadsafe(cancel)

    previous: dict[signal.Signals, Any] = {}
    for name in CANCELLING_SIGNALS:
        number = getattr(signal, name, None)
        if isinstance(number, signal.Signals):
            previous[number] = signal.signal(number, handler)
    try:
        yield
    finally:
        for number, original in previous.items():
            signal.signal(number, original)


@app.command()
def steer_build(
    build_id: Annotated[str, typer.Argument(help="The running build.")],
    message: Annotated[str, typer.Argument(help="What to tell its agent.")],
) -> None:
    """Send a message to a running build's agent, from any process. Deterministic."""
    lib.steer_build(build_id, message)


@app.command()
def cancel_build(build_id: Annotated[str, typer.Argument(help="The running build.")]) -> None:
    """Cancel a running build, from any process; its session can still be continued. Deterministic."""
    lib.cancel_build(build_id)


@app.command()
def read_build_activity(
    build_id: Annotated[str, typer.Argument(help="The build, running or ended.")],
    after_event: Annotated[
        int | None, typer.Option("--after-event", help="Only events after this id, such as the last one read.")
    ] = None,
    before_event: Annotated[int | None, typer.Option("--before-event", help="Only events before this id.")] = None,
    tail_events: Annotated[int | None, typer.Option("--tail-events", help="Of those, only the last this many.")] = None,
    no_truncate: Annotated[
        bool, typer.Option("--no-truncate", help="The events whole, as events.jsonl keeps them.")
    ] = False,
) -> None:
    """Print a build's state and what its agent has done, as JSON. Deterministic."""
    activity = lib.read_build_activity(
        build_id, after_event=after_event, before_event=before_event, tail_events=tail_events, truncate=not no_truncate
    )
    typer.echo(activity.model_dump_json(indent=2))


@app.command()
def list_builds(
    directory: Annotated[
        Path | None, typer.Option("--directory", help="Only the builds of the tool in this directory.")
    ] = None,
) -> None:
    """Print every build on this machine, newest first, and those that cannot be read, as JSON. Deterministic."""
    typer.echo(lib.list_builds(directory=directory).model_dump_json(indent=2))


@app.command()
def read_build(build_id: Annotated[str, typer.Argument(help="The build, running or ended.")]) -> None:
    """Print a build with its report and the command that continues it, as JSON. Deterministic."""
    typer.echo(lib.read_build(build_id).model_dump_json(indent=2))


@app.command()
def researching_a_domain_skill() -> None:
    """Print the skill for finding what should shape a smart tool. Deterministic."""
    typer.echo(lib.researching_a_domain_skill())


@app.command()
def designing_a_smart_tool_skill() -> None:
    """Print the skill for designing a smart tool from findings and the reference smart tools. Deterministic."""
    typer.echo(lib.designing_a_smart_tool_skill())


@app.command()
def building_capabilities_skill() -> None:
    """Print the skill for building one capability in a smart tool. Deterministic."""
    typer.echo(lib.building_capabilities_skill())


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
