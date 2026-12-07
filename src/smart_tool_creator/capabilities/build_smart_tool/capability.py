"""Build smart tool: one agent builds a new smart tool, or extends one, with the creator's skills and commands."""

import asyncio
from collections.abc import AsyncIterator
import contextlib
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from typing import IO, Any, Protocol

from liquid import Environment, StrictUndefined
from pydantic import BaseModel

from smart_tool_creator.capabilities.build_smart_tool.record import (
    CANCEL,
    EVENTS,
    PROCESS_LOG,
    REPORT,
    SESSION,
    STEER,
    alive,
    build_directory,
    build_state,
    load_record,
    new_build_directory,
    next_command,
    process_started,
    read_events,
    resumable,
    write_record,
    write_steering,
)
from smart_tool_creator.capabilities.build_smart_tool.tooling import command_directory, skill_directories
from smart_tool_creator.capabilities.intelligence_models.intelligence_models import reasoning_effort_for
from smart_tool_creator.intelligence.interface import (
    AgentRun,
    Intelligence,
    resolve_agent_provider,
    select_intelligence,
)
from smart_tool_creator.intelligence.schemas import AgentEvent, AgentRequest, AgentResult, HostWorkspace
from smart_tool_creator.schemas import (
    AGENT_PROVIDERS,
    DEFAULT_INTELLIGENCE_MODELS,
    DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    AgentProvider,
    BuildEvent,
    BuildEventKind,
    BuildRecord,
    BuildResult,
    BuildStatus,
    ReasoningEffort,
    SmartToolCreatorError,
)

HERE = Path(__file__).parent
PROMPT_PATH = HERE / "prompt.md.liquid"
RESUME_PROMPT_PATH = HERE / "resume_prompt.md.liquid"
WRAP_UP_PATH = HERE / "wrap_up.md.liquid"
OUTPUT_MESSAGE_PATH = HERE / "output_message.md.liquid"
DETACHED_MESSAGE_PATH = HERE / "detached_message.md.liquid"

DESCRIPTOR = "smart-tool.json"
# How often the process running a build looks for steering messages and a cancel from other processes, and a
# detached build's run for its events.
POLL_SECONDS = 1.0
# The agent's own timeout outlasts the build's, so the build is what stops it and the session drains whole.
AGENT_TIMEOUT_GRACE_SECONDS = 60
# The share of its time after which a build tells its agent to wrap up and write its report.
WRAP_UP_FRACTION = 0.85
# The parts of the record the `started` event repeats, so the events alone say what was asked and how.
STARTED_FIELDS = {
    "request",
    "context",
    "resume",
    "agent_provider",
    "model",
    "reasoning_effort",
    "timeout_seconds",
    "pid",
    "detached",
}
# What starts a detached build, given its request on stdin. Tests swap it for a command that fakes the agent.
BACKGROUND_COMMAND = [sys.executable, "-m", "smart_tool_creator.capabilities.build_smart_tool.background"]

ENVIRONMENT = Environment(undefined=StrictUndefined)


class BuildRun(Protocol):
    """A running build: its events, a way to talk to its agent, and how it ended."""

    build_id: str
    build_directory: Path

    def events(self) -> AsyncIterator[BuildEvent]:
        """Every event from the start, then live ones until the build ends with `finished` or `failed`."""
        ...

    async def steer(self, message: str) -> None:
        """Send a message to the agent while it works; a `steered` event shows when it is delivered."""
        ...

    async def cancel(self) -> None:
        """End the build and wait for it to stop; its session can still be continued."""
        ...

    async def result(self) -> BuildResult:
        """Wait for the build to end; raises the SmartToolCreatorError a `failed` event carries."""
        ...


class DetachedBuildRequest(BaseModel):
    """What `build_smart_tool` hands the process a detached build runs in; its directory is resolved."""

    request: str
    directory: Path | None
    context: list[str] | None
    resume: str | None
    timeout_seconds: int | None
    agent_provider: AgentProvider | None
    model: str | None
    reasoning_effort: ReasoningEffort | None


class InProcessBuildRun:
    """A build whose agent this process runs, acting on the steering messages and the cancel left in its directory."""

    def __init__(
        self,
        record: BuildRecord,
        folder: Path,
        intelligence: Intelligence,
        request: AgentRequest,
        next_command: str,
    ) -> None:
        self.build_id = record.build_id
        self.build_directory = folder
        self._folder = folder
        self._record = record
        self._intelligence = intelligence
        self._request = request
        self._next = next_command
        self._events: list[BuildEvent] = []
        # Replaced on every append, so a reader waits on the one current when it ran out of events.
        self._appended = asyncio.Event()
        self._agent: AgentRun | None = None
        self._agent_started = asyncio.Event()
        # Steering messages and whether each is the build's own wrap-up, waiting for the agent to run.
        self._pending: list[tuple[str, bool]] = []
        self._cancelling = False
        self._cancel_task: asyncio.Task[None] | None = None
        started = {
            "directory": str(record.directory),
            **record.model_dump(mode="json", include=STARTED_FIELDS),
            "build_directory": str(folder),
            "implementation": intelligence.implementation,
            "agent_request": request.model_dump(mode="json", exclude={"output_schema"}),
        }
        self._emit(
            "started", f"Build {self.build_id} started in {record.directory}; its files are in {folder}.", started
        )
        self._task = asyncio.create_task(self._drive())

    def events(self) -> AsyncIterator[BuildEvent]:
        """Every event from the start, then live ones until the build ends with `finished` or `failed`."""
        return self._replay()

    async def steer(self, message: str) -> None:
        """Send a message to the agent while it works; a `steered` event shows when it is delivered."""
        if self._task.done():
            raise _not_running(self.build_id, self._record.status)
        if self._cancelling:
            self._undelivered(message, wrap_up=False)
            return
        if self._agent is None or self._pending:
            self._pending.append((message, False))
            return
        await self._deliver(message, wrap_up=False)

    async def cancel(self) -> None:
        """End the build and wait for it to stop; its session can still be continued."""
        self._request_cancel()
        await asyncio.wait([self._task])

    async def result(self) -> BuildResult:
        """Wait for the build to end; raises the SmartToolCreatorError a `failed` event carries."""
        return await asyncio.shield(self._task)

    async def running(self) -> None:
        """Return once the agent runs or the build has ended; raises the SmartToolCreatorError of a build that failed."""
        started = asyncio.ensure_future(self._agent_started.wait())
        await asyncio.wait([started, self._task], return_when=asyncio.FIRST_COMPLETED)
        started.cancel()
        if self._task.done() and not self._task.cancelled():
            error = self._task.exception()
            if isinstance(error, SmartToolCreatorError):
                raise error

    async def _replay(self) -> AsyncIterator[BuildEvent]:
        index = 0
        while True:
            appended = self._appended
            while index < len(self._events):
                event = self._events[index]
                index += 1
                yield event
                if event.kind in ("finished", "failed"):
                    return
            if self._task.done():
                return
            await appended.wait()

    async def _drive(self) -> BuildResult:
        try:
            result = await self._run()
        except Exception as error:
            failure = error if isinstance(error, SmartToolCreatorError) else self._unexpected(error)
            # Recorded as far as the disk allows, so the caller still hears why when it does not.
            with contextlib.suppress(OSError):
                if self._record.status == "running":
                    self._end("failed", None)
                data = {"code": failure.code, "message": failure.message, "remedy": failure.remedy}
                self._emit("failed", str(failure), data)
            if failure is error:
                raise
            raise failure from error
        finally:
            self._appended.set()
        self._emit("finished", f"Build {result.status}.", result.model_dump(mode="json"))
        return result

    def _unexpected(self, error: Exception) -> SmartToolCreatorError:
        return SmartToolCreatorError(
            code="build-error",
            message=f"Build {self.build_id} stopped on an unexpected error: {type(error).__name__}: {error}",
            remedy=f"Read what it did with `smart-tool-creator read-build-activity {self.build_id} --tail-events 20`, "
            f"then continue its session with `{self._next}`, or start the build again.",
        )

    async def _run(self) -> BuildResult:
        timeout_seconds = self._record.timeout_seconds
        deadline = None if timeout_seconds is None else asyncio.get_running_loop().time() + timeout_seconds
        watcher = asyncio.create_task(self._watch())
        wrap_up = asyncio.create_task(self._wrap_up(timeout_seconds)) if timeout_seconds else None
        forward: asyncio.Task[None] | None = None
        timed_out = False
        try:
            try:
                async with asyncio.timeout_at(deadline):
                    agent = await self._intelligence.start(self._request)
                    self._agent = agent
                    self._agent_started.set()
                    self._note_session()
                    forward = asyncio.create_task(self._forward(agent))
                    if self._cancelling:
                        self._request_cancel()
                    outcome = await agent.result()
            except TimeoutError:
                timed_out = True
                outcome = await self._stop_after_timeout()
            if forward is not None:
                await forward
            if self._cancel_task is not None:
                await self._cancel_task
        finally:
            watcher.cancel()
            if wrap_up is not None:
                wrap_up.cancel()
            self._collect_steering()
            self._drop_pending()
        return self._finish(outcome, timed_out)

    def _finish(self, outcome: AgentResult, timed_out: bool) -> BuildResult:
        status: BuildStatus
        # A cancel asked for wins over a deadline that passed while the agent was still stopping.
        if timed_out and not self._cancelling:
            status = "timed-out"
            report = self._report(outcome.text, f"it timed out after {self._record.timeout_seconds} seconds")
        elif outcome.cancelled or timed_out:
            status, report = "cancelled", self._report(outcome.text, "it was cancelled")
        elif outcome.error is not None:
            status = "failed"
            report = f"No report: the agent failed: {outcome.error}"
            if outcome.text.strip():
                report += f"\n\nIts last message: {outcome.text.strip()}"
        elif not outcome.text.strip():
            status, report = "failed", "No report: the agent ended without writing one."
        elif not (self._record.directory / DESCRIPTOR).is_file():
            # Every build, new, in place, or extending, leaves a tool there, so one without is not done.
            status = "failed"
            report = self._report(
                f"No smart tool: the agent ended without one in {self._record.directory}, which has no "
                f"{DESCRIPTOR} at its root. Continue the session with `{self._next}`, saying what is missing, or "
                f"read the agent's report below for what stopped it.\n\n{outcome.text.strip()}",
                "it ended",
            )
        else:
            status, report = "done", self._report(outcome.text, "it ended")
        self._end(status, outcome.session_id)
        return self._result(status, report)

    def _report(self, text: str, ending: str) -> str:
        """The agent's final message, kept in report.md; without one, report.md is not made."""
        if not text.strip():
            return f"No report: {ending} before the agent wrote one."
        (self._folder / REPORT).write_text(text, encoding="utf-8")
        return text

    def _result(self, status: BuildStatus, report: str) -> BuildResult:
        directory = self._record.directory
        session_id = self._record.session_id
        continuable = resumable(self._record)
        output_message = _render(
            OUTPUT_MESSAGE_PATH,
            report=report.strip(),
            build_id=self.build_id,
            status=status,
            ending=_ending(status, self._record.timeout_seconds),
            directory=str(directory),
            quoted_directory=_quoted(str(directory)),
            events=str(self._folder / EVENTS),
            session_id=session_id,
            resumable=continuable,
            next=self._next,
            new_build=_new_build_command(directory),
        ).rstrip()
        return BuildResult(
            build_id=self.build_id,
            status=status,
            directory=directory,
            report=report,
            session_id=session_id,
            resumable=continuable,
            next=self._next,
            output_message=output_message,
        )

    async def _wrap_up(self, timeout_seconds: int) -> None:
        """Tell the agent how little time is left, so it reports what it has before the build stops it."""
        await asyncio.sleep(timeout_seconds * WRAP_UP_FRACTION)
        message = _render(WRAP_UP_PATH, left=_duration(timeout_seconds * (1 - WRAP_UP_FRACTION))).strip()
        if self._agent is None or self._pending:
            self._pending.append((message, True))
            return
        try:
            await self._deliver(message, wrap_up=True)
        except SmartToolCreatorError as error:
            self._emit("steered", message, {"error": str(error), "code": error.code, "wrap_up": True})

    async def _stop_after_timeout(self) -> AgentResult:
        agent = self._agent
        if agent is None:
            return AgentResult(error="The agent did not start in time.")
        await agent.cancel()
        return await agent.result()

    async def _forward(self, agent: AgentRun) -> None:
        async for event in agent.events():
            self._forward_one(event)

    def _forward_one(self, event: AgentEvent) -> None:
        match event.kind:
            case "message":
                self._emit("progress", event.text, event.data, event.time)
            case "reasoning":
                self._emit("reasoning", event.text, event.data, event.time)
            case "tool_call" | "tool_result":
                phase = "call" if event.kind == "tool_call" else "result"
                data = {**event.data, "phase": phase}
                # The text is the result already, so events.jsonl keeps it once.
                if phase == "result" and data.get("result") == event.text:
                    del data["result"]
                self._emit("tool", event.text, data, event.time)
            case "usage":
                self._emit("usage", event.text, event.data, event.time)
            case "terminal":
                pass

    async def _watch(self) -> None:
        """Act on what other processes left in the build's directory, and deliver queued steering messages."""
        while True:
            self._note_session()
            if (self._folder / CANCEL).exists():
                self._request_cancel()
            self._collect_steering()
            if self._cancelling:
                self._drop_pending()
            while self._agent is not None and self._pending and not self._cancelling:
                message, wrap_up = self._pending.pop(0)
                try:
                    await self._deliver(message, wrap_up=wrap_up)
                except SmartToolCreatorError as error:
                    data: dict[str, Any] = {"error": str(error), "code": error.code}
                    self._emit("steered", message, {**data, "wrap_up": True} if wrap_up else data)
            await asyncio.sleep(POLL_SECONDS)

    def _collect_steering(self) -> None:
        """Queue the steering messages other processes left in the build's directory."""
        for path in sorted((self._folder / STEER).glob("*.json")):
            self._pending.append((json.loads(path.read_text(encoding="utf-8"))["message"], False))
            path.unlink()

    def _drop_pending(self) -> None:
        while self._pending:
            self._undelivered(*self._pending.pop(0))

    def _undelivered(self, message: str, wrap_up: bool) -> None:
        """Record a steering message that will never reach the agent, as a delivery that failed."""
        ending = "was cancelled" if self._cancelling else "ended"
        error = SmartToolCreatorError(
            code="steering-not-delivered",
            message=f"Build {self.build_id} {ending} before the message reached its agent.",
            remedy=f"Continue its session with the message as the request: `{self._next}`.",
        )
        data: dict[str, Any] = {"error": str(error), "code": error.code}
        self._emit("steered", message, {**data, "wrap_up": True} if wrap_up else data)

    async def _deliver(self, message: str, wrap_up: bool) -> None:
        if self._agent is None:
            raise _not_running(self.build_id, self._record.status)
        await self._agent.steer(message)
        data: dict[str, Any] = {"steering": self._intelligence.steering}
        self._emit("steered", message, {**data, "wrap_up": True} if wrap_up else data)

    def _request_cancel(self) -> None:
        self._cancelling = True
        if self._agent is not None and self._cancel_task is None:
            self._cancel_task = asyncio.create_task(self._agent.cancel())

    def _note_session(self) -> None:
        """Keep the session in build.json as soon as it is known, so a killed process leaves a build to continue."""
        session_id = self._agent.session_id if self._agent is not None else None
        if session_id is not None and session_id != self._record.session_id:
            self._record = self._record.model_copy(update={"session_id": session_id})
            write_record(self._folder, self._record)

    def _end(self, status: BuildStatus, session_id: str | None) -> None:
        self._record = self._record.model_copy(
            update={
                "status": status,
                "ended_at": datetime.now(UTC),
                "session_id": session_id or self._record.session_id,
            }
        )
        write_record(self._folder, self._record)

    def _emit(
        self, kind: BuildEventKind, text: str = "", data: dict[str, Any] | None = None, time: datetime | None = None
    ) -> None:
        # Numbered here, the only writer of events.jsonl, so an event's id is its line there.
        event = BuildEvent(id=len(self._events) + 1, build_id=self.build_id, kind=kind, text=text, data=data or {})
        if time is not None:
            event.time = time
        with (self._folder / EVENTS).open("a", encoding="utf-8") as events:
            events.write(json.dumps(event.model_dump(mode="json")) + "\n")
        # Kept with every event, so a reader of build.json sees the build is still moving.
        self._record = self._record.model_copy(update={"last_event": event.time})
        write_record(self._folder, self._record)
        self._events.append(event)
        self._appended.set()
        self._appended = asyncio.Event()


class DetachedBuildRun:
    """A build running in a process of its own, followed through the files that process writes."""

    def __init__(self, build_id: str, folder: Path, output_message: str) -> None:
        self.build_id = build_id
        self.build_directory = folder
        self.output_message = output_message

    def events(self) -> AsyncIterator[BuildEvent]:
        """Every event from the start, then each as the build's process writes it, until the build ends."""
        return self._follow()

    async def steer(self, message: str) -> None:
        """Send a message to the agent while it works; a `steered` event shows when it is delivered."""
        await asyncio.to_thread(steer_build, self.build_id, message)

    async def cancel(self) -> None:
        """End the build and wait for it to stop; its session can still be continued."""
        # A build that has ended already needs no stopping.
        with contextlib.suppress(SmartToolCreatorError):
            await asyncio.to_thread(cancel_build, self.build_id)
        async for _ in self._follow():
            pass

    async def result(self) -> BuildResult:
        """Wait for the build to end; raises the SmartToolCreatorError a `failed` event carries, or `build-crashed`."""
        last: BuildEvent | None = None
        async for event in self._follow():
            last = event
        if last is not None and last.kind == "finished":
            return BuildResult.model_validate(last.data)
        if last is not None and last.kind == "failed":
            raise SmartToolCreatorError(last.data["code"], last.data["message"], last.data["remedy"])
        raise _crashed(await asyncio.to_thread(load_record, self.build_id))

    async def _follow(self) -> AsyncIterator[BuildEvent]:
        path = self.build_directory / EVENTS
        offset = 0
        while True:
            # Looked at before reading, so every event of a build whose process is seen gone is read.
            record = await asyncio.to_thread(load_record, self.build_id)
            ended = _process_gone(record)
            events, offset = await asyncio.to_thread(read_events, path, offset)
            for event in events:
                yield event
                if event.kind in ("finished", "failed"):
                    return
            if ended:
                return
            await asyncio.sleep(POLL_SECONDS)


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
) -> BuildRun:
    """Start a build and return its run once its agent is starting; the work goes on in the background, or, detached,
    in a process of its own that outlives this one."""
    if not detach:
        return await _start(
            request=request,
            directory=directory,
            context=context,
            resume=resume,
            timeout_seconds=timeout_seconds,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
            intelligence=intelligence,
            detached=False,
        )
    if intelligence is not None:
        raise SmartToolCreatorError(
            code="detach-with-intelligence",
            message="A detached build runs its agent in its own process, which the intelligence passed cannot reach.",
            remedy="Leave out detach to run the agent with that intelligence here, or leave out the intelligence.",
        )
    detached = DetachedBuildRequest(
        request=request,
        directory=directory.resolve() if directory is not None else None,
        context=context,
        resume=resume,
        timeout_seconds=timeout_seconds,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
    )
    return await _detach(detached)


async def start_detached(request: DetachedBuildRequest, intelligence: Intelligence | None) -> InProcessBuildRun:
    """Start the build a detached request asks for in this process, which is that build's own."""
    return await _start(**dict(request), intelligence=intelligence, detached=True)


def steer_build(build_id: str, message: str) -> None:
    """Leave a steering message for the process running the build to deliver."""
    write_steering(_running_build(build_id), message)


def cancel_build(build_id: str) -> None:
    """Leave the cancel the process running the build acts on."""
    (_running_build(build_id) / CANCEL).touch()


async def _start(
    request: str,
    directory: Path | None,
    context: list[str] | None,
    resume: str | None,
    timeout_seconds: int | None,
    agent_provider: AgentProvider | None,
    model: str | None,
    reasoning_effort: ReasoningEffort | None,
    intelligence: Intelligence | None,
    detached: bool,
) -> InProcessBuildRun:
    """Start the build in this process; everything that can fail before the agent starts is checked first, so a
    failure leaves no build behind."""
    request = request.strip()
    entries = list(context or [])
    _preflight(request, timeout_seconds)
    resumed = _resumed(resume, agent_provider) if resume is not None else None
    if resumed is not None and agent_provider is None:
        agent_provider = resumed.agent_provider
    root = _directory(directory, resumed)
    # What the agent finds there: a tool to extend, files to build a new tool among, or nothing.
    if (root / DESCRIPTOR).is_file():
        workspace = "tool"
    elif root.is_dir() and any(root.iterdir()):
        workspace = "files"
    else:
        workspace = "empty"
    if intelligence is None:
        agent_provider = resolve_agent_provider(agent_provider)
    provider = agent_provider or AGENT_PROVIDERS[0]
    intelligence, model = select_intelligence(intelligence, provider, model, DEFAULT_INTELLIGENCE_MODELS)
    effort = reasoning_effort_for(model, reasoning_effort, DEFAULT_INTELLIGENCE_REASONING_EFFORT)
    intelligence.preflight()

    path_directories = [await asyncio.to_thread(command_directory)]
    skills = await asyncio.to_thread(skill_directories)
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise SmartToolCreatorError(
            code="directory-unusable",
            message=f"{root} cannot be made a directory for the tool: {error.strerror or error}.",
            remedy="Give a directory this user can create or write to, whose parents are directories.",
        ) from None
    build_id, folder = new_build_directory()
    pid = os.getpid()
    record = BuildRecord(
        build_id=build_id,
        request=request,
        directory=root,
        context=entries,
        resume=resume,
        agent_provider=provider,
        model=model,
        reasoning_effort=effort,
        timeout_seconds=timeout_seconds,
        pid=pid,
        pid_started=process_started(pid),
        detached=detached,
    )
    try:
        if resumed is not None:
            kept = build_directory(resumed.build_id) / SESSION
            if kept.is_dir():
                # Copied, so each build holds its whole session up to its end and the earlier one is never written to.
                await asyncio.to_thread(
                    shutil.copytree, kept, folder / SESSION, ignore=shutil.ignore_patterns("*.lock")
                )
        write_record(folder, record)
    except OSError as error:
        # A build that did not start leaves nothing behind for a list of builds to trip over.
        shutil.rmtree(folder, ignore_errors=True)
        raise SmartToolCreatorError(
            code="build-setup-failed",
            message=f"Build {build_id} could not be set up in {folder}: {error.strerror or error}.",
            remedy=f"Make {folder.parent}, and with --resume the earlier build's {SESSION} folder, readable and "
            "writable by this user, then start the build again.",
        ) from None
    if resumed is not None:
        prompt = _render(
            RESUME_PROMPT_PATH,
            request=request,
            context=entries,
            directory=str(root),
            moved=root != resumed.directory,
        )
    else:
        prompt = _render(
            PROMPT_PATH,
            request=request,
            context=entries,
            directory=str(root),
            workspace=workspace,
            agent_provider=provider,
        )
    agent_request = AgentRequest(
        initial_message=prompt,
        model=model,
        workspace=HostWorkspace(path=root),
        reasoning_effort=effort,
        timeout_seconds=None if timeout_seconds is None else timeout_seconds + AGENT_TIMEOUT_GRACE_SECONDS,
        resume=resumed.session_id if resumed is not None else None,
        skill_directories=skills,
        output_schema=None,
        path_directories=path_directories,
        session_directory=folder / SESSION,
    )
    return InProcessBuildRun(record, folder, intelligence, agent_request, next_command(build_id))


def _preflight(request: str, timeout_seconds: int | None) -> None:
    if not request:
        raise SmartToolCreatorError(
            code="missing-request",
            message="The build needs a request.",
            remedy="Say what the tool is for, or what to change in it, and pass what it should draw on in context.",
        )
    if shutil.which("uv") is None:
        raise SmartToolCreatorError(
            code="uv-not-installed",
            message="'uv' is not on PATH.",
            remedy="Install it from https://docs.astral.sh/uv/ and try again.",
        )
    if timeout_seconds is not None and timeout_seconds < 1:
        raise SmartToolCreatorError(
            code="invalid-timeout",
            message=f"The timeout is {timeout_seconds} seconds.",
            remedy="Give a timeout of 1 second or more, or leave it out for no limit.",
        )


def _resumed(build_id: str, agent_provider: AgentProvider | None) -> BuildRecord:
    """The earlier build whose session this one continues, once it is known that it can be."""
    resumed = load_record(build_id)
    new_build = _new_build_command(resumed.directory)
    if build_state(resumed) == "running":
        # Two processes driving one session would each send it turns the other does not know about.
        raise SmartToolCreatorError(
            code="build-running",
            message=f"Build {build_id} is still running, in process {resumed.pid}.",
            remedy=f"See what it is doing with `smart-tool-creator read-build-activity {build_id} --tail-events 3`, "
            f'steer it with `smart-tool-creator steer-build {build_id} "<message>"`, cancel it with '
            f"`smart-tool-creator cancel-build {build_id}`, or wait for it to end.",
        )
    if resumed.session_id is None:
        raise SmartToolCreatorError(
            code="build-not-resumable",
            message=f"Build {build_id} kept no agent session to continue; it ended {resumed.status}.",
            remedy=f"Start a new build on its tool, which reads what the tool holds: `{new_build}`.",
        )
    if agent_provider is not None and agent_provider != resumed.agent_provider:
        raise SmartToolCreatorError(
            code="resume-other-provider",
            message=f"Build {build_id}'s session ran on {resumed.agent_provider}, and {agent_provider} was asked for.",
            remedy=f"Continue it on {resumed.agent_provider} by leaving the agent provider out, or start a new build "
            f"on {agent_provider} without --resume, which reads the tool and loses only the conversation: "
            f"`{new_build} --agent-provider {agent_provider}`.",
        )
    if not resumable(resumed):
        where = (
            "among the sessions codex keeps on this machine"
            if resumed.agent_provider == "codex"
            else f"in {build_directory(build_id) / SESSION}, where {resumed.agent_provider} continues it from"
        )
        raise SmartToolCreatorError(
            code="session-not-here",
            message=f"Build {build_id}'s session {resumed.session_id} is not {where}, so it cannot be continued here.",
            remedy=f"Start a new build on its tool, which reads the tool and loses only the conversation: "
            f"`{new_build}`.",
        )
    return resumed


def _directory(directory: Path | None, resumed: BuildRecord | None) -> Path:
    """The directory the build works in: any directory, or one to make, but never a file.

    A resumed build goes on where the earlier one worked, whatever its session left there.
    """
    if directory is None and resumed is not None:
        return resumed.directory
    root = (Path.cwd() if directory is None else directory).resolve()
    if resumed is not None and root == resumed.directory:
        return root
    if root.exists() and not root.is_dir():
        raise SmartToolCreatorError(
            code="directory-is-a-file",
            message=f"{root} is a file, not a directory.",
            remedy="Give a directory: one to make or an empty one for a new tool, one holding files to build the "
            f"tool among them, or one holding a tool's {DESCRIPTOR} to extend it.",
        )
    return root


def _running_build(build_id: str) -> Path:
    record = load_record(build_id)
    state = build_state(record)
    if state == "crashed":
        raise _crashed(record)
    if state != "running":
        raise _not_running(build_id, state)
    return build_directory(build_id)


def _not_running(build_id: str, status: str) -> SmartToolCreatorError:
    return SmartToolCreatorError(
        code="build-not-running",
        message=f"Build {build_id} is not running; it ended {status}.",
        remedy=f"Continue its session with the message as the request: `{next_command(build_id)}`.",
    )


def _crashed(record: BuildRecord) -> SmartToolCreatorError:
    last = record.last_event.isoformat() if record.last_event is not None else "never"
    log = build_directory(record.build_id) / PROCESS_LOG
    read = f"Read {log} for why, then continue" if log.is_file() else "Continue"
    return SmartToolCreatorError(
        code="build-crashed",
        message=f"Build {record.build_id} is not running: process {record.pid} that ran it is gone; its last event "
        f"was at {last}.",
        remedy=f"{read} its session with the message as the request: `{next_command(record.build_id)}`.",
    )


def _process_gone(record: BuildRecord) -> bool:
    """Whether the process running the build is gone, so all it wrote is on disk."""
    if record.pid is None:
        return record.status != "running"
    return not alive(record.pid, record.pid_started)


async def _detach(request: DetachedBuildRequest) -> DetachedBuildRun:
    report = await asyncio.to_thread(_start_process, request)
    if "code" in report:
        raise SmartToolCreatorError(report["code"], report["message"], report["remedy"])
    build_id = report["build_id"]
    record = await asyncio.to_thread(load_record, build_id)
    folder = build_directory(build_id)
    output_message = _render(
        DETACHED_MESSAGE_PATH,
        build_id=build_id,
        directory=str(record.directory),
        build_directory=str(folder),
        process_log=str(folder / PROCESS_LOG),
        pid=record.pid,
    ).rstrip()
    return DetachedBuildRun(build_id, folder, output_message)


def _start_process(request: DetachedBuildRequest) -> dict[str, Any]:
    """Start the process a detached build runs in, and return what it reports once its agent runs or cannot."""
    process = detached_process(command=BACKGROUND_COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    # It only starts the build's own process and exits; waited on here so it leaves no zombie.
    threading.Thread(target=process.wait, daemon=True).start()
    assert process.stdin is not None
    assert process.stdout is not None
    with process.stdin:
        process.stdin.write(request.model_dump_json().encode("utf-8"))
    with process.stdout:
        line = process.stdout.readline()
    if not line:
        return {
            "code": "build-start-failed",
            "message": "The process that runs the build ended before its agent ran, without saying why.",
            "remedy": "Run the build without detach to see why.",
        }
    return json.loads(line)


def detached_process(
    command: list[str], stdin: int | IO[Any], stdout: int | IO[Any], environment: dict[str, str] | None = None
) -> subprocess.Popen[bytes]:
    """Start `command` apart from this process's console, session, and job, so ending them leaves it running."""
    if sys.platform != "win32":
        return _popen(command, stdin, stdout, environment, start_new_session=True)
    # A console of its own without a window, which the agent's processes share, so none of them opens one.
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        # Out of the caller's job as well, since a host may end everything in its job when it exits.
        return _popen(command, stdin, stdout, environment, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB)
    except PermissionError:
        # The job allows no breaking away. Hosts built on Node let the children of their children leave it anyway.
        return _popen(command, stdin, stdout, environment, creationflags=flags)


def _popen(
    command: list[str],
    stdin: int | IO[Any],
    stdout: int | IO[Any],
    environment: dict[str, str] | None,
    start_new_session: bool = False,
    creationflags: int = 0,
) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        command,
        stdin=stdin,
        stdout=stdout,
        stderr=subprocess.DEVNULL,
        env=environment,
        start_new_session=start_new_session,
        creationflags=creationflags,
    )


def _new_build_command(directory: Path) -> str:
    return (
        f'smart-tool-creator build-smart-tool "<what to change>" --directory {_quoted(str(directory))} '
        '--context "<what the tool\'s files do not hold>"'
    )


def _quoted(text: str) -> str:
    return f'"{text}"' if re.search(r"\s", text) else text


def _ending(status: BuildStatus, timeout_seconds: int | None) -> str:
    match status:
        case "done":
            return "is done"
        case "cancelled":
            return "was cancelled"
        case "timed-out":
            return f"timed out after {timeout_seconds} seconds"
        case _:
            return "failed"


def _duration(seconds: float) -> str:
    """Seconds as a person reads them: whole minutes from two minutes up."""
    if seconds >= 120:
        return f"{round(seconds / 60)} minutes"
    return f"{max(1, round(seconds))} seconds"


def _render(template: Path, **variables: object) -> str:
    return ENVIRONMENT.render(template.read_text(encoding="utf-8"), **variables)
