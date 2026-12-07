"""Drives a build with a fake intelligence, through its run and through the files other processes leave for it."""

import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
from typing import Any

import pytest
from test_agent_provider import (
    SESSION,
    FakeIntelligence,
    FakeRun,
    Script,
    only_installed,
    waits_for_steering,
    works_forever,
)
import yaml

from smart_tool_creator.capabilities.build_smart_tool import capability
from smart_tool_creator.capabilities.build_smart_tool.capability import BuildRun
from smart_tool_creator.capabilities.build_smart_tool.record import process_started, read_events, write_steering
from smart_tool_creator.cli import main
from smart_tool_creator.core.skill import skill, skill_directory
from smart_tool_creator.intelligence import interface
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult
from smart_tool_creator.lib import build_smart_tool, read_build, version
from smart_tool_creator.schemas import (
    AGENT_PROVIDERS,
    DEFAULT_INTELLIGENCE_MODELS,
    AgentProvider,
    BuildEvent,
    BuildRecord,
    SmartToolCreatorError,
)

REQUEST = "Draft blameless postmortems from an incident's chat transcript and alert timeline"
REPORT = "Built incident-postmortem.\n\nNot written down in the tool:\n- the template comes from the wiki"
AGENT_SKILLS = ("researching-a-domain", "designing-a-smart-tool", "building-capabilities")


def build_a_tool(run: FakeRun) -> None:
    assert run.request.workspace is not None
    (run.request.workspace.path / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")


async def reports(run: FakeRun) -> AgentResult:
    build_a_tool(run)
    run.emit("message", "Reading the context.")
    run.emit("reasoning", "The template is the shape of the output.", {"reasoning_id": "r1"})
    run.emit("tool_call", "bash ls", {"tool_call_id": "call-1", "tool_name": "bash", "arguments": {"command": "ls"}})
    run.emit("tool_result", "notes.md", {"tool_call_id": "call-1", "success": True, "result": "notes.md"})
    run.emit("usage", "", {"output_tokens": 10})
    return AgentResult(text=REPORT, session_id=SESSION)


async def fails(run: FakeRun) -> AgentResult:
    return AgentResult(error="SessionError: model unavailable", text="Halfway through the design.", session_id=SESSION)


async def reports_without_a_tool(run: FakeRun) -> AgentResult:
    return AgentResult(text="Stopped: the wiki holding the template is unreachable.", session_id=SESSION)


async def says_nothing(run: FakeRun) -> AgentResult:
    return AgentResult(text="  ", session_id=SESSION)


async def interrupted(run: FakeRun) -> AgentResult:
    run.emit("message", "Working.")
    signal.raise_signal(signal.SIGINT)
    await asyncio.Event().wait()
    raise AssertionError("unreachable")


class SessionlessRun(FakeRun):
    @property
    def session_id(self) -> str | None:
        return None


class KeepsNoSession(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        run = SessionlessRun(request, self._script)
        self.runs.append(run)
        return run


class CannotStart(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        raise SmartToolCreatorError("model-not-available", f"{request.model} is not available.", "Pick another.")


class NotSignedIn(FakeIntelligence):
    def preflight(self) -> None:
        raise SmartToolCreatorError("gh-not-signed-in", "The GitHub CLI is not signed in.", "Run `gh auth login`.")


@pytest.fixture(autouse=True)
def quick_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(capability, "POLL_SECONDS", 0.01)


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    """A directory holding a smart tool to extend."""
    root = tmp_path / "incident-postmortem"
    root.mkdir()
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    (root / "README.md").write_text("# incident-postmortem\n", encoding="utf-8")
    return root


async def collect(run: BuildRun) -> list[BuildEvent]:
    return [event async for event in run.events()]


async def until(run: BuildRun, text: str) -> None:
    """Wait until the agent has said `text`, so it is running."""
    async for event in run.events():
        if event.text == text:
            return


def record_of(builds_directory: Path, build_id: str) -> BuildRecord:
    return BuildRecord.model_validate_json((builds_directory / build_id / "build.json").read_text(encoding="utf-8"))


async def finished_build(directory: Path, agent_provider: AgentProvider | None = None) -> BuildRun:
    run = await build_smart_tool(
        REQUEST, directory=directory, agent_provider=agent_provider, intelligence=FakeIntelligence(reports)
    )
    await run.result()
    return run


async def test_a_new_tool_is_built_in_a_directory_made_for_it_and_the_build_keeps_its_files(
    tmp_path: Path, builds_directory: Path
) -> None:
    directory = tmp_path / "new" / "incident-postmortem"
    fake = FakeIntelligence(reports)

    run = await build_smart_tool(REQUEST, directory=directory, intelligence=fake)
    result = await run.result()
    events = await collect(run)

    folder = builds_directory / run.build_id
    assert directory.is_dir()
    assert (result.status, result.build_id, result.directory) == ("done", run.build_id, directory.resolve())
    assert (result.report, result.session_id, result.resumable) == (REPORT, SESSION, True)
    assert result.next == f'smart-tool-creator build-smart-tool "<what to change>" --resume {run.build_id}'
    prompt = fake.runs[0].request.initial_message
    assert f"{directory.resolve()} holds no smart tool yet. Build a new smart tool there." in prompt
    assert "scaffolds into it without overwriting anything and reports any file it left as it was" in prompt
    assert [event.kind for event in events] == [
        "started",
        "progress",
        "reasoning",
        "tool",
        "tool",
        "usage",
        "finished",
    ]
    assert [event.id for event in events] == list(range(1, len(events) + 1))
    on_disk, _ = read_events(folder / "events.jsonl")
    assert on_disk == events
    assert events[0].data["build_directory"] == str(folder)
    assert events[-1].data["status"] == "done"
    assert (folder / "report.md").read_text(encoding="utf-8") == REPORT
    assert (folder / "steer").is_dir()
    record = record_of(builds_directory, run.build_id)
    assert (record.status, record.session_id, record.directory, record.request) == (
        "done",
        SESSION,
        directory.resolve(),
        REQUEST,
    )
    assert (record.pid, record.agent_provider, record.model) == (
        os.getpid(),
        "copilot",
        DEFAULT_INTELLIGENCE_MODELS["copilot"],
    )
    assert record.ended_at is not None
    assert record.last_event == events[-1].time
    assert result.output_message.startswith(REPORT)
    assert f"Build {run.build_id} is done." in result.output_message
    assert result.next in result.output_message
    assert f"--directory {directory.resolve()}" in result.output_message
    for command in (
        f"smart-tool-creator read-build-activity {run.build_id}",
        f"smart-tool-creator read-build {run.build_id}",
        f"smart-tool-creator list-builds --directory {directory.resolve()}",
    ):
        assert command in result.output_message


async def test_a_directory_holding_a_smart_tool_is_extended(tool: Path) -> None:
    fake = FakeIntelligence(reports)

    result = await (await build_smart_tool(REQUEST, directory=tool, intelligence=fake)).result()

    assert result.status == "done"
    prompt = fake.runs[0].request.initial_message
    assert f"{tool} holds a smart tool, with its `smart-tool.json` at the root. Extend that tool" in prompt
    assert "holds no smart tool yet" not in prompt
    assert "holds files and no smart tool yet" not in prompt


async def test_a_directory_of_other_files_gets_a_new_tool_built_in_place_among_them(tmp_path: Path) -> None:
    root = tmp_path / "postmortem-skills"
    root.mkdir()
    (root / "notes.md").write_text("notes", encoding="utf-8")
    fake = FakeIntelligence(reports)

    result = await (await build_smart_tool(REQUEST, directory=root, intelligence=fake)).result()

    prompt = fake.runs[0].request.initial_message
    assert (result.status, result.directory) == ("done", root)
    assert (root / "notes.md").read_text(encoding="utf-8") == "notes"
    assert f"{root} holds files and no smart tool yet. Read what is there before you design anything" in prompt
    assert "it may hold the expertise the tool packages. Build the new smart tool there." in prompt
    assert "scaffolds into it without overwriting or committing anything that is there" in prompt
    assert "reports the scaffold files it left as they were; merge those by hand." in prompt
    assert "Change or remove what was already there only where the request asks for it." in prompt
    assert "Extend that tool" not in prompt


async def test_the_current_directory_is_the_default(tool: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tool)
    fake = FakeIntelligence(reports)

    result = await (await build_smart_tool(REQUEST, intelligence=fake)).result()

    assert result.directory == tool
    assert fake.runs[0].request.workspace is not None
    assert fake.runs[0].request.workspace.path == tool


@pytest.mark.parametrize(
    ("case", "code", "says"),
    [
        ("empty-request", "missing-request", "needs a request"),
        ("no-uv", "uv-not-installed", "'uv' is not on PATH"),
        ("a-file", "directory-is-a-file", "is a file"),
        ("zero-timeout", "invalid-timeout", "1 second or more"),
        ("not-signed-in", "gh-not-signed-in", "gh auth login"),
    ],
)
async def test_what_the_build_cannot_start_with_is_refused_before_the_agent_and_before_any_build(
    tmp_path: Path, builds_directory: Path, monkeypatch: pytest.MonkeyPatch, case: str, code: str, says: str
) -> None:
    root = tmp_path / "tool"
    request, timeout = REQUEST, None
    fake = NotSignedIn(reports) if case == "not-signed-in" else FakeIntelligence(reports)
    match case:
        case "empty-request":
            request = " \n "
        case "no-uv":
            monkeypatch.setattr(shutil, "which", lambda *arguments, **keywords: None)
        case "a-file":
            root.write_text("not a directory", encoding="utf-8")
        case "zero-timeout":
            timeout = 0

    with pytest.raises(SmartToolCreatorError) as failure:
        await build_smart_tool(request, directory=root, timeout_seconds=timeout, intelligence=fake)

    assert failure.value.code == code
    assert says.format(root=root) in str(failure.value)
    assert fake.runs == []
    assert not builds_directory.exists()


async def test_the_agent_request_carries_the_tool_the_skills_the_command_and_the_session(
    tmp_path: Path, builds_directory: Path
) -> None:
    directory = tmp_path / "incident-postmortem"
    context = ["Findings in ~/notes/postmortem-findings.md", "The template: https://example.com/wiki/postmortem"]
    fake = FakeIntelligence(reports)

    run = await build_smart_tool(
        REQUEST, directory=directory, context=context, agent_provider="codex", intelligence=fake
    )
    await run.result()

    request = fake.runs[0].request
    assert request.workspace is not None
    assert request.workspace.path == directory.resolve()
    assert request.session_directory == builds_directory / run.build_id / "session"
    assert (request.output_schema, request.resume, request.timeout_seconds) == (None, None, None)
    assert (request.model, request.reasoning_effort) == (DEFAULT_INTELLIGENCE_MODELS["codex"], "high")
    [package_skills, tool_skills] = request.skill_directories
    assert package_skills == skill_directory() / "skills"
    for name in AGENT_SKILLS:
        assert (package_skills / name / "SKILL.md").is_file()
    _, frontmatter, body = (tool_skills / "smart-tool-creator" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
    assert yaml.safe_load(frontmatter)["name"] == "smart-tool-creator"
    assert body.strip() == skill()
    [commands] = request.path_directories
    assert (commands / "smart-tool-creator").is_file()
    prompt = request.initial_message
    for expected in [
        REQUEST,
        *context,
        str(directory.resolve()),
        "never run `build-smart-tool` yourself",
        "`researching-a-domain`, `designing-a-smart-tool`, and `building-capabilities`",
        "`smart-tool-creator init`",
        "`smart-tool-creator check-conformance`",
        "`smart-tool-creator review-smart-tool`",
        "`smart-tool-creator <command> --help`",
        "can go straight to `init`",
        "sub-agents",
        "Never stop to ask a question or wait for approval",
        "list the assumption in your report",
        "Keep the design in the tool's `docs/`",
        "You are encouraged to finish by running the tool's own checks",
        "take `--agent-provider codex`",
        f"Write only inside {directory.resolve()}, apart from temporary files outside it",
        "such as clones of smart tools you read. Leave nothing else outside it.",
        "Never modify an existing `AGENTS.md`",
        "Make no commit other than the one `init` makes, and push nothing.",
        "Never write a model name from memory.",
        "6. Last, a list of what was decided in this session that the tool's files do not hold.",
    ]:
        assert expected in prompt, expected


def test_the_command_on_the_agent_s_path_runs_this_installation_s_cli() -> None:
    commands = capability.command_directory()
    command = commands / ("smart-tool-creator.cmd" if sys.platform == "win32" else "smart-tool-creator")

    # Without PATH, so nothing but the command itself can find the CLI.
    environment = {name: value for name, value in os.environ.items() if name != "PATH"}
    completed = subprocess.run([str(command), "--version"], capture_output=True, text=True, env=environment)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == f"amplifier-smart-tool-creator {version()}"
    assert capability.command_directory() == commands


async def test_steering_through_the_run_reaches_the_agent(tool: Path) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=fake)

    await run.steer("Use the second template.")
    result = await run.result()
    steered = [event for event in await collect(run) if event.kind == "steered"]

    assert fake.runs[0].steered == ["Use the second template."]
    assert result.report == "Did: Use the second template."
    assert [(event.text, event.data) for event in steered] == [("Use the second template.", {"steering": "mid-turn"})]


async def test_a_steering_message_left_in_the_build_s_directory_reaches_the_agent(
    tool: Path, builds_directory: Path
) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=fake)
    steer = builds_directory / run.build_id / "steer"

    (steer / "20261204-120000-000000-abcdef.json").write_text(json.dumps({"message": "Name it pm."}), encoding="utf-8")
    result = await run.result()

    assert fake.runs[0].steered == ["Name it pm."]
    assert result.report == "Did: Name it pm."
    assert list(steer.iterdir()) == []


async def test_write_steering_leaves_a_message_the_running_build_delivers(tool: Path, builds_directory: Path) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=fake)

    write_steering(builds_directory / run.build_id, "Keep it small.")

    assert (await run.result()).report == "Did: Keep it small."


async def test_cancelling_through_the_run_ends_the_build_cancelled_and_its_session_can_go_on(
    tool: Path, builds_directory: Path
) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(works_forever))
    await until(run, "Working.")

    await run.cancel()
    result = await run.result()

    assert (result.status, result.session_id, result.resumable) == ("cancelled", SESSION, True)
    assert result.report == "No report: it was cancelled before the agent wrote one."
    assert not (builds_directory / run.build_id / "report.md").exists()
    assert record_of(builds_directory, run.build_id).status == "cancelled"
    assert f"Build {run.build_id} was cancelled." in result.output_message
    assert "to finish what this build did not" in result.output_message
    with pytest.raises(SmartToolCreatorError) as late:
        await run.steer("too late")
    assert late.value.code == "build-not-running"
    assert f"--resume {run.build_id}" in late.value.remedy


async def test_a_cancel_left_in_the_build_s_directory_ends_the_build_cancelled(
    tool: Path, builds_directory: Path
) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(works_forever))
    await until(run, "Working.")

    (builds_directory / run.build_id / "cancel").touch()
    result = await run.result()

    assert (result.status, result.session_id) == ("cancelled", SESSION)


async def test_a_build_past_its_timeout_is_stopped_and_ends_timed_out(tool: Path, builds_directory: Path) -> None:
    fake = FakeIntelligence(works_forever)
    run = await build_smart_tool(REQUEST, directory=tool, timeout_seconds=1, intelligence=fake)

    result = await run.result()

    assert (result.status, result.session_id, result.resumable) == ("timed-out", SESSION, True)
    assert result.report == "No report: it timed out after 1 seconds before the agent wrote one."
    assert fake.runs[0].request.timeout_seconds == 1 + capability.AGENT_TIMEOUT_GRACE_SECONDS
    record = record_of(builds_directory, run.build_id)
    assert (record.status, record.timeout_seconds) == ("timed-out", 1)
    assert "timed out after 1 seconds" in result.output_message


async def test_a_build_near_its_timeout_tells_its_agent_to_wrap_up(tool: Path) -> None:
    fake = FakeIntelligence(waits_for_steering)
    run = await build_smart_tool(REQUEST, directory=tool, timeout_seconds=2, intelligence=fake)

    result = await run.result()
    steered = [event for event in await collect(run) if event.kind == "steered"]

    assert result.status == "done"
    assert fake.runs[0].steered[0].startswith("This build has 1 seconds left before it is stopped.")
    assert steered[0].data["wrap_up"] is True


@pytest.mark.parametrize(
    ("script", "report"),
    [
        (fails, "No report: the agent failed: SessionError: model unavailable\n\nIts last message: Halfway through"),
        (says_nothing, "No report: the agent ended without writing one."),
    ],
)
async def test_an_agent_that_fails_or_writes_no_report_ends_the_build_failed_with_how_to_go_on(
    tool: Path, builds_directory: Path, script: Script, report: str
) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(script))

    result = await run.result()

    assert (result.status, result.resumable) == ("failed", True)
    assert result.report.startswith(report)
    assert not (builds_directory / run.build_id / "report.md").exists()
    assert record_of(builds_directory, run.build_id).status == "failed"
    assert result.next in result.output_message


@pytest.mark.parametrize(("script", "status"), [(reports_without_a_tool, "failed"), (reports, "done")])
async def test_a_build_that_leaves_no_smart_tool_in_its_directory_ends_failed_keeping_the_agent_s_report(
    tmp_path: Path, builds_directory: Path, script: Script, status: str
) -> None:
    directory = tmp_path / "incident-postmortem"

    run = await build_smart_tool(REQUEST, directory=directory, intelligence=FakeIntelligence(script))
    result = await run.result()
    events = await collect(run)

    assert (result.status, result.resumable) == (status, True)
    assert record_of(builds_directory, run.build_id).status == status
    assert (events[-1].kind, events[-1].data["status"]) == ("finished", status)
    assert (builds_directory / run.build_id / "report.md").read_text(encoding="utf-8") == result.report
    if status == "done":
        assert result.report == REPORT
        return
    assert result.report.startswith(
        f"No smart tool: the agent ended without one in {directory.resolve()}, which has no smart-tool.json at its "
        f"root. Continue the session with `{result.next}`, saying what is missing"
    )
    assert result.report.endswith("\n\nStopped: the wiki holding the template is unreachable.")
    assert f"Build {run.build_id} failed." in result.output_message
    assert "to finish what this build did not" in result.output_message


async def test_an_agent_that_cannot_start_fails_the_build_with_its_error(tool: Path, builds_directory: Path) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=CannotStart(reports))

    with pytest.raises(SmartToolCreatorError) as failure:
        await run.result()
    events = await collect(run)

    assert failure.value.code == "model-not-available"
    assert (events[-1].kind, events[-1].data["code"]) == ("failed", "model-not-available")
    assert record_of(builds_directory, run.build_id).status == "failed"


async def test_a_build_that_kept_no_session_cannot_be_continued_and_says_so(tool: Path) -> None:
    async def reports_without_session(run: FakeRun) -> AgentResult:
        return AgentResult(text=REPORT)

    run = await build_smart_tool(REQUEST, directory=tool, intelligence=KeepsNoSession(reports_without_session))
    result = await run.result()

    assert (result.session_id, result.resumable) == (None, False)
    assert "this session cannot be continued on this machine: the build kept none" in result.output_message
    assert "to continue this session" not in result.output_message
    with pytest.raises(SmartToolCreatorError) as failure:
        await build_smart_tool("Go on.", resume=run.build_id, intelligence=FakeIntelligence(reports))
    assert failure.value.code == "build-not-resumable"
    assert f"--directory {tool}" in failure.value.remedy


async def test_resume_continues_the_session_in_a_new_build_in_the_earlier_directory(
    tool: Path, builds_directory: Path
) -> None:
    first = await finished_build(tool)
    session = builds_directory / first.build_id / "session"
    (session / "state.json").write_text("{}", encoding="utf-8")
    (session / "session.lock").touch()
    fake = FakeIntelligence(reports)

    second = await build_smart_tool(
        "Put the timeline back how it was.", resume=first.build_id, context=["Also ~/notes/more.md"], intelligence=fake
    )
    result = await second.result()

    request = fake.runs[0].request
    assert second.build_id != first.build_id
    assert (result.status, result.directory) == ("done", tool)
    assert request.resume == SESSION
    assert request.workspace is not None
    assert request.workspace.path == tool
    assert request.session_directory == builds_directory / second.build_id / "session"
    copied = sorted(path.name for path in (builds_directory / second.build_id / "session").iterdir())
    assert copied == [f"{SESSION}.jsonl", "state.json"]
    assert sorted(path.name for path in session.iterdir()) == [f"{SESSION}.jsonl", "session.lock", "state.json"]
    assert "started you again" in request.initial_message
    assert "Put the timeline back how it was." in request.initial_message
    assert "- Also ~/notes/more.md" in request.initial_message
    assert "You now work in" not in request.initial_message
    assert REQUEST not in request.initial_message
    record = record_of(builds_directory, second.build_id)
    assert (record.resume, record.agent_provider) == (first.build_id, "copilot")


async def test_resume_into_another_directory_tells_the_agent_where_it_now_works(tool: Path, tmp_path: Path) -> None:
    first = await finished_build(tool)
    elsewhere = tmp_path / "copy"
    fake = FakeIntelligence(reports)

    await (await build_smart_tool("Go on.", directory=elsewhere, resume=first.build_id, intelligence=fake)).result()

    assert f"You now work in {elsewhere}" in fake.runs[0].request.initial_message


async def test_resume_stays_on_the_agent_provider_that_made_the_session(tool: Path) -> None:
    first = await finished_build(tool, agent_provider="claude")
    fake = FakeIntelligence(reports)

    with pytest.raises(SmartToolCreatorError) as other:
        await build_smart_tool("Go on.", resume=first.build_id, agent_provider="codex", intelligence=fake)
    result = await (await build_smart_tool("Go on.", resume=first.build_id, intelligence=fake)).result()

    assert other.value.code == "resume-other-provider"
    assert "ran on claude, and codex was asked for" in other.value.message
    assert "leaving the agent provider out" in other.value.remedy
    assert f"--directory {tool}" in other.value.remedy
    assert "--agent-provider codex" in other.value.remedy
    assert result.status == "done"
    assert fake.runs[0].request.model == DEFAULT_INTELLIGENCE_MODELS["claude"]


async def test_a_codex_session_continues_only_where_codex_keeps_it(
    tool: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "codex-home"
    monkeypatch.setenv("CODEX_HOME", str(home))
    first = await finished_build(tool, agent_provider="codex")
    fake = FakeIntelligence(reports)

    with pytest.raises(SmartToolCreatorError) as elsewhere:
        await build_smart_tool("Go on.", resume=first.build_id, intelligence=fake)
    rollout = home / "sessions" / "2026" / "12" / "04" / f"rollout-2026-12-04T12-00-00-{SESSION}.jsonl"
    rollout.parent.mkdir(parents=True)
    rollout.touch()
    result = await (await build_smart_tool("Go on.", resume=first.build_id, intelligence=fake)).result()

    assert elsewhere.value.code == "session-not-here"
    assert f"--directory {tool}" in elsewhere.value.remedy
    assert (result.status, result.resumable) == ("done", True)


@pytest.mark.parametrize(
    ("rollout", "expected"),
    [
        (f"archived_sessions/rollout-2026-12-04T12-00-00-{SESSION}.jsonl", True),
        (f"sessions/2026/12/04/rollout-2026-12-04T12-00-00-{SESSION}_reverted.jsonl.zst", True),
        (f"sessions/2026/12/04/rollout-2026-12-04T12-00-00-{SESSION}-2.jsonl", False),
        (f"sessions/2026/12/04/rollout-{SESSION}.jsonl", False),
    ],
)
async def test_a_codex_thread_counts_archived_reverted_or_compressed_and_never_by_another_thread_s_id(
    tool: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rollout: str, expected: bool
) -> None:
    home = tmp_path / "codex-home"
    monkeypatch.setenv("CODEX_HOME", str(home))
    first = await finished_build(tool, agent_provider="codex")
    (home / rollout).parent.mkdir(parents=True)
    (home / rollout).touch()

    assert read_build(first.build_id).resumable is expected


async def test_resume_of_a_build_that_is_not_there_or_still_running_is_refused_and_a_crashed_one_goes_on(
    tool: Path, builds_directory: Path
) -> None:
    running = await finished_build(tool)
    crashed = await finished_build(tool)
    for run, pid, started in (
        (running, os.getpid(), process_started(os.getpid())),
        (crashed, dead_pid(), 1.0),
    ):
        record = record_of(builds_directory, run.build_id).model_copy(
            update={"status": "running", "ended_at": None, "pid": pid, "pid_started": started}
        )
        (builds_directory / run.build_id / "build.json").write_text(record.model_dump_json(), encoding="utf-8")
    fake = FakeIntelligence(reports)
    builds = sorted(builds_directory.iterdir())

    failures: dict[str, SmartToolCreatorError] = {}
    for name, resume in (("missing", "20260101-000000-abcdef"), ("running", running.build_id)):
        with pytest.raises(SmartToolCreatorError) as failure:
            await build_smart_tool("Go on.", resume=resume, intelligence=fake)
        failures[name] = failure.value
    assert sorted(builds_directory.iterdir()) == builds
    resumed = await (await build_smart_tool("Go on.", resume=crashed.build_id, intelligence=fake)).result()

    assert failures["missing"].code == "build-not-found"
    assert running.build_id in failures["missing"].remedy
    assert failures["running"].code == "build-running"
    assert f"in process {os.getpid()}" in failures["running"].message
    assert f'smart-tool-creator steer-build {running.build_id} "<message>"' in failures["running"].remedy
    assert f"smart-tool-creator cancel-build {running.build_id}" in failures["running"].remedy
    assert resumed.status == "done"
    assert [run.request.resume for run in fake.runs] == [SESSION]


def dead_pid() -> int:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


def invoke(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> int:
    monkeypatch.setattr(sys, "argv", ["smart-tool-creator", "build-smart-tool", *arguments])
    try:
        return main()
    except SystemExit as exited:
        return exited.code if isinstance(exited.code, int) else 1


def faked(monkeypatch: pytest.MonkeyPatch, script: Script) -> list[FakeIntelligence]:
    made: list[FakeIntelligence] = []

    def resolve(*arguments: Any) -> FakeIntelligence:
        made.append(FakeIntelligence(script))
        return made[-1]

    only_installed(monkeypatch, *AGENT_PROVIDERS)
    monkeypatch.setattr(interface, "resolve_intelligence", resolve)
    return made


@pytest.mark.parametrize(("script", "exit_code", "status"), [(reports, 0, "is done"), (fails, 1, "failed")])
def test_the_cli_writes_events_to_stderr_and_the_output_message_to_stdout_and_exits_by_the_status(
    tool: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    script: Script,
    exit_code: int,
    status: str,
) -> None:
    made = faked(monkeypatch, script)

    code = invoke(
        monkeypatch, REQUEST, "--directory", str(tool), "--context", "a", "--context", "b", "--timeout", "600"
    )

    out, err = capsys.readouterr()
    lines = err.splitlines()
    assert code == exit_code
    assert lines[0].startswith("1 started: Build ")
    assert lines[-1].split(":")[0].endswith("finished")
    assert not any(" usage:" in line for line in lines)
    assert f" {status}." in out
    assert out.startswith(REPORT if script is reports else "No report: the agent failed")
    request = made[0].runs[0].request
    assert "- a\n- b" in request.initial_message
    assert request.timeout_seconds == 600 + capability.AGENT_TIMEOUT_GRACE_SECONDS


def test_the_cli_exits_1_when_the_build_leaves_no_smart_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    faked(monkeypatch, reports_without_a_tool)
    directory = tmp_path / "incident-postmortem"

    code = invoke(monkeypatch, REQUEST, "--directory", str(directory))

    out, _ = capsys.readouterr()
    assert code == 1
    assert out.startswith(f"No smart tool: the agent ended without one in {directory}")
    assert "Stopped: the wiki holding the template is unreachable." in out
    assert " failed." in out


def test_the_cli_names_a_failure_before_the_agent_on_stderr_and_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    faked(monkeypatch, reports)
    (tmp_path / "notes.md").write_text("notes", encoding="utf-8")

    code = invoke(monkeypatch, REQUEST, "--directory", str(tmp_path / "notes.md"))

    out, err = capsys.readouterr()
    assert (code, out) == (1, "")
    assert f"{tmp_path / 'notes.md'} is a file, not a directory." in err


def test_ctrl_c_cancels_the_build_and_leaves_its_session_to_continue(
    tool: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], builds_directory: Path
) -> None:
    faked(monkeypatch, interrupted)

    code = invoke(monkeypatch, REQUEST, "--directory", str(tool))

    out, _ = capsys.readouterr()
    [build] = builds_directory.iterdir()
    assert code == 1
    assert f"Build {build.name} was cancelled." in out
    assert f"--resume {build.name}" in out
    record = record_of(builds_directory, build.name)
    assert (record.status, record.session_id) == ("cancelled", SESSION)


class BreaksOnStart(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        raise RuntimeError("the connection closed")


class SlowToStopRun(FakeRun):
    async def cancel(self) -> None:
        await asyncio.sleep(1.5)
        await super().cancel()


class SlowToStop(FakeIntelligence):
    async def start(self, request: AgentRequest) -> FakeRun:
        run = SlowToStopRun(request, self._script)
        self.runs.append(run)
        return run


async def test_an_unexpected_error_ends_the_build_failed_and_reaches_the_caller_as_a_named_error(
    tool: Path, builds_directory: Path
) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=BreaksOnStart(reports))

    with pytest.raises(SmartToolCreatorError) as failure:
        await run.result()
    events = await collect(run)

    assert failure.value.code == "build-error"
    assert "RuntimeError: the connection closed" in failure.value.message
    assert f"read-build-activity {run.build_id}" in failure.value.remedy
    assert (events[-1].kind, events[-1].data["code"]) == ("failed", "build-error")
    assert record_of(builds_directory, run.build_id).status == "failed"


async def test_a_session_folder_that_is_gone_is_not_resumable_and_resume_is_refused_before_the_agent(
    tool: Path, builds_directory: Path
) -> None:
    first = await finished_build(tool)
    session = builds_directory / first.build_id / "session"
    shutil.rmtree(session)
    fake = FakeIntelligence(reports)

    with pytest.raises(SmartToolCreatorError) as failure:
        await build_smart_tool("Go on.", resume=first.build_id, intelligence=fake)

    assert failure.value.code == "session-not-here"
    assert str(session) in failure.value.message
    assert f"--directory {tool}" in failure.value.remedy
    assert fake.runs == []
    assert [path.name for path in builds_directory.iterdir()] == [first.build_id]
    assert read_build(first.build_id).resumable is False


async def test_a_cancel_wins_over_a_deadline_that_passes_while_the_agent_stops(tool: Path) -> None:
    run = await build_smart_tool(REQUEST, directory=tool, timeout_seconds=1, intelligence=SlowToStop(works_forever))
    await until(run, "Working.")

    await run.cancel()
    result = await run.result()

    assert (result.status, result.session_id) == ("cancelled", SESSION)


async def test_steering_while_the_build_is_cancelling_is_recorded_as_not_delivered(
    tool: Path, builds_directory: Path
) -> None:
    fake = SlowToStop(works_forever)
    run = await build_smart_tool(REQUEST, directory=tool, intelligence=fake)
    await until(run, "Working.")

    cancelling = asyncio.create_task(run.cancel())
    await asyncio.sleep(0.1)
    await run.steer("Through the run.")
    write_steering(builds_directory / run.build_id, "Through the folder.")
    await cancelling
    steered = [event for event in await collect(run) if event.kind == "steered"]

    assert fake.runs[0].steered == []
    assert sorted(event.text for event in steered) == ["Through the folder.", "Through the run."]
    for event in steered:
        assert event.data["code"] == "steering-not-delivered"
        assert "was cancelled before the message reached its agent" in event.data["error"]
    assert (await run.result()).status == "cancelled"


async def test_a_tool_directory_that_cannot_be_made_or_a_session_that_cannot_be_copied_fails_named_leaving_no_build(
    tool: Path, tmp_path: Path, builds_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a-file").write_text("not a directory", encoding="utf-8")
    first = await finished_build(tool)

    with pytest.raises(SmartToolCreatorError) as unmade:
        await build_smart_tool(REQUEST, directory=tmp_path / "a-file" / "tool", intelligence=FakeIntelligence(reports))

    def refuses(*arguments: object, **keywords: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(shutil, "copytree", refuses)
    with pytest.raises(SmartToolCreatorError) as uncopied:
        await build_smart_tool("Go on.", resume=first.build_id, intelligence=FakeIntelligence(reports))

    assert unmade.value.code == "directory-unusable"
    assert str(tmp_path / "a-file" / "tool") in unmade.value.message
    assert uncopied.value.code == "build-setup-failed"
    assert "Permission denied" in uncopied.value.message
    assert [path.name for path in builds_directory.iterdir()] == [first.build_id]
