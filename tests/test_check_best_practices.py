"""Drives the best practice reviewers with a fake intelligence, so no provider is needed."""

import asyncio
from pathlib import Path

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, Script
from typer.testing import CliRunner

from smart_tool_creator.capabilities.check_best_practices import capability as practices
from smart_tool_creator.capabilities.check_best_practices.checks import best_practice_checks
from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.capabilities.review import reviewers
from smart_tool_creator.capabilities.review.checklist import load_checklist, reviewer_runs
from smart_tool_creator.cli import app
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult
from smart_tool_creator.lib import best_practice_checks as library_best_practice_checks
from smart_tool_creator.lib import check_best_practices
from smart_tool_creator.schemas import BestPracticesReport, PracticeCheck, SmartToolCreatorError

SUGGESTION = "Move the default model to the current release of its family."
OUTPUT_MESSAGE = "The message the library rendered."
SHARED_REVIEWER = "models-and-sdks"
CHECK_IDS = [
    "current-models",
    "current-sdks",
    "cross-platform",
    "low-minimums",
    "accessible-requirements",
    "user-facing-area",
    "scales-with-models",
]
SHARED = CHECK_IDS[:2]
RUN_COUNT = 6

runner = CliRunner()


def answers(suggested: set[str] | None = None, skip: set[str] | None = None) -> Script:
    """A reviewer that answers whichever checks appear in its message, so one fake serves every reviewer."""

    async def review(run: FakeRun) -> AgentResult:
        findings = [
            {
                "id": identifier,
                "status": "suggestion" if identifier in (suggested or set()) else "good",
                "summary": f"The summary of {identifier}.",
                "evidence": [f"https://example.com/models read 2026-12-02 for {identifier}"],
                "suggestion": SUGGESTION if identifier in (suggested or set()) else "",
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
    return [check.id for check in best_practice_checks() if f"### {check.id}\n" in prompt]


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    root = tmp_path / "tool"
    root.mkdir()
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    return root


def test_the_checklist_loads_in_its_order_falls_into_six_reviewer_runs_and_shares_no_id_with_spec_adherence() -> None:
    checks = best_practice_checks()
    runs = reviewer_runs(checks)

    assert [check.id for check in checks] == CHECK_IDS
    assert [check.id for check in library_best_practice_checks()] == CHECK_IDS
    assert len(runs) == RUN_COUNT
    assert [[check.id for check in run] for run in runs] == [SHARED] + [[identifier] for identifier in CHECK_IDS[2:]]
    for check in checks:
        assert check.reviewer == (SHARED_REVIEWER if check.id in SHARED else check.id)
        assert check.practice.strip()
        assert check.why.strip()
        assert "\n## Look at\n" in check.guidance
    assert not {check.id for check in checks} & {check.id for check in spec_checks()}


@pytest.mark.parametrize("missing", ["title", "why", "practice", "skip_when"])
def test_a_check_without_a_field_a_person_reads_is_refused(tmp_path: Path, missing: str) -> None:
    fields = {"title": "A practice", "practice": "Do it.", "why": "It helps.", "skip_when": "Skip it when not."}
    header = "".join(f"{key}: {value}\n" for key, value in fields.items() if key != missing)
    (tmp_path / "broken.md").write_text(
        f"---\norder: 1\n{header}---\n\n## Look at\n\n- The README.\n", encoding="utf-8"
    )

    with pytest.raises(SmartToolCreatorError) as failure:
        load_checklist(tmp_path, PracticeCheck)

    assert failure.value.code == "checklist-check-invalid"
    assert missing in failure.value.message


async def test_an_unknown_check_is_refused_before_anything_runs(tool: Path) -> None:
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_best_practices(directory=tool, checks=["library-first"], intelligence=fake)

    assert failure.value.code == "unknown-check"
    assert "current-models" in failure.value.remedy
    assert (fake.requests, fake.preflights) == ([], 0)


async def test_every_reviewer_run_or_only_those_holding_a_selected_check_is_reviewed_in_the_checklist_s_order(
    tool: Path,
) -> None:
    fake = Reviewers(answers(suggested={"current-sdks"}, skip={"scales-with-models"}))

    report = await check_best_practices(directory=tool, intelligence=fake)

    assert len(fake.requests) == RUN_COUNT
    assert fake.preflights == 1
    for request in fake.requests:
        assert request.workspace is not None
        assert request.workspace.path == tool.resolve()
        assert "do not create, change, or delete anything in the tool" in request.initial_message
        assert "the date you read it" in request.initial_message
        assert request.timeout_seconds is None
        assert request.output_schema is not None
        assert request.output_schema["properties"]["findings"]["items"]["properties"]["status"]["enum"] == list(
            practices.STATUSES
        )
    assert [finding.id for finding in report.findings] == CHECK_IDS
    assert report.suggestions == ["current-sdks"]
    assert report.counts == {"good": 5, "suggestion": 1, "not-applicable": 0, "unclear": 1}
    unanswered = report.findings[-1]
    assert (unanswered.status, unanswered.evidence) == ("unclear", [reviewers.UNANSWERED])
    suggestion = report.findings[1]
    check = best_practice_checks()[1]
    assert (suggestion.practice, suggestion.title, suggestion.why, suggestion.skip_when) == (
        check.practice,
        check.title,
        check.why,
        check.skip_when,
    )
    message = report.output_message
    assert message.startswith(f"Best practices review of {tool.resolve()}\n\nFor the calling agent: ")
    assert "Nothing listed here is required" in message
    assert "Summary: 1 optional suggestion.\n" in message
    assert "Required:" not in message
    assert message.index("Optional:") < message.index("Already fine:") < message.index("Next:")
    assert f"  1. {check.title} (current-sdks)\n     Problem: The summary of current-sdks.\n" in message
    assert f"     Suggestion: {SUGGESTION}\n     Why: {check.why}\n     When to skip: {check.skip_when}\n" in message
    assert message.endswith("Next: no required fixes. Weigh the suggestions; none is required.")

    selected = Reviewers()
    report = await check_best_practices(
        directory=tool, checks=["cross-platform", "current-models"], timeout_seconds=600, intelligence=selected
    )

    assert [_asked(request.initial_message) for request in selected.requests] == [
        ["current-models"],
        ["cross-platform"],
    ]
    assert [request.timeout_seconds for request in selected.requests] == [600, 600]
    assert [finding.id for finding in report.findings] == ["current-models", "cross-platform"]
    assert report.output_message.endswith("Next: nothing to fix.")


async def test_no_more_reviewer_runs_go_at_once_than_the_limit_allows(tool: Path) -> None:
    working = most = 0
    review = answers()

    async def counted(run: FakeRun) -> AgentResult:
        nonlocal working, most
        working += 1
        most = max(most, working)
        await asyncio.sleep(0.02)
        working -= 1
        return await review(run)

    await check_best_practices(directory=tool, max_parallel_reviews=2, intelligence=Reviewers(counted))

    assert most == 2


async def test_a_status_of_another_tier_is_refused(tool: Path) -> None:
    async def adheres(run: FakeRun) -> AgentResult:
        finding = {"id": "cross-platform", "status": "adheres", "summary": "Fine.", "evidence": [], "suggestion": ""}
        return AgentResult(output={"findings": [finding]})

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_best_practices(directory=tool, checks=["cross-platform"], intelligence=Reviewers(adheres))

    assert failure.value.code == "reviewer-answer-invalid"
    assert failure.value.remedy == "Run check-best-practices again."


@pytest.mark.parametrize("suggestions", [[], ["current-models"]])
def test_the_cli_prints_the_message_and_exits_zero_whatever_it_suggests(
    monkeypatch: pytest.MonkeyPatch, suggestions: list[str]
) -> None:
    report = BestPracticesReport(
        root=Path("/tmp/tool"),
        findings=[],
        counts={"good": len(CHECK_IDS) - len(suggestions), "suggestion": len(suggestions)},
        suggestions=suggestions,
        output_message=OUTPUT_MESSAGE,
    )
    received: dict[str, object] = {}

    async def fake(**keywords: object) -> BestPracticesReport:
        received.update(keywords)
        return report

    monkeypatch.setattr("smart_tool_creator.lib.check_best_practices", fake)

    result = runner.invoke(
        app, ["check-best-practices", "--check", "current-models", "--max-parallel-reviews", "3", "--timeout", "600"]
    )

    assert (result.exit_code, result.stdout) == (0, f"{OUTPUT_MESSAGE}\n")
    assert (received["checks"], received["max_parallel_reviews"], received["timeout_seconds"]) == (
        ["current-models"],
        3,
        600,
    )


def test_the_cli_refuses_a_time_limit_below_one_as_bad_usage() -> None:
    result = runner.invoke(app, ["check-best-practices", "--timeout", "0"])

    assert result.exit_code == 2
