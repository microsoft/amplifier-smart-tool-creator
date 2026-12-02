"""Drives the capability with a fake intelligence, and holds its checks to a tool scaffolded for real."""

import asyncio
from collections.abc import Callable
import os
from pathlib import Path
import shutil
from typing import Literal

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, works_forever
from typer.testing import CliRunner

from smart_tool_creator.capabilities.add_smart_capability import capability as extension
from smart_tool_creator.capabilities.add_smart_capability.capability import MAX_FIX_ROUNDS
from smart_tool_creator.cli import app
from smart_tool_creator.intelligence.interface import AgentRun, Intelligence, resolve_intelligence
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult, Steering
from smart_tool_creator.lib import add_smart_capability, init
from smart_tool_creator.schemas import DEFAULT_INTELLIGENCE_MODELS, AddedCapability, Check, SmartToolCreatorError

NAME = "release-notes"
DESCRIPTION = "Summarizes changelogs into release notes"
REQUEST = "Summarize a changelog into release notes grouped by audience"
REPORT = "Added the summarize capability."
OUTPUT_MESSAGE = "The message the library rendered."
SESSION = "fake-session"
FAILING_TEST = Path("tests") / "test_temporarily_failing.py"
PLANTED_IMPORT = "import module_that_does_not_exist\n"

runner = CliRunner()


class Agent(FakeIntelligence):
    """The contract's fake, scripted to edit the workspace and report, counting the preflights it is asked for."""

    def __init__(
        self,
        edit: Callable[[Path, int], None] | None = None,
        error: str | None = None,
    ) -> None:
        super().__init__(self._work)
        self.results: list[AgentResult] = []
        self.preflights = 0
        self._edit = edit
        self._error = error

    @property
    def requests(self) -> list[AgentRequest]:
        return [run.request for run in self.runs]

    def preflight(self) -> None:
        self.preflights += 1

    async def _work(self, run: FakeRun) -> AgentResult:
        number = self.runs.index(run) + 1
        if self._error is not None:
            return AgentResult(error=self._error)
        if self._edit is not None and run.request.workspace is not None:
            self._edit(run.request.workspace.path, number)
        result = AgentResult(
            text=f"{REPORT} Run {number}.",
            session_id=f"{SESSION}-{number}",
        )
        self.results.append(result)
        return result


def fail_then_repair(root: Path, run: int) -> None:
    """Breaks the tool's checks on the first run so a fix round happens, and repairs it on the next."""
    if run == 1:
        (root / FAILING_TEST).write_text(
            "def test_temporarily_failing() -> None:\n    raise AssertionError\n", encoding="utf-8"
        )
    else:
        (root / FAILING_TEST).unlink()


@pytest.fixture(scope="module")
def scaffolded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One real scaffold for the whole module; the tests that need a tool copy it."""
    root = tmp_path_factory.mktemp("scaffolded") / NAME
    init(NAME, DESCRIPTION, directory=root)
    return root


@pytest.fixture
def tool(scaffolded: Path, tmp_path: Path) -> Path:
    """A private copy of the scaffolded tool. Its environment and reference clones are rebuilt on demand."""
    root = tmp_path / NAME
    shutil.copytree(scaffolded, root, ignore=shutil.ignore_patterns(".venv", "reference"))
    return root


@pytest.fixture
def descriptor_only(tmp_path: Path) -> Path:
    """A directory that passes detection and the intelligence check and nothing else, so the checks fail fast."""
    (tmp_path / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    interface = tmp_path / "src" / "tool" / "intelligence" / "interface.py"
    interface.parent.mkdir(parents=True)
    interface.touch()
    return tmp_path


@pytest.mark.parametrize(
    ("files", "request_", "says"),
    [
        ([], REQUEST, ["smart-tool.json is not there", "smart-tool-creator init"]),
        (["smart-tool.json"], REQUEST, ["no Intelligence interface", "--agent-provider"]),
        (["smart-tool.json", "src/tool/intelligence/interface.py"], "   \n  ", ["needs a request"]),
    ],
    ids=["no-descriptor", "no-intelligence", "empty-request"],
)
async def test_what_the_capability_cannot_work_on_is_refused_by_name_before_the_model(
    tmp_path: Path, files: list[str], request_: str, says: list[str]
) -> None:
    for relative in files:
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_text('{"smart_tool_format": 1}', encoding="utf-8")
    fake = Agent()

    with pytest.raises(SmartToolCreatorError) as failure:
        await add_smart_capability(request_, directory=tmp_path, intelligence=fake)

    message = str(failure.value)
    assert all(phrase in message for phrase in says), message
    assert (str(tmp_path.resolve()) in message) or bool(files)
    assert (fake.requests, fake.preflights) == ([], 0)


async def test_the_prompt_carries_the_request_the_context_and_the_root(descriptor_only: Path) -> None:
    context = ["Exemplar prompt at ~/notes/release-prompt.md", "Transcript at ~/sessions/abc/transcript.md"]
    fake = Agent()

    await add_smart_capability(REQUEST, directory=descriptor_only, context=context, intelligence=fake)

    request = fake.requests[0]
    assert REQUEST in request.initial_message
    for entry in context:
        assert entry in request.initial_message
    assert str(descriptor_only.resolve()) in request.initial_message
    assert "`capabilities/<name>/skills/skill_<name>.md`" in request.initial_message
    assert "starting with `intelligence/interface.py`" in request.initial_message
    assert "the library function is `async def`" in request.initial_message
    assert "cancels the run if it is interrupted" in request.initial_message
    assert "calls it with `asyncio.run`" in request.initial_message
    assert "a blocking `run(request) -> AgentResult` instead" in request.initial_message
    assert "`tests/test_agent_provider.py`" in request.initial_message
    for model in DEFAULT_INTELLIGENCE_MODELS.values():
        assert model in request.initial_message
    assert request.workspace is not None
    assert request.workspace.path == descriptor_only.resolve()
    assert request.output_schema is None
    assert request.timeout_seconds is not None
    assert request.timeout_seconds > 0
    assert fake.preflights == 1


@pytest.mark.parametrize("prek", [True, False], ids=["prek", "no-prek"])
async def test_a_scaffolded_tool_left_untouched_passes_every_check_and_prek_is_skipped_when_missing(
    tool: Path, monkeypatch: pytest.MonkeyPatch, prek: bool
) -> None:
    installed = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "prek" and not prek else installed(name))
    fake = Agent()

    added = await add_smart_capability(REQUEST, directory=tool, intelligence=fake)

    assert (added.root, added.report, added.fix_rounds, len(fake.requests)) == (
        tool.resolve(),
        f"{REPORT} Run 1.",
        0,
        1,
    )
    assert [check.name for check in added.checks] == ["pytest", "prek", "conformance"]
    assert [check.status for check in added.checks] == ["passed", "passed" if prek else "skipped", "passed"], (
        added.checks
    )
    assert added.output_message.startswith(added.report)
    assert "pytest passed" in added.output_message
    assert "Next:" in added.output_message
    assert "docs/00-vision.md" in added.output_message
    assert "Still failing" not in added.output_message
    if not prek:
        assert f"prek skipped: {added.checks[1].output}" in added.output_message


async def test_a_failing_check_is_fixed_in_one_more_round_that_continues_the_implementation_session(tool: Path) -> None:
    fake = Agent(fail_then_repair)

    added = await add_smart_capability(REQUEST, directory=tool, intelligence=fake)

    assert (added.fix_rounds, len(fake.requests), added.report) == (1, 2, f"{REPORT} Run 2.")
    assert FAILING_TEST.name in fake.requests[1].initial_message
    assert "uv run pytest" in fake.requests[1].initial_message
    assert [request.resume for request in fake.requests] == [None, fake.results[0].session_id]
    assert [check.status for check in added.checks] == ["passed"] * 3, added.checks


async def test_checks_still_failing_after_the_cap_are_returned_rather_than_raised(descriptor_only: Path) -> None:
    fake = Agent()

    added = await add_smart_capability(REQUEST, directory=descriptor_only, intelligence=fake)

    assert added.fix_rounds == MAX_FIX_ROUNDS
    assert len(fake.requests) == MAX_FIX_ROUNDS + 1
    assert [check.name for check in added.checks if check.status == "failed"]
    assert added.report == f"{REPORT} Run {MAX_FIX_ROUNDS + 1}."
    assert f"Still failing after {MAX_FIX_ROUNDS} fix rounds" in added.output_message
    assert str(descriptor_only.resolve()) in added.output_message


async def test_cancelling_the_call_while_the_agent_works_cancels_the_agent(descriptor_only: Path) -> None:
    fake = FakeIntelligence(works_forever)
    call = asyncio.create_task(add_smart_capability(REQUEST, directory=descriptor_only, intelligence=fake))
    while not fake.runs:
        await asyncio.sleep(0)

    call.cancel()

    with pytest.raises(asyncio.CancelledError):
        await call
    result = await asyncio.wait_for(fake.runs[0].result(), timeout=5)
    assert result.cancelled


async def test_an_agent_failure_names_the_error_and_the_working_tree(descriptor_only: Path) -> None:
    fake = Agent(error="The agent did not finish within 1800 seconds.")

    with pytest.raises(SmartToolCreatorError) as failure:
        await add_smart_capability(REQUEST, directory=descriptor_only, intelligence=fake)

    message = str(failure.value)
    assert "The agent did not finish within 1800 seconds." in message
    assert "partial edits" in message
    assert str(descriptor_only.resolve()) in message


@pytest.mark.parametrize(("status", "exit_code"), [("passed", 0), ("failed", 1)])
def test_the_cli_prints_the_output_message_and_exits_one_only_when_a_check_is_still_failing(
    monkeypatch: pytest.MonkeyPatch, status: Literal["passed", "failed"], exit_code: int
) -> None:
    check = Check(name="pytest", command=["uv", "run", "pytest"], status=status, output="")
    added = AddedCapability(
        root=Path("/tmp/release-notes"), report=REPORT, checks=[check], fix_rounds=0, output_message=OUTPUT_MESSAGE
    )

    async def fake(*arguments: object, **keywords: object) -> AddedCapability:
        return added

    monkeypatch.setattr("smart_tool_creator.lib.add_smart_capability", fake)

    result = runner.invoke(app, ["add-smart-capability", REQUEST])

    assert (result.exit_code, result.stdout) == (exit_code, f"{OUTPUT_MESSAGE}\n")


@pytest.mark.skipif(
    os.environ.get("SMART_TOOL_CREATOR_LIVE") != "1",
    reason="Runs a real agent through the first installed agent provider; set SMART_TOOL_CREATOR_LIVE=1 to include it.",
)
async def test_live_adds_a_working_capability_to_a_scaffolded_tool(tool: Path) -> None:
    added = await add_smart_capability(
        "A `reverse` capability that takes TEXT and returns it with its words in reverse order, "
        "decided by the model rather than by string manipulation",
        directory=tool,
    )

    assert added.report.strip()
    assert [check.status for check in added.checks if check.status == "failed"] == [], added.checks


class Recorded:
    """Runs the real intelligence and keeps every request and run, so a test can see what resumed what."""

    def __init__(self, intelligence: Intelligence) -> None:
        self.implementation = intelligence.implementation
        self.steering: Steering = intelligence.steering
        self.requests: list[AgentRequest] = []
        self.runs: list[AgentRun] = []
        self._intelligence = intelligence

    def preflight(self) -> None:
        self._intelligence.preflight()

    async def start(self, request: AgentRequest) -> AgentRun:
        self.requests.append(request)
        run = await self._intelligence.start(request)
        self.runs.append(run)
        return run


@pytest.mark.skipif(
    os.environ.get("SMART_TOOL_CREATOR_LIVE") != "1",
    reason="Runs a real agent through the first installed agent provider; set SMART_TOOL_CREATOR_LIVE=1 to include it.",
)
async def test_live_a_fix_round_resumes_the_implementation_session(tool: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    intelligence = Recorded(resolve_intelligence())
    checks = extension._checks
    broken: list[Path] = []

    def break_once(root: Path) -> list[Check]:
        # A bogus import is a real defect with one honest fix, unlike a planted failing test the
        # fix prompt forbids the agent to delete or weaken.
        if not broken:
            broken.append(next((root / "src").rglob("capabilities/*/capability.py")))
            with broken[0].open("a", encoding="utf-8") as handle:
                handle.write(PLANTED_IMPORT)
        return checks(root)

    monkeypatch.setattr(extension, "_checks", break_once)

    added = await add_smart_capability(
        "Add a model-backed capability `greet` that takes a name and returns a one-line greeting",
        directory=tool,
        intelligence=intelligence,
    )

    assert added.fix_rounds >= 1
    assert [check.status for check in added.checks if check.status == "failed"] == [], added.checks
    assert intelligence.runs[0].session_id is not None
    assert intelligence.requests[1].resume == intelligence.runs[0].session_id
    assert PLANTED_IMPORT not in broken[0].read_text(encoding="utf-8")
