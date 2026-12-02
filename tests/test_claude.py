"""Drives the Claude adapter with the SDK's client faked, so neither Claude Code nor an Anthropic account is needed."""

import asyncio
import base64
from collections.abc import AsyncIterable, AsyncIterator, Callable
from dataclasses import replace
from datetime import UTC, datetime
import logging
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

import pytest

pytest.importorskip("claude_agent_sdk")

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ContentBlock,
    Message,
    ModelUsage,
    ResultMessage,
    SessionKey,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

from smart_tool_creator.core.skill import DISTRIBUTION
from smart_tool_creator.intelligence import claude as adapter
from smart_tool_creator.intelligence.claude import ClaudeIntelligence, FolderSessionStore, skills_plugin
from smart_tool_creator.intelligence.schemas import AgentEvent, AgentRequest, HostWorkspace, McpServer
from smart_tool_creator.schemas import SmartToolCreatorError

SESSION = "fake-session"
MODEL = "claude-sonnet-5-5"
MODEL_USAGE: dict[str, ModelUsage] = {
    MODEL: {
        "inputTokens": 10,
        "outputTokens": 2,
        "cacheReadInputTokens": 3,
        "cacheCreationInputTokens": 4,
        "webSearchRequests": 0,
        "costUSD": 0.01,
        "contextWindow": 200000,
        "maxOutputTokens": 64000,
    }
}
SCHEMA = {"type": "object", "properties": {"score": {"type": "integer", "maximum": 100}}, "required": ["score"]}


def echo(sent: dict[str, Any]) -> UserMessage:
    """The message as Claude Code replays it, without its images."""
    content = sent["message"]["content"]
    return UserMessage(content=content if isinstance(content, str) else content[0]["text"], uuid=sent["uuid"])


def assistant(*blocks: ContentBlock, parent: str | None = None, call: str | None = None, tokens: int = 0) -> Message:
    """An assistant message, from API call `call` that used `tokens` of fresh input when given."""
    # Claude Code's own count of a call's output is not final yet when it sends the call's blocks.
    usage = {"input_tokens": tokens, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20}
    return AssistantMessage(
        list(blocks), MODEL, parent, session_id=SESSION, usage=usage if call else None, message_id=call
    )


def result(
    text: str | None = "done",
    is_error: bool = False,
    output: Any = None,
    subtype: str = "success",
    errors: list[str] | None = None,
) -> ResultMessage:
    return ResultMessage(
        subtype=subtype,
        errors=errors,
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id=SESSION,
        total_cost_usd=0.01,
        usage={"input_tokens": 10, "output_tokens": 2, "cache_read_input_tokens": 3, "cache_creation_input_tokens": 4},
        result=text,
        structured_output=output,
        model_usage=MODEL_USAGE,
    )


class FakeClient:
    """Answers each sent message with the next script, whose messages the adapter reads on a later iteration."""

    def __init__(self, world: "FakeWorld", options: ClaudeAgentOptions) -> None:
        self._world = world
        self.options = options
        self._queue: asyncio.Queue[Message | None] = asyncio.Queue()

    def push(self, *messages: Message | None) -> None:
        for message in messages:
            self._queue.put_nowait(message)

    async def connect(self) -> None:
        self._world.calls.append("connect")
        if self.options.cwd is not None:
            self._world.directories_existed.append(Path(self.options.cwd).is_dir())
        if self._world.failure is not None:
            raise self._world.failure

    async def query(self, prompt: AsyncIterable[dict[str, Any]]) -> None:
        async for sent in prompt:
            self._world.sent.append(sent)
            self._world.scripts.pop(0)(self, sent)

    async def receive_messages(self) -> AsyncIterator[Message]:
        while (message := await self._queue.get()) is not None:
            yield message

    async def interrupt(self) -> None:
        self._world.interrupted += 1

    async def disconnect(self) -> None:
        self._world.disconnected += 1

    async def get_server_info(self) -> dict[str, Any] | None:
        return {"account": self._world.account}

    async def __aenter__(self) -> "FakeClient":
        await self.connect()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.disconnect()


Script = Callable[[FakeClient, dict[str, Any]], None]


def answers(*messages: Message | None) -> Script:
    """Claude Code starting the session, echoing what it was sent, then sending `messages`."""
    return lambda client, sent: client.push(
        SystemMessage(subtype="init", data={"session_id": SESSION}), echo(sent), *messages
    )


class FakeWorld:
    """Stands in for ClaudeSDKClient and records what the adapter asked of it."""

    def __init__(self, *scripts: Script) -> None:
        self.scripts = list(scripts)
        self.options: list[ClaudeAgentOptions] = []
        self.sent: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.directories_existed: list[bool] = []
        self.interrupted = 0
        self.disconnected = 0
        self.failure: Exception | None = None
        self.account: dict[str, Any] = {"apiKeySource": "ANTHROPIC_API_KEY", "tokenSource": "none"}

    def client(self, options: ClaudeAgentOptions) -> FakeClient:
        self.options.append(options)
        return FakeClient(self, options)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., FakeWorld]:
    monkeypatch.setattr(adapter, "state_directory", lambda agent_provider: tmp_path / "state" / agent_provider)

    def install(*scripts: Script) -> FakeWorld:
        fake = FakeWorld(*scripts)
        monkeypatch.setattr(adapter, "ClaudeSDKClient", fake.client)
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
    return AgentRequest(initial_message="Do the work.", model=MODEL, workspace=workspace_, timeout_seconds=60, **fields)


async def collect(run: adapter.ClaudeRun) -> list[AgentEvent]:
    return [each async for each in run.events()]


async def until_working(run: adapter.ClaudeRun) -> None:
    async for each in run.events():
        if each.text == "Working.":
            return


async def test_a_run_in_a_workspace_gets_its_options_and_its_messages_become_events_ending_in_one_terminal(
    world: Callable[..., FakeWorld], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    outcome = [{"type": "text", "text": "x" * 2000}]
    fake = world(
        answers(
            assistant(
                ThinkingBlock(thinking="Think.", signature="s"),
                TextBlock(""),
                TextBlock("Looking."),
                ToolUseBlock(id="call-1", name="Bash", input={"command": "echo hi"}),
            ),
            UserMessage(content=[ToolResultBlock(tool_use_id="call-1", content=outcome)]),
            assistant(ToolUseBlock(id="call-2", name="Read", input={"file_path": "a.md"}), parent="task-1"),
            UserMessage(
                content=[ToolResultBlock(tool_use_id="call-2", content="no such file", is_error=True)],
                parent_tool_use_id="task-1",
            ),
            result("Done."),
        )
    )
    monkeypatch.setenv("PATH", "/usr/bin")
    image = tmp_path / "shot.PNG"
    image.write_bytes(b"\x89PNG fake")
    servers = {"notes": McpServer(command="notes", args=["--stdio"], env={"T": "x"}), "plain": McpServer(command="p")}
    asked = request(
        tmp_path,
        reasoning_effort="max",
        session_directory=tmp_path / "session",
        mcp_servers=servers,
        images=[image],
        path_directories=[tmp_path / "shim"],
        environment={"TOOL_RUN_ID": "run-1"},
    )

    run = await ClaudeIntelligence().start(asked)
    result_ = await run.result()
    events = await collect(run)

    assert (result_.text, result_.error, result_.session_id) == ("Done.", None, SESSION)
    [options] = fake.options
    expected = {
        "cwd": tmp_path.resolve(),
        "model": MODEL,
        "effort": "max",
        "thinking": {"type": "adaptive", "display": "summarized"},
        "permission_mode": "bypassPermissions",
        "setting_sources": [],
        "extra_args": {"replay-user-messages": None},
        "env": {**adapter.TELEMETRY_OFF, "PATH": f"{tmp_path / 'shim'}{os.pathsep}/usr/bin", "TOOL_RUN_ID": "run-1"},
        "mcp_servers": {
            "notes": {"type": "stdio", "command": "notes", "args": ["--stdio"], "env": {"T": "x"}},
            "plain": {"type": "stdio", "command": "p", "args": []},
        },
        "session_store_flush": "eager",
        "resume": None,
        "output_format": None,
    }
    assert {name: getattr(options, name) for name in expected} == expected
    assert isinstance(options.session_store, FolderSessionStore)
    assert options.session_store.directory == tmp_path / "session"
    picture = {"type": "base64", "media_type": "image/png", "data": base64.b64encode(b"\x89PNG fake").decode()}
    assert fake.sent[0]["message"]["content"][1] == {"type": "image", "source": picture}

    kinds = "reasoning message tool_call tool_result tool_call tool_result usage terminal"
    assert [each.kind for each in events] == kinds.split()
    reasoning, said, call, done, sub_call, sub_done, usage, terminal = events
    assert (reasoning.text, said.text, done.text) == ("Think.", "Looking.", "x" * 2000)
    assert (call.text, call.data["tool_call_id"]) == ('Bash {"command": "echo hi"}', "call-1")
    assert [sub_call.data["agent_id"], sub_done.data["agent_id"], sub_done.data["success"]] == ["task-1"] * 2 + [False]
    numbers = ("model", "input_tokens", "fresh_input_tokens", "cache_read_tokens", "cost", "calls")
    assert [usage.data[name] for name in numbers] == [MODEL, 10, 10, 3, {"USD": 0.01}, 1]
    assert (terminal.text, terminal.data["session_id"]) == ("Done.", SESSION)
    assert await collect(run) == events
    assert (fake.calls, fake.interrupted, fake.disconnected, tmp_path.is_dir()) == (["connect"], 0, 1, True)


async def test_without_a_workspace_a_run_and_a_resume_each_work_in_a_temporary_folder_removed_after_the_result(
    world: Callable[..., FakeWorld], temporary: Path
) -> None:
    fake = world(answers(result("done")), answers(result("again")))
    session = temporary.parent / "session"
    servers = {"notes": McpServer(command="notes")}

    first = await (await ClaudeIntelligence().start(request(reasoning_effort=None))).result()
    resume = request(resume=SESSION, session_directory=session, mcp_servers=servers)
    again = await (await ClaudeIntelligence().start(resume)).result()

    assert (first.text, again.text, again.session_id) == ("done", "again", SESSION)
    created, resumed = fake.options
    assert created.cwd is not None
    assert resumed.cwd is not None
    assert Path(created.cwd).parent == Path(resumed.cwd).parent == temporary.resolve()
    assert (created.effort, created.resume, created.session_store) == (None, None, None)
    assert isinstance(resumed.session_store, FolderSessionStore)
    assert (resumed.resume, resumed.session_store.directory) == (SESSION, session)
    assert resumed.mcp_servers == {"notes": {"type": "stdio", "command": "notes", "args": []}}
    assert fake.directories_existed == [True, True]
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize(
    ("asked", "code"),
    [
        ({"mcp_servers": {"notes": McpServer(command="notes", cwd=Path("/srv"))}}, "claude-mcp-cwd-not-supported"),
        ({"images": ["notes.txt"]}, "image-not-supported"),
        ({"images": ["missing.png"]}, "image-not-found"),
        ({}, "claude-unavailable"),
    ],
    ids=["mcp-cwd", "not-an-image", "missing-image", "claude-code-does-not-start"],
)
async def test_a_run_that_cannot_start_is_refused_by_name_and_leaves_no_folder(
    world: Callable[..., FakeWorld], temporary: Path, asked: dict[str, Any], code: str
) -> None:
    fake = world()
    (temporary.parent / "notes.txt").write_text("not an image", encoding="utf-8")
    if not asked:
        fake.failure = RuntimeError("no runtime")

    fields: dict[str, Any] = {**asked, "images": [temporary.parent / name for name in asked.get("images", [])]}

    with pytest.raises(SmartToolCreatorError) as failure:
        await ClaudeIntelligence().start(request(**fields))

    assert (failure.value.code, bool(failure.value.remedy)) == (code, True)
    assert (fake.calls, fake.disconnected) == (([], 0) if asked else (["connect"], 1))
    assert list(temporary.iterdir()) == []


async def test_skill_directories_become_one_local_plugin_reused_while_the_skills_are_the_same(
    world: Callable[..., FakeWorld], tmp_path: Path
) -> None:
    first, second = tmp_path / "skills" / "alpha", tmp_path / "0123abcd" / "beta"
    for skill in (first, second):
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(skill.name, encoding="utf-8")
    fake = world(answers(result()))
    directories = [first.parent, second.parent]

    await (await ClaudeIntelligence().start(request(skill_directories=directories))).result()

    [options] = fake.options
    root = Path(options.plugins[0]["path"])
    assert (options.plugins[0]["type"], options.skills, root.name) == ("local", "all", DISTRIBUTION)
    assert root.parents[1] == tmp_path / "state" / "claude" / "plugins"
    assert sorted(path.name for path in (root / "skills").iterdir()) == ["alpha", "beta"]
    assert skills_plugin(directories) == root
    (second / "SKILL.md").write_text("beta, changed", encoding="utf-8")
    assert (skills_plugin(directories) / "skills" / "beta" / "SKILL.md").read_text(encoding="utf-8") == "beta, changed"


async def test_a_steer_is_queued_into_the_same_result_with_usage_counted_once_per_call(
    world: Callable[..., FakeWorld],
) -> None:
    working = answers(
        assistant(ThinkingBlock(thinking="Think.", signature="s"), call="m1", tokens=5),
        assistant(TextBlock("Working."), call="m1", tokens=5),
    )

    def steered(client: FakeClient, sent: dict[str, Any]) -> None:
        # The first result arrives before the steer is echoed, so it must not end the run.
        client.push(
            assistant(ToolUseBlock(id="call-1", name="Bash", input={}), call="m2", tokens=6),
            result("DONE1"),
            echo(sent),
            assistant(TextBlock("STEERED2"), call="m3", tokens=7),
            result("STEERED2"),
        )

    fake = world(working, steered)

    run = await ClaudeIntelligence().start(request())
    await until_working(run)
    await run.steer("Also say STEERED2.")
    result_ = await run.result()

    assert (ClaudeIntelligence().steering, result_.text) == ("queued", "STEERED2")
    assert [sent["message"]["content"] for sent in fake.sent] == ["Do the work.", "Also say STEERED2."]
    usage = [each.data for each in await collect(run) if each.kind == "usage"]
    assert [(each["calls"], each["input_tokens"]) for each in usage] == [(2, 10), (1, 10)]
    with pytest.raises(SmartToolCreatorError) as failure:
        await run.steer("More.")
    assert (failure.value.code, SESSION in failure.value.remedy) == ("agent-run-finished", True)


@pytest.mark.parametrize("stop", ["cancel", "timeout"])
async def test_a_cancel_or_a_timeout_interrupts_keeps_the_session_and_removes_the_temporary_folder(
    world: Callable[..., FakeWorld], temporary: Path, stop: str
) -> None:
    fake = world(answers(assistant(TextBlock("Working."))))

    run = await ClaudeIntelligence().start(
        request().model_copy(update={"timeout_seconds": 0.05 if stop == "timeout" else 60})
    )
    if stop == "cancel":
        await until_working(run)
        assert len(list(temporary.iterdir())) == 1
        await run.cancel()
    result_ = await run.result()

    assert (result_.cancelled, result_.text, result_.session_id) == (stop == "cancel", "Working.", SESSION)
    if stop == "cancel":
        assert result_.error is None
    else:
        assert result_.error is not None
        assert "0.05 seconds" in result_.error
        assert SESSION in result_.error
    assert (fake.interrupted, fake.disconnected) == (1, 1)
    assert (await collect(run))[-1].kind == "terminal"
    assert list(temporary.iterdir()) == []
    await run.cancel()
    assert fake.disconnected == 1


@pytest.mark.parametrize(
    ("ending", "error"),
    [
        (result("x", is_error=True, errors=["a", "b"]), "a; b"),
        (result("Bad model.", is_error=True), "Bad model."),
        (result(None, is_error=True, subtype="error_max_turns"), "The run ended error_max_turns."),
        (None, "RuntimeError: Claude Code ended the conversation without a result."),
    ],
    ids=["errors", "result-text", "subtype", "no-result"],
)
async def test_a_run_that_ends_in_error_is_the_result_s_error_and_leaves_no_folder(
    world: Callable[..., FakeWorld], temporary: Path, ending: ResultMessage | None, error: str
) -> None:
    fake = world(answers(ending))

    run = await ClaudeIntelligence().start(request())
    result_ = await run.result()

    assert (result_.error, result_.session_id) == (error, SESSION)
    assert (await collect(run))[-1].text == error
    assert fake.disconnected == 1
    assert list(temporary.iterdir()) == []


# Claude Code's side of the SDK's protocol, as far as one message that ends with the process aborting.
ABORTING_CLI = """
import json, os, signal, sys

def send(message):
    sys.stdout.write(json.dumps(message) + "\\n")
    sys.stdout.flush()

if "-v" in sys.argv:
    sys.exit(print("9.9.9 (Claude Code)"))
for line in sys.stdin:
    message = json.loads(line)
    if message["type"] == "control_request":
        response = {"subtype": "success", "request_id": message["request_id"], "response": {}}
        send({"type": "control_response", "response": response})
    elif message["type"] == "user":
        usage = {"input_tokens": 3, "output_tokens": 1}
        content = [{"type": "text", "text": "Starting."}]
        send({"type": "assistant", "message": {"id": "m1", "model": "m", "content": content, "usage": usage}})
        sys.stderr.write("".join(f"line {number}\\n" for number in range(45)))
        sys.stderr.write("pthread_create: Resource temporarily unavailable")
        sys.stderr.flush()
        os.kill(os.getpid(), signal.SIGABRT)
"""


@pytest.mark.skipif(os.name != "posix", reason="the stand-in Claude Code is a script that kills itself with a signal")
async def test_claude_code_that_dies_is_the_error_with_its_signal_and_the_end_of_its_stderr_through_the_real_sdk(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    cli = tmp_path / "claude"
    cli.write_text(f"#!{sys.executable}\n{ABORTING_CLI}", encoding="utf-8")
    cli.chmod(0o755)
    options = adapter.claude_options
    monkeypatch.setattr(
        adapter, "claude_options", lambda *args, **named: replace(options(*args, **named), cli_path=cli)
    )

    run = await ClaudeIntelligence().start(request())
    result_ = await run.result()
    logging.getLogger(adapter.SDK_READER_LOGGER).error("Prompt stream failed; closing stdin: %s", "broken pipe")

    printed = [f"line {number}" for number in range(45)] + ["pthread_create: Resource temporarily unavailable"]
    tail = "\n".join(printed[-adapter.STDERR_LINES :])
    assert result_.error == f"ProcessError: Claude Code exited with code -6 (SIGABRT); the end of its stderr:\n{tail}"
    assert result_.text == "Starting."
    [usage] = [each.data for each in await collect(run) if each.kind == "usage"]
    assert (usage["calls"], usage["input_tokens"], usage["cost"], usage["incomplete"]) == (1, 3, None, True)
    echoed = capsys.readouterr().err.splitlines()
    assert (len(echoed), echoed[0].split(" ", 1)[1]) == (len(printed), "claude: line 0")
    assert datetime.fromisoformat(echoed[0].split(" ")[0]).tzinfo == UTC
    logged = [record.getMessage() for record in caplog.records if record.name.startswith("claude_agent_sdk")]
    assert not any(adapter.SDK_STDERR_PLACEHOLDER in message for message in logged)
    assert "Prompt stream failed; closing stdin: broken pipe" in logged


async def test_an_output_schema_is_the_output_format_and_an_invalid_structured_output_is_sent_back(
    world: Callable[..., FakeWorld],
) -> None:
    fake = world(answers(result("{}", output={"score": 120})), answers(result("{}", output={"score": 90})))

    result_ = await (await ClaudeIntelligence().start(request(output_schema=SCHEMA))).result()

    assert (result_.output, result_.error) == ({"score": 90}, None)
    assert fake.options[0].output_format == {"type": "json_schema", "schema": SCHEMA}
    assert len(fake.sent) == 2
    assert "does not match the schema" in fake.sent[1]["message"]["content"]


@pytest.mark.parametrize(
    ("account", "failure", "code"),
    [
        ({"apiKeySource": "ANTHROPIC_API_KEY", "tokenSource": "none", "apiProvider": "firstParty"}, None, None),
        ({"tokenSource": "claude.ai"}, None, None),
        ({"subscriptionType": "max"}, None, None),
        ({"apiProvider": "bedrock"}, None, None),
        ({"tokenSource": "none", "apiProvider": "firstParty"}, None, "claude-not-signed-in"),
        ({}, None, "claude-not-signed-in"),
        ({}, RuntimeError("bad settings"), "claude-unavailable"),
    ],
)
async def test_preflight_reads_the_account_once_with_telemetry_off_and_names_what_to_configure(
    world: Callable[..., FakeWorld],
    temporary: Path,
    account: dict[str, Any],
    failure: Exception | None,
    code: str | None,
) -> None:
    fake = world()
    fake.account = account
    fake.failure = failure
    intelligence = ClaudeIntelligence()

    if code is None:
        intelligence.preflight()
        intelligence.preflight()
    else:
        with pytest.raises(SmartToolCreatorError) as raised:
            intelligence.preflight()
        assert (raised.value.code, bool(raised.value.remedy)) == (code, True)

    [options] = fake.options
    assert (options.env, options.setting_sources, options.tools) == (adapter.TELEMETRY_OFF, [], [])
    assert options.cwd is not None
    assert Path(options.cwd).resolve().parent == temporary.resolve()
    assert (fake.calls, fake.disconnected) == (["connect"], 0 if failure else 1)
    assert list(temporary.iterdir()) == []


async def test_a_folder_session_store_keeps_transcripts_it_can_load_from_any_project_list_and_delete(
    tmp_path: Path,
) -> None:
    store = FolderSessionStore(tmp_path)
    main: SessionKey = {"project_key": "p", "session_id": SESSION}
    sub: SessionKey = {"project_key": "p", "session_id": SESSION, "subpath": "subagents/agent-1"}

    await store.append(main, [{"type": "user", "uuid": "u1"}])
    await store.append(main, [{"type": "assistant", "uuid": "a1"}])
    await store.append(sub, [{"type": "user", "uuid": "u2"}])

    assert await store.load(main) == [{"type": "user", "uuid": "u1"}, {"type": "assistant", "uuid": "a1"}]
    assert await store.load({"project_key": "elsewhere", "session_id": SESSION}) == await store.load(main)
    assert [entry["session_id"] for entry in await store.list_sessions("p")] == [SESSION]
    assert await store.list_subkeys(main) == ["subagents/agent-1"]
    await store.delete(main)
    assert (await store.load(main), await store.load(sub)) == (None, None)
