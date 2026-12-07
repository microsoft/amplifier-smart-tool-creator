"""Runs detached builds in processes of their own, with the agent faked, and follows them through their files."""

import asyncio
from collections.abc import Callable
import contextlib
import os
from pathlib import Path
import signal
import subprocess
import sys

import detached_agent
import psutil
import pytest
from test_agent_provider import FakeIntelligence
from test_build_commands import invoke
from test_build_smart_tool import REQUEST

from smart_tool_creator import lib
from smart_tool_creator.capabilities.build_smart_tool import capability
from smart_tool_creator.capabilities.build_smart_tool.record import load_record
from smart_tool_creator.schemas import SmartToolCreatorError

# A detached build starts a Python process of its own, which takes a while to import the library.
DETACHED_TIMEOUT_SECONDS = 30


@pytest.fixture(autouse=True)
def quick_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(capability, "POLL_SECONDS", 0.01)


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    root = tmp_path / "incident-postmortem"
    root.mkdir()
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    return root


@pytest.fixture
def detached(monkeypatch: pytest.MonkeyPatch, builds_directory: Path, tmp_path: Path) -> Callable[[str], None]:
    """Have detached builds fake their agent with the script of that name in detached_agent.py."""

    def use(name: str) -> None:
        command = detached_agent.command(name, builds_directory, tmp_path / "state" / "agent")
        monkeypatch.setattr(capability, "BACKGROUND_COMMAND", command)

    return use


async def detach(tool: Path) -> lib.DetachedBuildRun:
    run = await lib.build_smart_tool(REQUEST, directory=tool, detach=True)
    assert isinstance(run, lib.DetachedBuildRun)
    return run


def pid_of(run: lib.DetachedBuildRun) -> int:
    pid = load_record(run.build_id).pid
    assert pid is not None
    return pid


async def test_a_detached_build_runs_in_its_own_process_and_its_run_follows_it(
    detached: Callable[[str], None], tool: Path, builds_directory: Path
) -> None:
    detached("prints")

    run = await detach(tool)
    record = load_record(run.build_id)
    await run.steer("Leave out the MCP App.")
    result = await asyncio.wait_for(run.result(), DETACHED_TIMEOUT_SECONDS)
    events = [event async for event in run.events()]

    assert run.build_directory == builds_directory / run.build_id
    assert (record.detached, record.directory, record.status) == (True, tool, "running")
    assert record.pid != os.getpid()
    assert (result.status, result.report, result.directory) == ("done", "Did: Leave out the MCP App.", tool)
    assert [event.kind for event in events] == ["started", "progress", "steered", "finished"]
    assert events[0].data["detached"] is True
    log = (run.build_directory / "process.log").read_text(encoding="utf-8")
    assert "printed by the agent" in log
    assert "warned by the agent" in log
    detail = lib.read_build(run.build_id)
    assert (detail.state, detail.process_log) == ("done", run.build_directory / "process.log")
    for command in (
        f"smart-tool-creator read-build-activity {run.build_id} --tail-events 3",
        f'smart-tool-creator steer-build {run.build_id} "<message>"',
        f"smart-tool-creator cancel-build {run.build_id}",
        f"smart-tool-creator read-build {run.build_id}",
        str(run.build_directory / "process.log"),
        f"process {record.pid}",
    ):
        assert command in run.output_message


async def test_a_detached_build_outlives_its_caller_s_process_tree_and_is_cancelled_from_another_process(
    detached: Callable[[str], None], tool: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    detached("works-forever")
    run = await detach(tool)
    pid = pid_of(run)

    descendants = {child.pid for child in psutil.Process().children(recursive=True)}
    if sys.platform != "win32":
        assert os.getpgid(pid) != os.getpgrp()
        assert os.getsid(pid) != os.getsid(0)
    assert pid not in descendants
    assert lib.read_build(run.build_id).state == "running"
    assert await asyncio.to_thread(invoke, monkeypatch, "cancel-build", run.build_id) == 0
    again = lib.DetachedBuildRun(run.build_id, run.build_directory, "")
    result = await asyncio.wait_for(again.result(), DETACHED_TIMEOUT_SECONDS)

    assert (result.status, result.resumable) == ("cancelled", True)
    assert capsys.readouterr() == ("", "")


async def test_a_detached_run_cancels_its_build(detached: Callable[[str], None], tool: Path) -> None:
    detached("works-forever")
    run = await detach(tool)

    await asyncio.wait_for(run.cancel(), DETACHED_TIMEOUT_SECONDS)

    assert (await run.result()).status == "cancelled"
    with pytest.raises(SmartToolCreatorError) as late:
        await run.steer("too late")
    assert late.value.code == "build-not-running"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows ends a process on SIGTERM without running its handler")
async def test_a_signal_to_a_detached_build_s_process_cancels_the_build_so_its_session_goes_on(
    detached: Callable[[str], None], tool: Path
) -> None:
    detached("works-forever")
    run = await detach(tool)

    os.kill(pid_of(run), signal.SIGTERM)
    result = await asyncio.wait_for(run.result(), DETACHED_TIMEOUT_SECONDS)

    assert (result.status, result.resumable) == ("cancelled", True)


async def test_a_detached_build_keeps_running_when_its_caller_is_gone_before_the_report(
    detached: Callable[[str], None], tool: Path
) -> None:
    detached("works-forever")
    request = capability.DetachedBuildRequest(
        request=REQUEST,
        directory=tool,
        context=None,
        resume=None,
        timeout_seconds=None,
        agent_provider=None,
        model=None,
        reasoning_effort=None,
    )
    process = capability.detached_process(
        command=capability.BACKGROUND_COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    assert process.stdin is not None
    assert process.stdout is not None
    with process.stdin:
        process.stdin.write(request.model_dump_json().encode("utf-8"))
    process.stdout.close()
    await asyncio.to_thread(process.wait, DETACHED_TIMEOUT_SECONDS)

    async def started() -> str:
        while not (builds := (await asyncio.to_thread(lib.list_builds)).builds):
            await asyncio.sleep(0.05)
        return builds[0].build_id

    build_id = await asyncio.wait_for(started(), DETACHED_TIMEOUT_SECONDS)
    # Long enough for the build to have tried its report to the caller, which is gone.
    await asyncio.sleep(2)

    assert lib.read_build(build_id).state == "running"
    run = lib.DetachedBuildRun(build_id, lib.read_build(build_id).build_directory, "")
    await asyncio.wait_for(run.cancel(), DETACHED_TIMEOUT_SECONDS)
    assert (await run.result()).status == "cancelled"


@pytest.mark.parametrize(
    ("name", "code", "builds"),
    [("not-signed-in", "gh-not-signed-in", 0), ("cannot-start", "model-not-available", 1)],
)
async def test_a_detached_build_that_cannot_start_raises_what_stopped_it(
    detached: Callable[[str], None], tool: Path, builds_directory: Path, name: str, code: str, builds: int
) -> None:
    detached(name)

    with pytest.raises(SmartToolCreatorError) as failure:
        await lib.build_smart_tool(REQUEST, directory=tool, detach=True)

    assert failure.value.code == code
    listed = lib.list_builds().builds
    assert [summary.state for summary in listed] == ["failed"] * builds


async def test_a_detached_build_is_refused_in_its_own_process_as_it_would_be_here(
    detached: Callable[[str], None], tmp_path: Path
) -> None:
    detached("reports")
    (tmp_path / "notes.md").write_text("notes", encoding="utf-8")

    with pytest.raises(SmartToolCreatorError) as failure:
        await lib.build_smart_tool(REQUEST, directory=tmp_path / "notes.md", detach=True)

    assert failure.value.code == "directory-is-a-file"


async def test_a_detached_build_with_an_intelligence_is_refused(tool: Path) -> None:
    with pytest.raises(SmartToolCreatorError) as failure:
        await lib.build_smart_tool(REQUEST, directory=tool, detach=True, intelligence=FakeIntelligence())

    assert failure.value.code == "detach-with-intelligence"


async def test_a_detached_build_whose_agent_fails_ends_failed_and_its_process_exits(
    detached: Callable[[str], None], tool: Path
) -> None:
    detached("fails")
    run = await detach(tool)
    pid = pid_of(run)

    result = await asyncio.wait_for(run.result(), DETACHED_TIMEOUT_SECONDS)
    with contextlib.suppress(psutil.NoSuchProcess):
        await asyncio.to_thread(psutil.Process(pid).wait, DETACHED_TIMEOUT_SECONDS)

    assert result.status == "failed"
    assert "SessionError: model unavailable" in result.report
    assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE


async def test_a_killed_detached_build_has_crashed_and_names_its_process_log(
    detached: Callable[[str], None], tool: Path
) -> None:
    detached("works-forever")
    run = await detach(tool)

    psutil.Process(pid_of(run)).kill()
    with pytest.raises(SmartToolCreatorError) as crashed:
        await asyncio.wait_for(run.result(), DETACHED_TIMEOUT_SECONDS)
    with pytest.raises(SmartToolCreatorError) as refused:
        lib.steer_build(run.build_id, "Go on.")

    assert crashed.value.code == refused.value.code == "build-crashed"
    assert str(run.build_directory / "process.log") in crashed.value.remedy
    assert f"--resume {run.build_id}" in crashed.value.remedy
    activity = lib.read_build_activity(run.build_id, tail_events=1)
    assert (activity.state, activity.process_log) == ("crashed", run.build_directory / "process.log")


def test_the_cli_detached_prints_how_to_follow_the_build_and_exits_0_or_1_with_why_it_did_not_start(
    detached: Callable[[str], None],
    tool: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    detached("works-forever")
    arguments = ["build-smart-tool", REQUEST, "--directory", str(tool), "--detach"]
    started = invoke(monkeypatch, *arguments)
    out, err = capsys.readouterr()
    [build] = lib.list_builds().builds
    detached("not-signed-in")
    refused = invoke(monkeypatch, *arguments)
    refused_out, refused_err = capsys.readouterr()
    lib.cancel_build(build.build_id)

    assert (started, err) == (0, "")
    assert out.startswith(f"Build {build.build_id} runs in process ")
    assert f"smart-tool-creator steer-build {build.build_id}" in out
    assert (refused, refused_out) == (1, "")
    assert "The GitHub CLI is not signed in. Run `gh auth login`." in refused_err
