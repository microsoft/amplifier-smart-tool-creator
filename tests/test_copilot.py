"""Drives the Copilot adapter with the SDK's client faked, so neither gh nor a Copilot subscription is needed."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any
from uuid import uuid4

import pytest

pytest.importorskip("copilot")

from copilot import (
    Model,
    ModelCapabilities,
    ModelCapabilitiesLimits,
    ModelCapabilitiesSupports,
    PermissionHandler,
    Tool,
    ToolInvocation,
)
from copilot.session_events import (
    AssistantMessageData,
    AssistantReasoningData,
    AssistantUsageCopilotUsage,
    AssistantUsageData,
    SessionErrorData,
    SessionEvent,
    SessionEventData,
    SessionEventType,
    SessionIdleData,
    ToolExecutionCompleteData,
    ToolExecutionCompleteError,
    ToolExecutionCompleteResult,
    ToolExecutionStartData,
)

from smart_tool_creator.intelligence import copilot as adapter
from smart_tool_creator.intelligence.copilot import CopilotIntelligence
from smart_tool_creator.intelligence.schemas import AgentEvent, AgentRequest, HostWorkspace, McpServer
from smart_tool_creator.schemas import SmartToolCreatorError

SESSION = "fake-session"
SCHEMA = {"type": "object", "properties": {"score": {"type": "integer", "maximum": 100}}, "required": ["score"]}


def model_info(model_id: str, efforts: list[str] | None, vision: bool = True) -> Model:
    supports = ModelCapabilitiesSupports(vision=vision, reasoning_effort=efforts is not None)
    capabilities = ModelCapabilities(supports=supports, limits=ModelCapabilitiesLimits())
    return Model(id=model_id, name=model_id, capabilities=capabilities, supported_reasoning_efforts=efforts)


MODELS = [model_info("gpt-6.1-sol", ["none", "low", "medium", "high", "xhigh", "max"]), model_info("auto", None, False)]


def event(data: SessionEventData, agent_id: str | None = None) -> SessionEvent:
    kinds: dict[type, SessionEventType] = {
        AssistantMessageData: SessionEventType.ASSISTANT_MESSAGE,
        AssistantReasoningData: SessionEventType.ASSISTANT_REASONING,
        AssistantUsageData: SessionEventType.ASSISTANT_USAGE,
        SessionErrorData: SessionEventType.SESSION_ERROR,
        SessionIdleData: SessionEventType.SESSION_IDLE,
        ToolExecutionCompleteData: SessionEventType.TOOL_EXECUTION_COMPLETE,
        ToolExecutionStartData: SessionEventType.TOOL_EXECUTION_START,
    }
    made = SessionEvent(data=data, id=uuid4(), timestamp=datetime.now(UTC), type=kinds[type(data)])
    made.agent_id = agent_id
    return made


def message(text: str, call: str | None = None, chunk: int | None = None, agent_id: str | None = None) -> SessionEvent:
    return event(AssistantMessageData(content=text, message_id="m", api_call_id=call, chunk_index=chunk), agent_id)


def idle() -> SessionEvent:
    return event(SessionIdleData())


class FakeSession:
    """Answers each send with the next script, whose events reach the adapter on a later loop iteration."""

    def __init__(self, world: "FakeWorld", options: dict[str, Any], session_id: str) -> None:
        self.session_id = session_id
        self._world = world
        self.options = options
        # What the agent does when a steering message lands in its turn.
        self.after_steer: list[SessionEvent] = []

    def emit(self, *events: SessionEvent) -> None:
        for each in events:
            asyncio.get_running_loop().call_soon(self.options["events"]["on_event"], each)

    async def send(self, prompt: str, attachments: list[Any] | None = None, mode: str | None = None) -> str:
        self._world.sends.append((prompt, mode))
        if mode == "immediate":
            if self._world.steer_failure is not None:
                raise self._world.steer_failure
            self.emit(*self.after_steer)
            return "message-id"
        self._world.attachments.append(attachments)
        self._world.scripts.pop(0)(self)
        return "message-id"

    async def abort(self) -> None:
        self._world.aborted += 1
        self.emit(event(SessionIdleData(aborted=True)))


Script = Callable[[FakeSession], None]


def answers(text: str) -> Script:
    return lambda session: session.emit(message(text), idle())


def submits(arguments: dict[str, Any] | None, text: str = "") -> Script:
    """Calls the submit tool when given arguments, then ends the turn, the way a terminal tool does."""

    def script(session: FakeSession) -> None:
        if arguments is not None:
            tool: Tool = session.options["tools"]["definitions"][0]
            assert tool.handler is not None
            tool.handler(ToolInvocation(tool_name=tool.name, arguments=arguments))
        session.emit(*([message(text)] if text else []), idle())

    return script


def keeps_working(session: FakeSession) -> None:
    session.emit(message("Working."))


class FakeWorld:
    """Stands in for CopilotClient and records what the adapter asked of it."""

    def __init__(self, *scripts: Script) -> None:
        self.scripts = list(scripts)
        self.options: list[dict[str, Any]] = []
        self.sends: list[tuple[str, str | None]] = []
        self.attachments: list[list[Any] | None] = []
        self.calls: list[str] = []
        self.resumed: list[str] = []
        self.aborted = 0
        self.stopped = 0
        self.start_failure: Exception | None = None
        self.failure: Exception | None = None
        self.steer_failure: Exception | None = None
        self.environments: list[dict[str, str] | None] = []
        self.runtime_directories: list[str | None] = []
        self.directories_existed: list[bool] = []

    def client(self, mode: str, runtime: Any, github: dict[str, Any]) -> Any:
        world = self
        assert (mode, github, runtime.path) == ("coding-agent", {"token": "token"}, None)
        self.environments.append(runtime.env)
        self.runtime_directories.append(runtime.working_directory)

        class Client:
            async def start(self) -> None:
                world.calls.append("start")
                if world.start_failure is not None:
                    raise world.start_failure

            async def stop(self) -> None:
                world.stopped += 1

            async def list_models(self) -> list[Model]:
                world.calls.append("list_models")
                return MODELS

            async def create_session(self, **options: Any) -> FakeSession:
                world.calls.append("create_session")
                if world.failure is not None:
                    raise world.failure
                return world.opened(options, SESSION)

            async def resume_session(self, session_id: str, **options: Any) -> FakeSession:
                world.calls.append("resume_session")
                world.resumed.append(session_id)
                return world.opened(options, session_id)

        return Client()

    def opened(self, options: dict[str, Any], session_id: str) -> FakeSession:
        self.options.append(options)
        self.directories_existed.append(Path(options["working_directory"]).is_dir())
        return FakeSession(self, options, session_id)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeWorld]:
    def install(*scripts: Script) -> FakeWorld:
        fake = FakeWorld(*scripts)
        monkeypatch.setattr(adapter, "CopilotClient", fake.client)
        monkeypatch.setattr(CopilotIntelligence, "_github_token", lambda self: "token")
        return fake

    return install


@pytest.fixture
def temporary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Where a run without a workspace makes its folder, with the caller working somewhere else."""
    (tmp_path / "temporary").mkdir()
    (tmp_path / "caller").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temporary"))
    monkeypatch.chdir(tmp_path / "caller")
    return tmp_path / "temporary"


def request(workspace: Path | None = None, **fields: Any) -> AgentRequest:
    workspace_ = HostWorkspace(path=workspace) if workspace is not None else None
    model = fields.pop("model", "gpt-6.1-sol")
    return AgentRequest(initial_message="Do the work.", model=model, workspace=workspace_, timeout_seconds=60, **fields)


async def collect(run: adapter.CopilotRun) -> list[AgentEvent]:
    return [each async for each in run.events()]


async def test_a_run_in_a_workspace_gets_its_session_options_and_its_sdk_events_become_events_ending_in_one_terminal(
    world: Callable[..., FakeWorld], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    long = "y" * 3000
    used = AssistantUsageData(
        model="gpt-6.1-sol",
        input_tokens=10,
        output_tokens=2,
        cache_read_tokens=6,
        cache_write_tokens=1,
        cost=1.0,
        copilot_usage=AssistantUsageCopilotUsage(total_nano_aiu=1500.0),
    )
    fake = world(
        lambda session: session.emit(
            event(AssistantReasoningData(content="Think.", reasoning_id="r1")),
            event(AssistantReasoningData(content=" ", reasoning_id="r2")),
            event(ToolExecutionStartData(tool_call_id="1", tool_name="view", arguments={"path": "z" * 1000})),
            event(
                ToolExecutionCompleteData(
                    success=True,
                    tool_call_id="1",
                    result=ToolExecutionCompleteResult(content=long, detailed_content=long + "!"),
                )
            ),
            event(
                ToolExecutionCompleteData(
                    success=False, tool_call_id="2", error=ToolExecutionCompleteError(message="no such file")
                )
            ),
            event(used),
            message("Let me look.", call="call-1"),
            message("A subagent's answer.", agent_id="explore"),
            message("# Report", call="call-2", chunk=0),
            message("Go: pass", call="call-2", chunk=1),
            idle(),
        )
    )
    monkeypatch.setenv("PATH", "/usr/bin")
    servers = {
        "notes": McpServer(command="notes", args=["--stdio"], env={"T": "x"}, cwd=tmp_path),
        "plain": McpServer(command="p"),
    }
    asked = request(
        tmp_path,
        reasoning_effort="max",
        skill_directories=[tmp_path / "skills"],
        mcp_servers=servers,
        path_directories=[tmp_path / "shim"],
        environment={"TOOL_RUN_ID": "run-1"},
    )

    run = await CopilotIntelligence().start(asked)
    known_once_started = run.session_id
    result = await run.result()
    events = await collect(run)

    assert (known_once_started, result.session_id, result.error) == (SESSION, SESSION, None)
    assert result.text == "# Report\n\nGo: pass"
    [options] = fake.options
    expected = {
        "model": "gpt-6.1-sol",
        "inference": {"reasoning_effort": "max"},
        "working_directory": str(tmp_path.resolve()),
        "permissions": {"on_request": PermissionHandler.approve_all},
        "instructions": {"skip_custom_instructions": True},
        "github": {"telemetry_enabled": False},
        "skills": {"directories": [str(tmp_path / "skills")]},
        "mcp": {
            "servers": {
                "notes": {
                    "type": "stdio",
                    "command": "notes",
                    "args": ["--stdio"],
                    "env": {"T": "x"},
                    "working_directory": str(tmp_path.resolve()),
                    "tools": ["*"],
                },
                "plain": {"type": "stdio", "command": "p", "args": [], "tools": ["*"]},
            }
        },
    }
    assert {name: options.get(name) for name in expected} == expected
    assert ("tools" in options, "experiments" in options) == (False, False)
    assert fake.runtime_directories == [str(tmp_path.resolve())]
    [environment] = fake.environments
    assert environment is not None
    assert (environment["PATH"], environment["TOOL_RUN_ID"]) == (f"{tmp_path / 'shim'}{os.pathsep}/usr/bin", "run-1")
    assert (fake.calls, fake.stopped, tmp_path.is_dir()) == (["start", "list_models", "create_session"], 1, True)

    kinds = "reasoning tool_call tool_result tool_result usage message message message message terminal"
    assert [each.kind for each in events] == kinds.split()
    reasoning, call, outcome, failure, usage, *_, terminal = events
    assert (reasoning.text, reasoning.data) == ("Think.", {"reasoning_id": "r1"})
    assert (call.text, call.data["arguments"]) == ('view {"path": "' + "z" * 1000 + '"}', {"path": "z" * 1000})
    assert (outcome.text, outcome.data["result"], outcome.data["detailed_result"]) == (long, long, long + "!")
    assert (failure.text, failure.data["error"], failure.data["success"]) == ("no such file", "no such file", False)
    assert (usage.data["fresh_input_tokens"], usage.data["cost"], usage.data["billing"]) == (3, 1.0, {"AIU": 1.5e-6})
    assert events[6].data == {"agent_id": "explore"}
    assert (terminal.text, terminal.data["session_id"]) == ("# Report\n\nGo: pass", SESSION)
    assert all(each.time.tzinfo is not None for each in events)
    assert await collect(run) == events


async def test_without_a_workspace_a_run_and_a_resume_each_work_in_a_temporary_folder_removed_after_the_result(
    world: Callable[..., FakeWorld], temporary: Path
) -> None:
    fake = world(answers("one"), answers("two"))
    servers = {"notes": McpServer(command="notes")}

    first = await (await CopilotIntelligence().start(request(session_directory=temporary.parent / "session"))).result()
    resume = request(
        resume=SESSION,
        session_directory=temporary.parent / "again",
        mcp_servers=servers,
        model="auto",
        reasoning_effort=None,
    )
    again = await (await CopilotIntelligence().start(resume)).result()

    assert (first.text, again.text, again.session_id, fake.resumed) == ("one", "two", SESSION, [SESSION])
    created, resumed = fake.options
    assert Path(created["working_directory"]).parent == Path(resumed["working_directory"]).parent == temporary.resolve()
    assert fake.runtime_directories == [created["working_directory"], resumed["working_directory"]]
    assert fake.environments == [None, None]
    assert (created["config_directory"], created["inference"]) == (
        str(temporary.parent / "session"),
        {"reasoning_effort": "high"},
    )
    assert (resumed["config_directory"], resumed["model"]) == (str(temporary.parent / "again"), "auto")
    assert "inference" not in resumed
    assert resumed["mcp"] == {"servers": {"notes": {"type": "stdio", "command": "notes", "args": [], "tools": ["*"]}}}
    assert fake.calls == ["start", "list_models", "create_session", "start", "list_models", "resume_session"]
    assert fake.directories_existed == [True, True]
    assert list(temporary.iterdir()) == []


async def test_a_copilot_fusion_tier_runs_on_auto_with_its_tier_and_feature_flags_and_is_shown_images(
    world: Callable[..., FakeWorld], tmp_path: Path
) -> None:
    fake = world(answers("done"))
    image = tmp_path / "shot.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")

    result = await (
        await CopilotIntelligence().start(request(images=[image], model="hydrafusion-max", reasoning_effort=None))
    ).result()

    [created] = fake.options
    assert (created["model"], created["github"]["capi"], created["experiments"]) == (
        "auto",
        {"auto_tier": "hydrafusion-max"},
        {"flags": {"DYNAMIC_AUTO_TIERS": True, "HYDRAFUSION_PLAN_V2": True}},
    )
    assert "inference" not in created
    assert (fake.calls, result.error) == (["start", "list_models", "create_session"], None)


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"model": "gemini-4-argon"}, "model-not-available"),
        ({"reasoning_effort": "none"}, "bad-reasoning-effort"),
        ({"model": "auto", "reasoning_effort": "low"}, "bad-reasoning-effort"),
        ({"model": "balance", "reasoning_effort": "low"}, "bad-reasoning-effort"),
        ({"model": "auto", "images": ["shot.png"]}, "model-without-vision"),
        ({"start_failure": FileNotFoundError("copilot")}, "copilot-unavailable"),
    ],
)
async def test_a_run_its_client_cannot_start_as_asked_is_refused_before_a_session_and_leaves_no_folder(
    world: Callable[..., FakeWorld], temporary: Path, fields: dict[str, Any], code: str
) -> None:
    fake = world()
    fake.start_failure = fields.pop("start_failure", None)
    (temporary.parent / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    images = [temporary.parent / image for image in fields.pop("images", [])]

    with pytest.raises(SmartToolCreatorError) as failure:
        # A copy, since a reasoning effort the runtime refuses may be one the request's own type refuses too.
        await CopilotIntelligence().start(
            request(images=images).model_copy(update={"reasoning_effort": None, **fields})
        )

    assert (failure.value.code, bool(failure.value.remedy)) == (code, True)
    assert fake.calls == (["start"] if fake.start_failure else ["start", "list_models"])
    assert fake.stopped == 1
    assert list(temporary.iterdir()) == []


def fails(session: FakeSession) -> None:
    raise RuntimeError("connection lost")


@pytest.mark.parametrize(
    ("scripts", "failure", "error", "text"),
    [
        ([], RuntimeError("model not available"), "RuntimeError: model not available", ""),
        (
            [submits(None, text="Looked at the page."), fails],
            None,
            "RuntimeError: connection lost",
            "Looked at the page.",
        ),
        (
            [lambda session: session.emit(event(SessionErrorData(error_type="quota", message="Out.")))],
            None,
            "quota: Out.",
            "",
        ),
    ],
    ids=["session-does-not-open", "sdk-fails-mid-run", "session-error"],
)
async def test_a_failure_during_the_run_is_the_result_s_error_with_the_agent_s_last_message(
    world: Callable[..., FakeWorld],
    temporary: Path,
    scripts: list[Script],
    failure: Exception | None,
    error: str,
    text: str,
) -> None:
    fake = world(*scripts)
    fake.failure = failure

    run = await CopilotIntelligence().start(request(output_schema=SCHEMA))
    result = await run.result()

    assert (result.error, result.text, result.cancelled, fake.stopped) == (error, text, False, 1)
    assert (await collect(run))[-1].kind == "terminal"
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize("delivered", [True, False])
async def test_a_steer_lands_mid_turn_or_names_how_to_go_on(world: Callable[..., FakeWorld], delivered: bool) -> None:
    def script(session: FakeSession) -> None:
        keeps_working(session)
        session.after_steer = [message("done KIWI"), idle()]

    fake = world(script)
    fake.steer_failure = None if delivered else RuntimeError("connection lost")

    run = await CopilotIntelligence().start(request())
    if not delivered:
        with pytest.raises(SmartToolCreatorError) as failure:
            await run.steer("End with KIWI.")
        await run.cancel()
        assert (failure.value.code, "connection lost" in failure.value.message) == ("agent-steer-failed", True)
        return
    await run.steer("End with KIWI.")
    result = await run.result()

    assert fake.sends == [("Do the work.", None), ("End with KIWI.", "immediate")]
    assert (CopilotIntelligence().steering, result.text) == ("mid-turn", "done KIWI")
    with pytest.raises(SmartToolCreatorError) as finished:
        await run.steer("Too late.")
    assert (finished.value.code, SESSION in finished.value.remedy) == ("agent-run-finished", True)


@pytest.mark.parametrize("stop", ["cancel", "timeout"])
async def test_a_cancel_or_a_timeout_aborts_and_drains_keeps_the_session_and_removes_the_temporary_folder(
    world: Callable[..., FakeWorld], temporary: Path, stop: str
) -> None:
    fake = world(keeps_working)

    run = await CopilotIntelligence().start(
        request().model_copy(update={"timeout_seconds": 0.05 if stop == "timeout" else 60})
    )
    if stop == "cancel":
        assert len(list(temporary.iterdir())) == 1
        await run.cancel()
    result = await run.result()

    assert (result.cancelled, result.text, result.session_id) == (stop == "cancel", "Working.", SESSION)
    assert (fake.aborted, fake.stopped) == (1, 1)
    if stop == "cancel":
        assert result.error is None
    else:
        assert result.error is not None
        assert "0.05 seconds" in result.error
        assert SESSION in result.error
    assert (await collect(run))[-1].kind == "terminal"
    assert list(temporary.iterdir()) == []


async def test_an_output_schema_adds_a_terminal_submit_tool_and_an_invalid_submission_is_sent_back(
    world: Callable[..., FakeWorld], tmp_path: Path
) -> None:
    image = tmp_path / "shot.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    fake = world(submits({"score": 120}, text="Graded."), submits({"score": 90}))

    result = await (await CopilotIntelligence().start(request(images=[image], output_schema=SCHEMA))).result()

    assert (result.output, result.text, result.error) == ({"score": 90}, "Graded.", None)
    [tool] = fake.options[0]["tools"]["definitions"]
    assert (tool.name, tool.parameters, tool.is_terminal, tool.skip_permission) == ("submit", SCHEMA, True, True)
    assert "does not match the schema" in fake.sends[1][0]
    assert fake.attachments == [[{"type": "file", "path": str(image), "displayName": "shot.png"}], None]


@pytest.mark.parametrize(
    ("gh", "signed_in", "code"),
    [(None, True, "gh-not-installed"), ("/usr/bin/gh", False, "gh-not-signed-in"), ("/usr/bin/gh", True, None)],
)
def test_preflight_mints_the_token_once_through_the_github_cli_and_names_what_is_missing(
    monkeypatch: pytest.MonkeyPatch, gh: str | None, signed_in: bool, code: str | None
) -> None:
    minted: list[list[str]] = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        minted.append(command)
        if signed_in:
            return subprocess.CompletedProcess(command, 0, "gho_token\n", "")
        return subprocess.CompletedProcess(command, 1, "", "You are not logged into any GitHub hosts.")

    monkeypatch.setattr(adapter.shutil, "which", lambda command: gh)
    monkeypatch.setattr(adapter.subprocess, "run", run)
    intelligence = CopilotIntelligence()

    if code is None:
        intelligence.preflight()
        intelligence.preflight()
        assert minted == [["gh", "auth", "token"]]
        return
    with pytest.raises(SmartToolCreatorError) as failure:
        intelligence.preflight()
    assert (failure.value.code, "gh" in failure.value.remedy) == (code, True)
