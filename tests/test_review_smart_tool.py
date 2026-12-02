"""Drives the combined review with a fake intelligence and a faked kit, so no provider or network is needed."""

import asyncio
from pathlib import Path

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, Script
from typer.testing import CliRunner

from smart_tool_creator.capabilities.check_best_practices.checks import best_practice_checks
from smart_tool_creator.capabilities.check_conformance import capability as conformance
from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.cli import app
from smart_tool_creator.intelligence.schemas import AgentResult
from smart_tool_creator.lib import review_smart_tool
from smart_tool_creator.schemas import (
    ConformanceReport,
    ConformanceRule,
    SmartToolCreatorError,
    SmartToolReview,
    Tier,
)

SPEC_IDS = [check.id for check in spec_checks()]
PRACTICE_IDS = [check.id for check in best_practice_checks()]
RUN_COUNT = 13
FAILING_RULE = ConformanceRule(
    id="descriptor-present", status="FAIL", spec="A tool carries a descriptor.", detail="No smart-tool.json."
)
OUTPUT_MESSAGE = "The message the library rendered."

runner = CliRunner()


def answers(flagged: set[str] | None = None, failing: str | None = None) -> Script:
    """A reviewer of either tier: `flagged` checks deviate or get a suggestion, and a run asked `failing` fails."""

    async def review(run: FakeRun) -> AgentResult:
        asked = _asked(run.request.initial_message)
        if failing in asked:
            return AgentResult(error="The agent did not finish within 900 seconds.")
        findings = []
        for identifier in asked:
            spec = identifier in SPEC_IDS
            flag = identifier in (flagged or set())
            findings.append(
                {
                    "id": identifier,
                    "status": ("deviates" if spec else "suggestion") if flag else ("adheres" if spec else "good"),
                    "summary": f"The summary of {identifier}.",
                    "evidence": [f"lib.py:1 evidence for {identifier}"],
                    "suggestion": f"Change {identifier}." if flag else "",
                }
            )
        return AgentResult(output={"findings": findings})

    return review


class Reviewers(FakeIntelligence):
    def __init__(self, script: Script | None = None, refuses: bool = False) -> None:
        super().__init__(script or answers())
        self.preflights = 0
        self.refuses = refuses

    def preflight(self) -> None:
        self.preflights += 1
        if self.refuses:
            raise SmartToolCreatorError(code="not-signed-in", message="Not signed in.", remedy="Sign in.")

    @property
    def asked(self) -> list[str]:
        return sorted(identifier for run in self.runs for identifier in _asked(run.request.initial_message))


class Kit:
    """The conformance kit, faked: it records each run and returns the verdict it was given."""

    def __init__(self, verdict: str = "PASS") -> None:
        self.verdict = verdict
        self.runs: list[Path] = []

    def __call__(self, directory: Path | None = None, timeout: float = 0) -> ConformanceReport:
        assert directory is not None
        self.runs.append(directory)
        failed = self.verdict == "FAIL"
        return ConformanceReport(
            root=directory,
            verdict="FAIL" if failed else "PASS",
            counts={"pass": 17, "fail": int(failed), "skip": 0},
            failed_rules=[FAILING_RULE.id] if failed else [],
            rules=[FAILING_RULE] if failed else [],
            output_message="The kit's own report.",
        )


def _asked(prompt: str) -> list[str]:
    return [identifier for identifier in SPEC_IDS + PRACTICE_IDS if f"### {identifier}\n" in prompt]


@pytest.fixture
def tool(tmp_path: Path) -> Path:
    root = tmp_path / "tool"
    root.mkdir()
    (root / "smart-tool.json").write_text('{"smart_tool_format": 1}', encoding="utf-8")
    return root


@pytest.fixture
def kit(monkeypatch: pytest.MonkeyPatch) -> Kit:
    fake = Kit()
    monkeypatch.setattr(conformance, "check_conformance", fake)
    return fake


@pytest.mark.parametrize(
    ("tiers", "checks", "kit_runs", "asked"),
    [
        (None, None, True, sorted(SPEC_IDS + PRACTICE_IDS)),
        (["spec-adherence"], None, False, sorted(SPEC_IDS)),
        (["best-practices", "conformance"], None, True, sorted(PRACTICE_IDS)),
        (["conformance"], None, True, []),
        (None, ["current-models", "library-first"], False, ["current-models", "library-first"]),
        (["conformance", "spec-adherence"], ["is-smart"], True, ["is-smart"]),
        (["spec-adherence", "best-practices"], ["is-smart"], False, ["is-smart"]),
    ],
)
async def test_the_kit_and_exactly_the_selected_checks_run(
    tool: Path, kit: Kit, tiers: list[Tier] | None, checks: list[str] | None, kit_runs: bool, asked: list[str]
) -> None:
    fake = Reviewers()

    review = await review_smart_tool(directory=tool, tiers=tiers, checks=checks, intelligence=fake)

    assert (bool(kit.runs), fake.asked) == (kit_runs, asked)
    assert fake.preflights == (1 if asked else 0)
    assert (review.conformance is not None) == kit_runs
    assert (review.spec_adherence is not None) == any(identifier in SPEC_IDS for identifier in asked)
    assert (review.best_practices is not None) == any(identifier in PRACTICE_IDS for identifier in asked)
    assert (review.incomplete, review.failed) == ([], False)
    if review.spec_adherence is not None:
        assert [finding.id for finding in review.spec_adherence.findings] == [
            identifier for identifier in SPEC_IDS if identifier in asked
        ]
    if tiers is None and checks is None:
        assert len(fake.runs) == RUN_COUNT
        assert review.output_message.endswith("Next: nothing to fix.")


@pytest.mark.parametrize(
    ("tiers", "checks", "code"),
    [
        (None, ["library-first", "nope"], "unknown-check"),
        (["spec-adherence"], ["current-models"], "check-tier-not-selected"),
        (["conformance"], ["library-first"], "check-tier-not-selected"),
        ([], None, "no-tiers-selected"),
        (None, [], "no-checks-selected"),
    ],
)
async def test_a_selection_that_cannot_run_is_refused_before_the_kit_or_a_reviewer(
    tool: Path, kit: Kit, tiers: list[Tier] | None, checks: list[str] | None, code: str
) -> None:
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as failure:
        await review_smart_tool(directory=tool, tiers=tiers, checks=checks, intelligence=fake)

    assert failure.value.code == code
    assert (kit.runs, fake.runs, fake.preflights) == ([], [], 0)
    if code == "unknown-check":
        assert "library-first" in failure.value.remedy
        assert "current-models" in failure.value.remedy


async def test_the_provider_preflight_runs_before_the_kit(tool: Path, kit: Kit) -> None:
    fake = Reviewers(refuses=True)

    with pytest.raises(SmartToolCreatorError) as failure:
        await review_smart_tool(directory=tool, intelligence=fake)

    assert failure.value.code == "not-signed-in"
    assert (kit.runs, fake.runs) == ([], [])


async def test_a_failing_kit_is_a_gate_no_reviewer_passes(tool: Path, kit: Kit) -> None:
    kit.verdict = "FAIL"
    fake = Reviewers()

    review = await review_smart_tool(directory=tool, intelligence=fake)

    assert fake.runs == []
    assert (review.spec_adherence, review.best_practices, review.failed) == (None, None, True)
    assert review.conformance is not None
    assert review.conformance.verdict == "FAIL"
    assert "Summary: 1 required fix, 0 optional suggestions. Conformance kit: FAIL (1 of 18 rules failed)." in (
        review.output_message
    )
    assert (
        f"  1. {FAILING_RULE.id} (conformance kit)\n     Problem: {FAILING_RULE.detail}\n"
        f"     Why it matters: {FAILING_RULE.spec}"
    ) in review.output_message
    assert "No reviewer ran" in review.output_message
    assert review.output_message.endswith("Next: fix the failing rules, then run review-smart-tool again.")


async def test_both_reviewer_tiers_share_one_limit(tool: Path, kit: Kit) -> None:
    working = most = 0
    review = answers()

    async def counted(run: FakeRun) -> AgentResult:
        nonlocal working, most
        working += 1
        most = max(most, working)
        await asyncio.sleep(0.02)
        working -= 1
        return await review(run)

    fake = Reviewers(counted)

    await review_smart_tool(directory=tool, max_parallel_reviews=3, intelligence=fake)

    assert (most, len(fake.runs)) == (3, RUN_COUNT)


async def test_deviations_come_before_suggestions_and_only_deviations_fail_the_review(tool: Path, kit: Kit) -> None:
    review = await review_smart_tool(
        directory=tool, intelligence=Reviewers(answers(flagged={"library-first", "current-models"}))
    )

    message = review.output_message
    assert review.failed
    assert message.startswith(f"Review of {tool.resolve()}\n\nFor the calling agent: present this in plain words.")
    assert "Summary: 1 required fix, 1 optional suggestion. Conformance kit: PASS (17 rules)." in message
    assert (
        message.index("For the calling agent")
        < message.index("Summary:")
        < message.index("Required:")
        < message.index("Optional:")
        < message.index("Already fine:")
        < message.index("Next:")
    )
    assert "  1. Everything works from the library (library-first)\n     Problem: The summary of library-first." in message
    assert "     Fix: Change library-first." in message
    assert "  1. Default models are current (current-models)\n     Problem: The summary of current-models." in message
    assert "     Suggestion: Change current-models." in message
    assert not any(quote.sentence in message for check in spec_checks() for quote in check.spec)
    assert message.endswith("Next: fix the required items, then run review-smart-tool again with --check for each of: library-first.")

    suggested = await review_smart_tool(directory=tool, intelligence=Reviewers(answers(flagged={"current-models"})))

    assert not suggested.failed
    assert suggested.output_message.endswith("Next: no required fixes. Weigh the suggestions; none is required.")


async def test_a_tier_that_fails_leaves_the_other_s_report_and_names_itself(tool: Path, kit: Kit) -> None:
    review = await review_smart_tool(directory=tool, intelligence=Reviewers(answers(failing="cross-platform")))

    assert review.spec_adherence is not None
    assert [finding.id for finding in review.spec_adherence.findings] == SPEC_IDS
    assert review.best_practices is None
    assert [(entry.tier, entry.code) for entry in review.incomplete] == [("best-practices", "reviewer-failed")]
    assert review.incomplete[0].remedy == "Run check-best-practices again."
    assert review.failed
    message = review.output_message
    assert message.index("Already fine:") < message.index("Did not finish:") < message.index("Next:")
    assert "  1. best-practices (reviewer-failed)\n     Problem: The reviewer of 'cross-platform'" in message
    assert "     Fix: Run check-best-practices again." in message
    assert message.endswith("--tier for each of: best-practices.")


async def test_a_review_where_nothing_finished_raises(tool: Path) -> None:
    fake = Reviewers(answers(failing="library-first"))

    with pytest.raises(SmartToolCreatorError) as failure:
        await review_smart_tool(directory=tool, checks=["library-first"], intelligence=fake)

    assert failure.value.code == "reviewer-failed"


@pytest.mark.parametrize(("failed", "exit_code"), [(False, 0), (True, 1)])
def test_the_cli_passes_tiers_and_checks_and_exits_one_only_when_the_review_failed(
    monkeypatch: pytest.MonkeyPatch, failed: bool, exit_code: int
) -> None:
    review = SmartToolReview(
        root=Path("/tmp/tool"),
        conformance=None,
        spec_adherence=None,
        best_practices=None,
        incomplete=[],
        failed=failed,
        output_message=OUTPUT_MESSAGE,
    )
    received: dict[str, object] = {}

    async def fake(**keywords: object) -> SmartToolReview:
        received.update(keywords)
        return review

    monkeypatch.setattr("smart_tool_creator.lib.review_smart_tool", fake)

    result = runner.invoke(
        app,
        ["review-smart-tool", "--tier", "conformance", "--tier", "best-practices", "--check", "current-models"],
    )

    assert (result.exit_code, result.stdout) == (exit_code, f"{OUTPUT_MESSAGE}\n")
    assert (received["tiers"], received["checks"]) == (["conformance", "best-practices"], ["current-models"])


def test_the_cli_refuses_a_tier_that_is_not_one_as_bad_usage() -> None:
    result = runner.invoke(app, ["review-smart-tool", "--tier", "nope"])

    assert result.exit_code == 2
