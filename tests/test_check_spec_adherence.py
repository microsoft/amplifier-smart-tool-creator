"""Drives the reviewers with a fake intelligence, so no provider is needed."""

import asyncio
import contextlib
from pathlib import Path
import re

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, Script
from typer.testing import CliRunner

from smart_tool_creator.capabilities.check_conformance import capability as conformance
from smart_tool_creator.capabilities.check_spec_adherence import capability as adherence
from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.capabilities.review import reviewers
from smart_tool_creator.capabilities.review.checklist import load_checklist, reviewer_runs
from smart_tool_creator.cli import app
from smart_tool_creator.intelligence.schemas import AgentRequest, AgentResult
from smart_tool_creator.lib import check_spec_adherence
from smart_tool_creator.lib import spec_checks as library_spec_checks
from smart_tool_creator.schemas import (
    DEFAULT_MAX_PARALLEL_REVIEWS,
    SmartToolCreatorError,
    SpecAdherenceReport,
    SpecCheck,
)

SUGGESTION = "Move the formatting out of the CLI and into the library."
OUTPUT_MESSAGE = "The message the library rendered."
SHARED_REVIEWER = "minor"
CHECK_IDS = [
    "library-first",
    "is-smart",
    "context-as-data",
    "stdout-and-stderr",
    "state-changes-are-clear",
    "actions-and-next-steps",
    "capability-help",
    "smart-capabilities-clear",
    "unconfigured-smarts-fail",
    "says-what-it-is-for",
]
SHARED = CHECK_IDS[6:]
RUN_COUNT = 7
GUIDANCE = "## What to decide\n\nWhether it holds.\n\n## Look at\n\n- `lib.py`\n"
SPEC = "spec:\n  - file: structure.md\n    sentence: A sentence.\n"
HEADER = f"title: A check\nwhy: It matters.\n{SPEC}"
SCRATCH = re.compile(r"Your scratch directory is (.+?)\. Clone")

runner = CliRunner()


def answers(deviating: set[str] | None = None, skip: set[str] | None = None) -> Script:
    """A reviewer that answers whichever checks appear in its message, so one fake serves every reviewer."""

    async def review(run: FakeRun) -> AgentResult:
        findings = [
            {
                "id": identifier,
                "status": "deviates" if identifier in (deviating or set()) else "adheres",
                "summary": f"The summary of {identifier}.",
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


class Concurrency:
    """Counts the reviewers working at once, each holding its place until the others had a chance to start."""

    def __init__(self) -> None:
        self.working = 0
        self.most = 0

    def script(self) -> Script:
        review = answers()

        async def counted(run: FakeRun) -> AgentResult:
            self.working += 1
            self.most = max(self.most, self.working)
            await asyncio.sleep(0.02)
            self.working -= 1
            return await review(run)

        return counted


def _asked(prompt: str) -> list[str]:
    return [check.id for check in spec_checks() if f"### {check.id}\n" in prompt]


def _scratch(prompt: str) -> Path:
    match = SCRATCH.search(prompt)
    assert match is not None
    return Path(match.group(1))


def _write_check(directory: Path, identifier: str, order: int, header: str = HEADER, body: str = GUIDANCE) -> None:
    directory.mkdir(exist_ok=True)
    (directory / f"{identifier}.md").write_text(f"---\norder: {order}\n{header}---\n\n{body}", encoding="utf-8")


def _files(root: Path) -> dict[Path, bytes]:
    return {path.relative_to(root): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    """A directory that passes detection, with a few files a reviewer must leave alone."""
    root = tmp_path / "tool"
    (root / "src").mkdir(parents=True)
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    (root / "src" / "lib.py").write_text("def capability() -> str:\n    return 'done'\n", encoding="utf-8")
    return root


def test_the_checklist_loads_from_markdown_in_its_order_and_falls_into_seven_reviewer_runs() -> None:
    checks = spec_checks()
    runs = reviewer_runs(checks)

    assert [check.id for check in checks] == CHECK_IDS
    assert [check.id for check in library_spec_checks()] == CHECK_IDS
    assert len(runs) == RUN_COUNT
    assert [[check.id for check in run] for run in runs] == [[identifier] for identifier in CHECK_IDS[:6]] + [SHARED]
    for check in checks:
        assert check.reviewer == (SHARED_REVIEWER if check.id in SHARED else check.id)
        assert check.spec
        assert all(quote.file.endswith(".md") and quote.sentence.strip() for quote in check.spec)
        assert "\n## Look at\n" in check.guidance


def test_a_checklist_is_read_flat_in_the_order_its_frontmatter_declares(tmp_path: Path) -> None:
    _write_check(tmp_path, "alpha", 3)
    _write_check(tmp_path, "beta", 1, header=f"reviewer: pair\n{HEADER}")
    _write_check(tmp_path, "gamma", 2)
    _write_check(tmp_path, "delta", 4, header=f"reviewer: pair\n{HEADER}")

    checks = load_checklist(tmp_path, SpecCheck)

    assert [check.id for check in checks] == ["beta", "gamma", "alpha", "delta"]
    assert [[check.id for check in run] for run in reviewer_runs(checks)] == [["beta", "delta"], ["gamma"], ["alpha"]]
    assert checks[0].guidance == GUIDANCE.strip()
    assert [(quote.file, quote.sentence) for quote in checks[0].spec] == [("structure.md", "A sentence.")]


@pytest.mark.parametrize(
    ("header", "body", "code"),
    [
        (HEADER, "## What to decide\n\nWhether it holds.\n", "checklist-check-without-look-at"),
        (HEADER, "", "checklist-check-without-guidance"),
        (f"id: other\n{HEADER}", GUIDANCE, "checklist-check-invalid"),
        (f"spec_file: structure.md\n{HEADER}", GUIDANCE, "checklist-check-invalid"),
        ("title: A check\nwhy: It matters.\nspec: []\n", GUIDANCE, "checklist-check-invalid"),
        (f"why: It matters.\n{SPEC}", GUIDANCE, "checklist-check-invalid"),
        (f"title: A check\n{SPEC}", GUIDANCE, "checklist-check-invalid"),
        (f"reviewer: alpha\n{HEADER}", GUIDANCE, "checklist-reviewer-is-a-check"),
    ],
)
def test_a_check_file_the_checklist_cannot_hold_is_refused_by_name(
    tmp_path: Path, header: str, body: str, code: str
) -> None:
    _write_check(tmp_path, "alpha", 1)
    _write_check(tmp_path, "broken", 2, header=header, body=body)

    with pytest.raises(SmartToolCreatorError) as failure:
        load_checklist(tmp_path, SpecCheck)

    assert failure.value.code == code
    assert "broken" in failure.value.message
    assert failure.value.remedy


def test_a_repeated_order_and_anything_but_flat_check_files_are_refused(tmp_path: Path) -> None:
    _write_check(tmp_path / "orders", "alpha", 1)
    _write_check(tmp_path / "orders", "beta", 1)
    _write_check(tmp_path / "nested", "alpha", 1)
    _write_check(tmp_path / "nested" / "group", "beta", 2)

    with pytest.raises(SmartToolCreatorError) as repeated:
        load_checklist(tmp_path / "orders", SpecCheck)
    with pytest.raises(SmartToolCreatorError) as nested:
        load_checklist(tmp_path / "nested", SpecCheck)

    assert (repeated.value.code, "'alpha'" in repeated.value.message) == ("checklist-order-repeated", True)
    assert (nested.value.code, "group" in nested.value.message) == ("checklist-not-flat", True)


async def test_an_unknown_check_or_no_room_or_time_for_a_reviewer_is_refused_before_anything_runs(tool: Path) -> None:
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as unknown:
        await check_spec_adherence(directory=tool, checks=["library-first", "nope"], intelligence=fake)
    with pytest.raises(SmartToolCreatorError) as no_room:
        await check_spec_adherence(directory=tool, max_parallel_reviews=0, intelligence=fake)
    with pytest.raises(SmartToolCreatorError) as no_time:
        await check_spec_adherence(directory=tool, timeout_seconds=0, intelligence=fake)

    assert (unknown.value.code, "nope" in unknown.value.message) == ("unknown-check", True)
    assert "library-first" in unknown.value.remedy
    assert no_room.value.code == "max-parallel-reviews-invalid"
    assert (no_time.value.code, "1 second or more" in no_time.value.remedy) == ("invalid-timeout", True)
    assert fake.requests == []
    assert fake.preflights == 0


async def test_every_reviewer_run_or_only_those_holding_a_selected_check_is_reviewed_in_the_checklist_s_order(
    tool: Path,
) -> None:
    fake = Reviewers(answers(deviating={"library-first"}, skip={"says-what-it-is-for"}))

    report = await check_spec_adherence(directory=tool, intelligence=fake)

    assert len(fake.requests) == RUN_COUNT
    assert fake.preflights == 1
    for request in fake.requests:
        assert request.workspace is not None
        assert request.workspace.path == tool.resolve()
        assert "do not create, change, or delete anything in the tool" in request.initial_message
        assert str(tool.resolve()) in request.initial_message
        assert request.output_schema is not None
        assert request.timeout_seconds is None
        for check in spec_checks():
            if f"### {check.id}\n" in request.initial_message:
                assert check.spec[0].sentence in request.initial_message
    assert [finding.id for finding in report.findings] == CHECK_IDS
    assert report.deviating == ["library-first"]
    assert report.counts == {"adheres": 8, "deviates": 1, "not-applicable": 0, "unclear": 1}
    unanswered = next(finding for finding in report.findings if finding.id == "says-what-it-is-for")
    assert (unanswered.status, unanswered.evidence) == ("unclear", [reviewers.UNANSWERED])
    assert unanswered.summary == reviewers.UNANSWERED_SUMMARY
    deviation = report.findings[0]
    check = spec_checks()[0]
    assert (deviation.spec, deviation.title, deviation.why) == (check.spec, check.title, check.why)
    assert deviation.summary == "The summary of library-first."
    message = report.output_message
    assert message.startswith(f"Spec adherence review of {tool.resolve()}\n\nFor the calling agent: ")
    assert "Summary: 1 required fix. Conformance kit: not run" in message
    assert "Optional:" not in message
    assert (
        message.index("Summary:")
        < message.index("Required:")
        < message.index("Already fine:")
        < message.index("Could not decide")
        < message.index("Next:")
    )
    assert f"  1. {check.title} (library-first)\n     Problem: The summary of library-first.\n" in message
    assert f"     Fix: {SUGGESTION}\n     Why it matters: {check.why}\n" in message
    assert "     Evidence: lib.py:1 evidence for library-first" in message
    assert "The tool says what it is for (says-what-it-is-for): The reviewer did not answer this check." in message
    assert not any(quote.sentence in message for finding in spec_checks() for quote in finding.spec)
    assert "--check for each of: library-first" in message

    selected = Reviewers()
    report = await check_spec_adherence(
        directory=tool,
        checks=["says-what-it-is-for", "library-first", "capability-help"],
        model="hydrafusion",
        timeout_seconds=600,
        intelligence=selected,
    )

    assert [(request.model, request.reasoning_effort) for request in selected.requests] == [("hydrafusion", None)] * 2
    assert [request.timeout_seconds for request in selected.requests] == [600, 600]
    assert [_asked(request.initial_message) for request in selected.requests] == [
        ["library-first"],
        ["capability-help", "says-what-it-is-for"],
    ]
    assert [finding.id for finding in report.findings] == ["library-first", "capability-help", "says-what-it-is-for"]
    assert report.deviating == []
    assert report.output_message.endswith("Next: nothing to fix.")


@pytest.mark.parametrize("max_parallel_reviews", [1, 2, DEFAULT_MAX_PARALLEL_REVIEWS])
async def test_no_more_reviewer_runs_go_at_once_than_the_limit_allows(tool: Path, max_parallel_reviews: int) -> None:
    concurrency = Concurrency()

    report = await check_spec_adherence(
        directory=tool, max_parallel_reviews=max_parallel_reviews, intelligence=Reviewers(concurrency.script())
    )

    assert concurrency.most == max_parallel_reviews
    assert [finding.id for finding in report.findings] == CHECK_IDS


async def test_tiers_reviewed_together_share_one_limit(tool: Path) -> None:
    concurrency = Concurrency()
    fake = Reviewers(concurrency.script())
    limit = reviewers.parallel_limit(3)
    runs = adherence.preflight(tool, None, fake)

    first, second = await asyncio.gather(
        adherence.review(tool, runs, fake, "some-model", None, limit, None),
        adherence.review(tool, runs, fake, "some-model", None, limit, None),
    )

    assert concurrency.most == 3
    assert len(fake.runs) == 2 * RUN_COUNT
    assert [finding.id for finding in first.findings] == [finding.id for finding in second.findings] == CHECK_IDS


async def test_the_reviewers_run_at_the_same_time_when_the_limit_allows(tool: Path) -> None:
    # Each reviewer waits for every other to start, which only reviewers running at once can all do.
    together = asyncio.Barrier(RUN_COUNT)
    review = answers()

    async def waits_for_the_others(run: FakeRun) -> AgentResult:
        await asyncio.wait_for(together.wait(), timeout=5)
        return await review(run)

    report = await check_spec_adherence(
        directory=tool, max_parallel_reviews=RUN_COUNT, intelligence=Reviewers(waits_for_the_others)
    )

    assert [finding.id for finding in report.findings] == CHECK_IDS


async def test_each_reviewer_has_a_scratch_directory_outside_the_tool_that_is_gone_once_it_ends(tool: Path) -> None:
    before = _files(tool)
    seen: list[tuple[Path, bool]] = []
    review = answers()

    async def clones_into_scratch(run: FakeRun) -> AgentResult:
        scratch = _scratch(run.request.initial_message)
        seen.append((scratch, scratch.is_dir()))
        (scratch / "clone").mkdir()
        (scratch / "clone" / "README.md").write_text("A clone.", encoding="utf-8")
        return await review(run)

    await check_spec_adherence(directory=tool, intelligence=Reviewers(clones_into_scratch))

    scratches = [scratch for scratch, _ in seen]
    assert len(set(scratches)) == RUN_COUNT
    assert all(existed for _, existed in seen)
    assert not any(scratch.exists() for scratch in scratches)
    assert not any(scratch.is_relative_to(tool.resolve()) for scratch in scratches)
    assert _files(tool) == before


async def test_a_failing_reviewer_is_reported_after_every_other_reviewer_finished(tool: Path) -> None:
    failed = asyncio.Event()
    finished: list[str] = []
    scratches: list[Path] = []
    review = answers()

    async def one_fails(run: FakeRun) -> AgentResult:
        scratches.append(_scratch(run.request.initial_message))
        if "### library-first\n" in run.request.initial_message:
            failed.set()
            return AgentResult(error="The agent did not finish within 600 seconds.")
        await failed.wait()
        result = await review(run)
        finished.append(run.request.initial_message)
        return result

    fake = Reviewers(one_fails)

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=tool, intelligence=fake)

    assert failure.value.code == "reviewer-failed"
    assert "'library-first'" in failure.value.message
    assert "The agent did not finish within 600 seconds." in failure.value.message
    assert failure.value.remedy == "Run check-spec-adherence again."
    assert len(fake.runs) == RUN_COUNT
    assert len(finished) == RUN_COUNT - 1
    assert not any(scratch.exists() for scratch in scratches)


async def test_a_reviewer_that_runs_out_of_time_fails_the_review(tool: Path) -> None:
    async def never_answers(run: FakeRun) -> AgentResult:
        """A reviewer that never finishes, stopped at its limit the way every agent provider stops one."""
        timeout = run.request.timeout_seconds
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(timeout):
                await asyncio.Event().wait()
        return AgentResult(error=f"The agent did not finish within {timeout} seconds.")

    fake = Reviewers(never_answers)

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=tool, checks=["library-first"], timeout_seconds=1, intelligence=fake)

    assert [request.timeout_seconds for request in fake.requests] == [1]
    assert failure.value.code == "reviewer-failed"
    assert "The agent did not finish within 1 seconds." in failure.value.message
    assert failure.value.remedy == "Run check-spec-adherence again."


async def test_a_cancelled_review_cancels_its_reviewers_and_removes_their_scratch_directories(tool: Path) -> None:
    started = asyncio.Event()
    scratches: list[Path] = []

    async def works_forever(run: FakeRun) -> AgentResult:
        scratches.append(_scratch(run.request.initial_message))
        started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    fake = Reviewers(works_forever)
    review = asyncio.create_task(check_spec_adherence(directory=tool, checks=["library-first"], intelligence=fake))
    await started.wait()
    review.cancel()

    with pytest.raises(asyncio.CancelledError):
        await review

    assert (await fake.runs[0].result()).cancelled
    assert not scratches[0].exists()


async def test_an_answer_about_a_check_the_reviewer_was_not_given_is_refused(tool: Path) -> None:
    async def strays(run: FakeRun) -> AgentResult:
        finding = {"id": "is-smart", "status": "adheres", "summary": "Fine.", "evidence": [], "suggestion": ""}
        return AgentResult(output={"findings": [finding]})

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=tool, checks=["library-first"], intelligence=Reviewers(strays))

    assert failure.value.code == "reviewer-answered-unknown-checks"
    assert failure.value.message.endswith("not given: is-smart.")


async def test_an_answer_without_a_summary_is_refused_and_the_schema_asks_for_one(tool: Path) -> None:
    async def no_summary(run: FakeRun) -> AgentResult:
        finding = {"id": "is-smart", "status": "adheres", "evidence": [], "suggestion": ""}
        return AgentResult(output={"findings": [finding]})

    fake = Reviewers(no_summary)

    with pytest.raises(SmartToolCreatorError) as failure:
        await check_spec_adherence(directory=tool, checks=["is-smart"], intelligence=fake)

    assert failure.value.code == "reviewer-answer-invalid"
    schema = fake.requests[0].output_schema
    assert schema is not None
    assert "summary" in schema["properties"]["findings"]["items"]["required"]
    assert "`summary`" in fake.requests[0].initial_message


async def test_the_conformance_kit_never_runs(tool: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kit_runs: list[Path | None] = []

    def kit(directory: Path | None = None, timeout: float = 0) -> None:
        kit_runs.append(directory)

    monkeypatch.setattr(conformance, "check_conformance", kit)

    report = await check_spec_adherence(directory=tool, intelligence=Reviewers())

    assert kit_runs == []
    assert "conformance" not in SpecAdherenceReport.model_fields
    assert "check-conformance runs it" in report.output_message


@pytest.mark.parametrize(("deviating", "exit_code"), [([], 0), (["library-first"], 1)])
def test_the_cli_prints_the_message_and_exits_one_only_when_a_check_deviates(
    monkeypatch: pytest.MonkeyPatch, deviating: list[str], exit_code: int
) -> None:
    report = SpecAdherenceReport(
        root=Path("/tmp/tool"),
        findings=[],
        counts={"adheres": len(CHECK_IDS) - len(deviating), "deviates": len(deviating)},
        deviating=deviating,
        output_message=OUTPUT_MESSAGE,
    )
    received: dict[str, object] = {}

    async def fake(**keywords: object) -> SpecAdherenceReport:
        received.update(keywords)
        return report

    monkeypatch.setattr("smart_tool_creator.lib.check_spec_adherence", fake)

    result = runner.invoke(app, ["check-spec-adherence", "--max-parallel-reviews", "2", "--timeout", "600"])

    assert (result.exit_code, result.stdout) == (exit_code, f"{OUTPUT_MESSAGE}\n")
    assert (received["max_parallel_reviews"], received["timeout_seconds"]) == (2, 600)


@pytest.mark.parametrize("option", ["--max-parallel-reviews", "--timeout"])
def test_the_cli_refuses_a_limit_below_one_as_bad_usage(option: str) -> None:
    result = runner.invoke(app, ["check-spec-adherence", option, "0"])

    assert result.exit_code == 2
