"""Drives the reviewers with a fake intelligence and a faked conformance verdict, so no provider is needed."""

import asyncio
from pathlib import Path
import shutil

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, Script
from typer.testing import CliRunner

from smart_tool_creator.capabilities.check_spec_adherence import capability as adherence
from smart_tool_creator.capabilities.check_spec_adherence import checks as checklist
from smart_tool_creator.capabilities.check_spec_adherence.checks import checks_by_id, review_groups
from smart_tool_creator.cli import app
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult
from smart_tool_creator.lib import check_spec_adherence, spec_checks
from smart_tool_creator.schemas import ConformanceReport, SmartToolCreatorError, SpecAdherenceReport

CHECK_COUNT = 17
GROUP_COUNT = 5
SUGGESTION = "Move the formatting out of the CLI and into the library."
OUTPUT_MESSAGE = "The message the library rendered."
SMART_PATHS_CHECK = "genuinely-model-backed"

GROUP_NAMES = ["boundary", "smart-paths", "self-description", "results", "failures"]
CHECK_IDS = [
    "library-holds-every-capability",
    "cli-is-thin",
    "help-comes-from-library",
    "genuinely-model-backed",
    "ai-capabilities-identifiable",
    "no-provider-failure-names-remedy",
    "tool-skill-content",
    "capability-skills-complete",
    "agent-skill-is-thin",
    "manifest-describes-the-tool",
    "context-accepted-as-data",
    "stdout-results-stderr-diagnostics",
    "artifact-location-named",
    "files-outside-install-tree",
    "failure-names-remedy",
    "partial-results-are-failures",
    "prerequisite-failures-match-manifest",
]

runner = CliRunner()


def answers(deviating: set[str] | None = None, skip: set[str] | None = None) -> Script:
    """A reviewer that answers whichever group's checks appear in its message, so one fake serves every reviewer."""

    async def review(run: FakeRun) -> AgentResult:
        findings = [
            {
                "id": identifier,
                "status": "deviates" if identifier in (deviating or set()) else "adheres",
                "evidence": [f"lib.py:1 evidence for {identifier}"],
                "suggestion": SUGGESTION if identifier in (deviating or set()) else "",
            }
            for identifier in _asked(run.request.initial_message)
            if identifier not in (skip or set())
        ]
        return AgentResult(output={"findings": findings})

    return review


class Reviewers(FakeIntelligence):
    """The contract's fake running a reviewer script, counting the preflights it is asked for."""

    def __init__(self, script: Script | None = None) -> None:
        super().__init__(script or answers())
        self.preflights = 0

    @property
    def requests(self) -> list[AgentRequest]:
        return [run.request for run in self.runs]

    def preflight(self) -> None:
        self.preflights += 1


def _asked(prompt: str) -> list[str]:
    return [identifier for identifier in checks_by_id() if f"### {identifier}\n" in prompt]


def _conformance(verdict: str) -> ConformanceReport:
    counts = {"pass": 0 if verdict == "FAIL" else 1, "fail": 1 if verdict == "FAIL" else 0, "skip": 0}
    return ConformanceReport(
        root=Path("/tmp/tool"),
        verdict="FAIL" if verdict == "FAIL" else "PASS",
        counts=counts,
        failed_rules=["descriptor-present"] if verdict == "FAIL" else [],
        rules=[],
        output_message="The kit's own report.",
    )


@pytest.fixture
def descriptor_only(tmp_path: Path) -> Path:
    """A directory that passes detection and nothing else; the kit's verdict is faked."""
    (tmp_path / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    return tmp_path


@pytest.fixture
def passing_kit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adherence, "check_conformance", lambda directory: _conformance("PASS"))


@pytest.fixture
def failing_kit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adherence, "check_conformance", lambda directory: _conformance("FAIL"))


def test_the_checklist_loads_from_markdown_in_the_documented_order_and_the_library_hands_it_back() -> None:
    groups = review_groups()

    assert [group.name for group in groups] == GROUP_NAMES
    assert [check.id for group in groups for check in group.checks] == CHECK_IDS
    assert [check.id for group in spec_checks() for check in group.checks] == CHECK_IDS
    assert (len(CHECK_IDS), len(GROUP_NAMES)) == (CHECK_COUNT, GROUP_COUNT)
    for group in groups:
        assert all(path.strip() for path in group.read_first)
        for check in group.checks:
            assert check.spec_file.endswith(".md")
            assert check.spec.strip()
            assert check.guidance.strip()
    assert "`skills/skill_<capability>.md`" in checks_by_id()["capability-skills-complete"].guidance


def test_a_check_file_no_group_lists_is_refused_by_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "checks"
    shutil.copytree(checklist.CHECKS_ROOT, root)
    stray = root / "boundary" / "stray-check.md"
    stray.write_text("---\nspec_file: structure.md\nspec: A sentence.\n---\n\nBody.\n", encoding="utf-8")
    monkeypatch.setattr(checklist, "CHECKS_ROOT", root)
    review_groups.cache_clear()

    try:
        with pytest.raises(SmartToolCreatorError) as failure:
            review_groups()
        assert "stray-check.md" in str(failure.value)
    finally:
        review_groups.cache_clear()


async def test_an_unknown_check_is_refused_before_the_reviewers_run(descriptor_only: Path) -> None:
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=descriptor_only, checks=["cli-is-thin", "nope"], intelligence=fake)

    message = str(failure.value)
    assert "nope" in message
    assert "cli-is-thin" in message
    assert fake.requests == []
    assert fake.preflights == 0


@pytest.mark.usefixtures("passing_kit")
async def test_every_group_or_only_those_holding_a_selected_check_is_reviewed_and_the_findings_follow_the_checklist(
    descriptor_only: Path,
) -> None:
    fake = Reviewers(answers(deviating={"cli-is-thin"}, skip={"failure-names-remedy"}))

    report = await check_spec_adherence(directory=descriptor_only, intelligence=fake)

    assert len(fake.requests) == GROUP_COUNT
    assert fake.preflights == 1
    for request in fake.requests:
        assert request.workspace is not None
        assert request.workspace.path == descriptor_only.resolve()
        assert "do not create, change, or delete anything in the tool" in request.initial_message
        assert request.output_schema is not None
        assert str(descriptor_only.resolve()) in request.initial_message
    assert [finding.id for finding in report.findings] == list(checks_by_id())
    assert report.deviating == ["cli-is-thin"]
    assert report.counts == {"adheres": 15, "deviates": 1, "not-applicable": 0, "unclear": 1}
    unanswered = next(finding for finding in report.findings if finding.id == "failure-names-remedy")
    assert unanswered.status == "unclear"
    assert unanswered.evidence == [adherence.UNANSWERED]
    deviation = next(finding for finding in report.findings if finding.id == "cli-is-thin")
    assert deviation.spec == checks_by_id()["cli-is-thin"].spec
    assert SUGGESTION in report.output_message
    assert "deviates cli-is-thin" in report.output_message

    selected = Reviewers()
    report = await check_spec_adherence(
        directory=descriptor_only, checks=["cli-is-thin"], model="hydrafusion", intelligence=selected
    )

    assert [(request.model, request.reasoning_effort) for request in selected.requests] == [("hydrafusion", None)]
    assert ([finding.id for finding in report.findings], report.deviating) == (["cli-is-thin"], [])


@pytest.mark.usefixtures("passing_kit")
async def test_the_reviewers_run_at_the_same_time(descriptor_only: Path) -> None:
    # Each reviewer waits for every other to start, which only reviewers running at once can all do.
    together = asyncio.Barrier(GROUP_COUNT)
    review = answers()

    async def waits_for_the_others(run: FakeRun) -> AgentResult:
        await asyncio.wait_for(together.wait(), timeout=5)
        return await review(run)

    report = await check_spec_adherence(directory=descriptor_only, intelligence=Reviewers(waits_for_the_others))

    assert [finding.id for finding in report.findings] == CHECK_IDS


@pytest.mark.usefixtures("passing_kit")
async def test_a_failing_reviewer_is_reported_after_every_other_reviewer_finished(descriptor_only: Path) -> None:
    failed = asyncio.Event()
    finished: list[str] = []
    review = answers()

    async def one_fails(run: FakeRun) -> AgentResult:
        if f"### {SMART_PATHS_CHECK}\n" in run.request.initial_message:
            failed.set()
            return AgentResult(error="The agent did not finish within 900 seconds.")
        await failed.wait()
        result = await review(run)
        finished.append(run.request.initial_message)
        return result

    fake = Reviewers(one_fails)

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=descriptor_only, intelligence=fake)

    assert failure.value.code == "reviewer-failed"
    assert "'smart-paths'" in failure.value.message
    assert "The agent did not finish within 900 seconds." in failure.value.message
    assert len(fake.runs) == GROUP_COUNT
    assert len(finished) == GROUP_COUNT - 1


@pytest.mark.usefixtures("failing_kit")
async def test_a_failing_kit_stops_before_any_reviewer_runs(descriptor_only: Path) -> None:
    fake = Reviewers()

    report = await check_spec_adherence(directory=descriptor_only, intelligence=fake)

    assert fake.requests == []
    assert report.findings == []
    assert report.deviating == []
    assert report.conformance.verdict == "FAIL"
    assert "The kit's own report." in report.output_message
    assert "Fix the failing rules above and run check-spec-adherence again." in report.output_message


@pytest.mark.parametrize(("deviating", "exit_code"), [([], 0), (["cli-is-thin"], 1)])
def test_the_cli_prints_the_message_and_exits_one_only_when_a_check_deviates(
    monkeypatch: pytest.MonkeyPatch, deviating: list[str], exit_code: int
) -> None:
    report = SpecAdherenceReport(
        root=Path("/tmp/tool"),
        conformance=_conformance("PASS"),
        findings=[],
        counts={"adheres": CHECK_COUNT - len(deviating), "deviates": len(deviating), "not-applicable": 0, "unclear": 0},
        deviating=deviating,
        output_message=OUTPUT_MESSAGE,
    )

    async def fake(*arguments: object, **keywords: object) -> SpecAdherenceReport:
        return report

    monkeypatch.setattr("smart_tool_creator.lib.check_spec_adherence", fake)

    result = runner.invoke(app, ["check-spec-adherence"])

    assert (result.exit_code, result.stdout) == (exit_code, f"{OUTPUT_MESSAGE}\n")
