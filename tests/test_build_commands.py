"""Reads, lists, steers, and cancels builds through their files, as another process does, while they run and after."""

import asyncio
import json
import os
from pathlib import Path
import sys

import pytest
from test_agent_provider import SESSION, FakeIntelligence, FakeRun, Script, waits_for_steering, works_forever
from test_build_smart_tool import REPORT, REQUEST, dead_pid, record_of, reports, until

from smart_tool_creator import lib
from smart_tool_creator.capabilities.build_smart_tool import capability
from smart_tool_creator.capabilities.build_smart_tool.capability import BuildRun
from smart_tool_creator.capabilities.build_smart_tool.record import process_started
from smart_tool_creator.cli import main
from smart_tool_creator.intelligence.schemas import AgentResult
from smart_tool_creator.schemas import SmartToolCreatorError

MISSING = "20260101-000000-abcdef"


async def long_tool_call(run: FakeRun) -> AgentResult:
    run.emit("message", "x" * 2000)
    run.emit("tool_call", "bash cat", {"tool_call_id": "c1", "tool_name": "bash", "arguments": {"command": "cat"}})
    run.emit("usage", "", {"output_tokens": 10})
    run.emit("tool_result", "y" * 2000, {"tool_call_id": "c1", "success": True, "result": "y" * 2000})
    return AgentResult(text=REPORT * 20, session_id=SESSION)


@pytest.fixture(autouse=True)
def quick_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(capability, "POLL_SECONDS", 0.01)


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    root = tmp_path / "incident-postmortem"
    root.mkdir()
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    return root


async def finished(tool: Path, script: Script = reports, resume: str | None = None) -> BuildRun:
    run = await lib.build_smart_tool(
        "Go on." if resume else REQUEST,
        directory=None if resume else tool,
        resume=resume,
        intelligence=FakeIntelligence(script),
    )
    await run.result()
    return run


def made_running(builds_directory: Path, build_id: str, pid: int, started: float | None) -> None:
    """Have an ended build look as if the process `pid` were running it."""
    record = record_of(builds_directory, build_id).model_copy(
        update={"status": "running", "ended_at": None, "pid": pid, "pid_started": started}
    )
    (builds_directory / build_id / "build.json").write_text(record.model_dump_json(), encoding="utf-8")


async def test_steer_build_and_cancel_build_reach_a_running_build_through_its_files(tool: Path) -> None:
    steered = await lib.build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(waits_for_steering))
    forever = await lib.build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(works_forever))
    await until(forever, "Working.")

    await asyncio.to_thread(lib.steer_build, steered.build_id, "Leave out the MCP App.")
    await asyncio.to_thread(lib.cancel_build, forever.build_id)

    assert (await steered.result()).report == "Did: Leave out the MCP App."
    cancelled = await forever.result()
    assert (cancelled.status, cancelled.session_id, cancelled.resumable) == ("cancelled", SESSION, True)
    for late in (
        lambda: lib.steer_build(forever.build_id, "too late"),
        lambda: lib.cancel_build(forever.build_id),
    ):
        with pytest.raises(SmartToolCreatorError) as failure:
            late()
        assert failure.value.code == "build-not-running"
        assert f"--resume {forever.build_id}" in failure.value.remedy


async def test_a_build_whose_process_is_gone_has_crashed_and_refuses_steering_and_cancel(
    tool: Path, builds_directory: Path
) -> None:
    run = await finished(tool)
    pid = dead_pid()
    made_running(builds_directory, run.build_id, pid, 1.0)
    before = sorted(path.name for path in (builds_directory / run.build_id).rglob("*"))

    for late in (lambda: lib.steer_build(run.build_id, "Go on."), lambda: lib.cancel_build(run.build_id)):
        with pytest.raises(SmartToolCreatorError) as failure:
            late()
        assert failure.value.code == "build-crashed"
        assert f"process {pid}" in failure.value.message
        assert f"--resume {run.build_id}" in failure.value.remedy
    assert sorted(path.name for path in (builds_directory / run.build_id).rglob("*")) == before
    assert lib.read_build(run.build_id).state == "crashed"
    assert lib.list_builds().builds[0].state == "crashed"
    assert lib.read_build_activity(run.build_id, tail_events=0).state == "crashed"


def test_every_command_refuses_a_build_that_is_not_there() -> None:
    for call in (
        lambda: lib.steer_build(MISSING, "Go on."),
        lambda: lib.cancel_build(MISSING),
        lambda: lib.read_build(MISSING),
        lambda: lib.read_build_activity(MISSING),
        lambda: lib.read_build("../outside"),
    ):
        with pytest.raises(SmartToolCreatorError) as failure:
            call()
        assert failure.value.code == "build-not-found"
        assert "list-builds" in failure.value.remedy


async def test_activity_is_short_with_ids_and_without_usage_and_whole_without_truncation(tool: Path) -> None:
    run = await finished(tool, long_tool_call)

    short = lib.read_build_activity(run.build_id)
    whole = lib.read_build_activity(run.build_id, truncate=False)

    assert short.state == "done"
    assert short.process_log is None
    assert short.build.build_id == run.build_id
    assert [(event.id, event.kind) for event in short.events] == [
        (1, "started"),
        (2, "progress"),
        (3, "tool"),
        (5, "tool"),
        (6, "finished"),
    ]
    started, said, call, result, ended = short.events
    assert started.data["request"] == REQUEST
    assert "initial_message" not in started.data["agent_request"]
    assert said.text.endswith("...[cut at 500 of 2,000 chars; full: line 2 of events.jsonl]")
    assert "arguments" not in call.data
    assert ("result" not in result.data, result.text.startswith("y" * 500), len(result.text) < 2000) == (
        True,
        True,
        True,
    )
    assert ended.data["report"] == REPORT * 20
    assert [event.kind for event in whole.events] == ["started", "progress", "tool", "tool", "finished"]
    assert "initial_message" in whole.events[0].data["agent_request"]
    assert whole.events[2].data["arguments"] == {"command": "cat"}
    assert whole.events[1].text == "x" * 2000


async def test_activity_picks_events_after_before_and_from_the_end(tool: Path) -> None:
    run = await finished(tool)

    def ids(
        after_event: int | None = None, before_event: int | None = None, tail_events: int | None = None
    ) -> list[int]:
        activity = lib.read_build_activity(
            run.build_id, after_event=after_event, before_event=before_event, tail_events=tail_events
        )
        return [event.id for event in activity.events]

    assert ids() == [1, 2, 3, 4, 5, 7]
    assert ids(after_event=3) == [4, 5, 7]
    assert ids(before_event=4) == [1, 2, 3]
    assert ids(after_event=1, before_event=7) == [2, 3, 4, 5]
    assert ids(tail_events=2) == [5, 7]
    assert ids(tail_events=0) == []
    assert ids(after_event=7) == []
    with pytest.raises(SmartToolCreatorError) as past:
        lib.read_build_activity(run.build_id, after_event=8)
    with pytest.raises(SmartToolCreatorError) as negative:
        lib.read_build_activity(run.build_id, tail_events=-1)
    assert (past.value.code, "its last is 7" in past.value.message) == ("event-not-found", True)
    assert negative.value.code == "bad-event-selection"


async def test_list_builds_is_newest_first_narrows_to_one_tool_and_names_what_it_cannot_read(
    tool: Path, tmp_path: Path, builds_directory: Path
) -> None:
    other = tmp_path / "other"
    first = await finished(tool)
    second = await lib.build_smart_tool(REQUEST, directory=other, intelligence=FakeIntelligence(reports))
    await second.result()
    third = await finished(tool, resume=first.build_id)
    broken = builds_directory / "20260101-000000-000000"
    broken.mkdir()
    (broken / "build.json").write_text("{not json", encoding="utf-8")
    (builds_directory / "not-a-build").mkdir()

    everything = lib.list_builds()
    one_tool = lib.list_builds(directory=tool)

    assert [summary.build_id for summary in everything.builds] == [third.build_id, second.build_id, first.build_id]
    assert [summary.build_id for summary in one_tool.builds] == [third.build_id, first.build_id]
    newest = everything.builds[0]
    assert (newest.state, newest.request, newest.directory, newest.resume) == ("done", "Go on.", tool, first.build_id)
    assert (newest.agent_provider, newest.detached, newest.resumable, newest.has_report) == (
        "copilot",
        False,
        True,
        True,
    )
    assert newest.ended_at is not None
    [unreadable] = everything.unreadable
    assert unreadable.directory == broken
    assert "not a build record" in unreadable.reason


def test_list_builds_with_no_builds_yet_is_empty(builds_directory: Path) -> None:
    listed = lib.list_builds()

    assert not builds_directory.exists()
    assert (listed.builds, listed.unreadable) == ([], [])


async def test_read_build_gives_the_report_how_to_continue_and_the_builds_around_it(
    tool: Path, builds_directory: Path
) -> None:
    first = await finished(tool)
    second = await finished(tool, resume=first.build_id)
    third = await finished(tool, resume=first.build_id)

    detail = lib.read_build(first.build_id)
    resumed = lib.read_build(second.build_id)

    assert (detail.state, detail.report, detail.resumable) == ("done", REPORT, True)
    assert detail.build_directory == builds_directory / first.build_id
    assert detail.next == f'smart-tool-creator build-smart-tool "<what to change>" --resume {first.build_id}'
    assert (detail.resumes, detail.resumed_by) == (None, [second.build_id, third.build_id])
    assert (resumed.resumes, resumed.resumed_by) == (first.build_id, [])
    assert detail.process_log is None


async def test_a_running_build_reads_as_running_without_a_report(tool: Path) -> None:
    run = await lib.build_smart_tool(REQUEST, directory=tool, intelligence=FakeIntelligence(works_forever))
    await until(run, "Working.")

    detail = lib.read_build(run.build_id)
    activity = lib.read_build_activity(run.build_id)
    await run.cancel()

    assert (detail.state, detail.report, detail.build.session_id) == ("running", None, SESSION)
    assert activity.state == "running"
    assert [event.kind for event in activity.events] == ["started", "progress"]


def invoke(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> int:
    monkeypatch.setattr(sys, "argv", ["smart-tool-creator", *arguments])
    try:
        return main()
    except SystemExit as exited:
        return exited.code if isinstance(exited.code, int) else 1


async def test_the_cli_prints_json_for_reads_nothing_for_steer_and_cancel_and_exits_1_with_why(
    tool: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], builds_directory: Path
) -> None:
    run = await finished(tool)
    made_running(builds_directory, run.build_id, os.getpid(), process_started(os.getpid()))

    printed: dict[str, tuple[int, str, str]] = {}
    for name, arguments in (
        ("list", ["list-builds", "--directory", str(tool)]),
        ("read", ["read-build", run.build_id]),
        ("activity", ["read-build-activity", run.build_id, "--after-event", "1", "--tail-events", "2"]),
        ("whole", ["read-build-activity", run.build_id, "--no-truncate", "--tail-events", "1"]),
        ("steer", ["steer-build", run.build_id, "Leave out the MCP App."]),
        ("cancel", ["cancel-build", run.build_id]),
        ("missing", ["read-build", MISSING]),
    ):
        code = invoke(monkeypatch, *arguments)
        out, err = capsys.readouterr()
        printed[name] = (code, out, err)

    assert all(code == 0 and not err for name, (code, _, err) in printed.items() if name != "missing")
    assert [build["build_id"] for build in json.loads(printed["list"][1])["builds"]] == [run.build_id]
    assert json.loads(printed["read"][1])["report"] == REPORT
    assert [event["id"] for event in json.loads(printed["activity"][1])["events"]] == [5, 7]
    assert json.loads(printed["activity"][1])["state"] == "running"
    assert json.loads(printed["whole"][1])["events"][0]["kind"] == "finished"
    assert (printed["steer"][1], printed["cancel"][1]) == ("", "")
    [steering] = (builds_directory / run.build_id / "steer").glob("*.json")
    assert json.loads(steering.read_text(encoding="utf-8")) == {"message": "Leave out the MCP App."}
    assert (builds_directory / run.build_id / "cancel").is_file()
    code, out, err = printed["missing"]
    assert (code, out) == (1, "")
    assert f"No build '{MISSING}'" in err
    assert "list-builds" in err
