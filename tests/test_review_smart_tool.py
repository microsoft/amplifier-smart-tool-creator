"""Drives the combined review with a fake intelligence and a faked kit, so no provider or network is needed."""

import asyncio
from pathlib import Path
import re
import subprocess

import pytest
from test_agent_provider import FakeIntelligence, FakeRun, Script
from typer.testing import CliRunner

from smart_tool_creator.capabilities.check_best_practices.checks import best_practice_checks
from smart_tool_creator.capabilities.check_conformance import capability as conformance
from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.capabilities.review_smart_tool import capability as combined
from smart_tool_creator.cli import app
from smart_tool_creator.core.skill import version
from smart_tool_creator.intelligence.schemas import AgentResult
from smart_tool_creator.lib import review_smart_tool
from smart_tool_creator.schemas import ConformanceReport, ConformanceRule, SmartToolCreatorError, SmartToolReview, Tier

SPEC_IDS = [check.id for check in spec_checks()]
PRACTICE_IDS = [check.id for check in best_practice_checks()]
RUN_COUNT = 13
FAILING_RULE = ConformanceRule(
    id="descriptor-present", status="FAIL", spec="A tool carries a descriptor.", detail="No smart-tool.json."
)
OUTPUT_MESSAGE = "The message the library rendered."

runner = CliRunner()


def answers(
    flagged: set[str] | None = None,
    failing: str | None = None,
    unclear: set[str] | None = None,
    also_seen: dict[str, list[str]] | None = None,
) -> Script:
    """A reviewer of either tier: `flagged` checks deviate or get a suggestion, and a run asked `failing` fails.

    `unclear` checks stay unsettled, and `also_seen` is what a re-review's reviewer reports beside each check.
    """

    async def review(run: FakeRun) -> AgentResult:
        asked = _asked(run.request.initial_message)
        if failing in asked:
            return AgentResult(error="The agent did not finish within 600 seconds.")
        findings = []
        for identifier in asked:
            spec = identifier in SPEC_IDS
            flag = identifier in (flagged or set())
            status = ("deviates" if spec else "suggestion") if flag else ("adheres" if spec else "good")
            finding: dict[str, object] = {
                "id": identifier,
                "status": "unclear" if identifier in (unclear or set()) else status,
                "summary": f"The summary of {identifier}.",
                "evidence": [f"lib.py:1 evidence for {identifier}"],
                "suggestion": f"Change {identifier}." if flag else "",
            }
            if also_seen is not None:
                finding["also_seen"] = also_seen.get(identifier, [])
            findings.append(finding)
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
    assert all(run.request.timeout_seconds is None for run in fake.runs)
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


async def test_a_reviewer_time_limit_below_one_is_refused_before_the_kit_or_a_reviewer(tool: Path, kit: Kit) -> None:
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as failure:
        await review_smart_tool(directory=tool, timeout_seconds=0, intelligence=fake)

    assert failure.value.code == "invalid-timeout"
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


async def test_both_reviewer_tiers_share_one_limit_and_one_time_limit(tool: Path, kit: Kit) -> None:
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

    await review_smart_tool(directory=tool, max_parallel_reviews=3, timeout_seconds=600, intelligence=fake)

    assert (most, len(fake.runs)) == (3, RUN_COUNT)
    assert [run.request.timeout_seconds for run in fake.runs] == [600] * RUN_COUNT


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
    assert (
        "  1. Everything works from the library (library-first)\n     Problem: The summary of library-first." in message
    )
    assert "     Fix: Change library-first." in message
    assert "  1. Default models are current (current-models)\n     Problem: The summary of current-models." in message
    assert "     Suggestion: Change current-models." in message
    assert not any(quote.sentence in message for check in spec_checks() for quote in check.spec)
    assert review.saved_to is not None
    assert message.endswith(
        "Next: fix the required items, then confirm with "
        f"`smart-tool-creator review-smart-tool --directory {tool.resolve()} --previous-review {review.saved_to}`."
    )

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
        [
            "review-smart-tool",
            *("--tier", "conformance", "--tier", "best-practices", "--check", "current-models", "--timeout", "600"),
        ],
    )

    assert (result.exit_code, result.stdout) == (exit_code, f"{OUTPUT_MESSAGE}\n")
    assert (received["tiers"], received["checks"]) == (["conformance", "best-practices"], ["current-models"])
    assert received["timeout_seconds"] == 600


@pytest.mark.parametrize("arguments", [["--tier", "nope"], ["--timeout", "0"]])
def test_the_cli_refuses_a_tier_that_is_not_one_or_a_time_limit_below_one_as_bad_usage(arguments: list[str]) -> None:
    result = runner.invoke(app, ["review-smart-tool", *arguments])

    assert result.exit_code == 2


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *arguments], capture_output=True, text=True, check=True
    ).stdout.strip()


def _commit_all(root: Path) -> str:
    _git(root, "init", "--initial-branch=main")
    _git(root, "add", ".")
    _git(root, "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", "First")
    return _git(root, "rev-parse", "HEAD")


async def _earlier(tool: Path, kit: Kit, script: Script | None = None) -> SmartToolReview:
    """A full review of `tool` to re-review, with the kit's runs forgotten so a test counts only the re-review's."""
    previous = await review_smart_tool(directory=tool, intelligence=Reviewers(script))
    kit.runs.clear()
    return previous


def _schema_properties(run: FakeRun) -> tuple[list[str], list[str]]:
    schema = run.request.output_schema
    assert schema is not None
    items = schema["properties"]["findings"]["items"]
    return list(items["properties"]), items["required"]


def _title(identifier: str) -> str:
    return next(check.title for check in spec_checks() if check.id == identifier)


async def test_every_review_is_saved_for_a_re_review_with_the_commit_it_saw(
    tool: Path, kit: Kit, reviews_directory: Path
) -> None:
    commit = _commit_all(tool)

    review = await review_smart_tool(directory=tool, checks=["is-smart"], intelligence=Reviewers())
    again = await review_smart_tool(directory=tool, checks=["is-smart"], intelligence=Reviewers())

    assert (review.commit, review.creator_version) == (commit, version())
    assert review.saved_to is not None
    assert review.saved_to.parent.parent == reviews_directory
    assert review.saved_to.parent.name.startswith("tool-")
    assert SmartToolReview.model_validate_json(review.saved_to.read_text(encoding="utf-8")) == review
    assert f"Saved to {review.saved_to}." in review.output_message
    assert again.saved_to is not None
    assert (again.saved_to.parent, again.saved_to != review.saved_to) == (review.saved_to.parent, True)


async def test_a_review_that_cannot_be_saved_is_still_returned_and_says_why(
    tool: Path, kit: Kit, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("", encoding="utf-8")
    monkeypatch.setattr(combined, "REVIEWS_DIRECTORY", blocked / "reviews")

    review = await review_smart_tool(
        directory=tool, checks=["library-first"], intelligence=Reviewers(answers(flagged={"library-first"}))
    )

    assert (review.saved_to, review.commit, review.failed) == (None, None, True)
    assert "Could not save this review: " in review.output_message
    assert "Saved to" not in review.output_message
    assert review.output_message.endswith(
        "Next: fix the required items, then run review-smart-tool again with --check for each of: library-first."
    )


async def test_a_re_review_runs_only_the_spec_checks_left_open_never_the_kit_or_best_practices(
    tool: Path, kit: Kit
) -> None:
    previous = await _earlier(tool, kit, answers(flagged={"library-first", "current-models"}, unclear={"is-smart"}))
    fake = Reviewers()

    review = await review_smart_tool(directory=tool, intelligence=fake, previous=previous)

    assert (kit.runs, fake.asked) == ([], ["is-smart", "library-first"])
    assert (review.conformance, review.best_practices, review.failed) == (None, None, False)
    assert review.spec_adherence is not None
    assert [(finding.id, finding.earlier_status, finding.status) for finding in review.spec_adherence.findings] == [
        ("library-first", "deviates", "adheres"),
        ("is-smart", "unclear", "adheres"),
    ]
    message = review.output_message
    assert message.startswith(f"Re-review of {tool.resolve()}\n\nFor the calling agent:")
    assert "\nSummary: 0 required fixes.\n" in message
    assert f"Fixed since the earlier review: {_title('library-first')}, {_title('is-smart')}." in message
    assert "Already fine" not in message
    assert message.endswith("Next: nothing to fix.")


async def test_a_re_review_of_a_failing_kit_runs_only_the_kit_then_points_to_a_full_review(
    tool: Path, kit: Kit
) -> None:
    kit.verdict = "FAIL"
    previous = await _earlier(tool, kit)
    kit.verdict = "PASS"
    fake = Reviewers()

    review = await review_smart_tool(directory=tool, intelligence=fake, previous=previous)

    assert (len(kit.runs), fake.runs, fake.preflights) == (1, [], 0)
    assert (review.spec_adherence, review.best_practices, review.failed) == (None, None, False)
    assert review.output_message.endswith(
        "Next: the conformance kit passes now, so run a full review: "
        f"`smart-tool-creator review-smart-tool --directory {tool.resolve()}`."
    )


async def test_a_re_review_skips_open_checks_no_longer_on_the_checklist_and_names_them(tool: Path, kit: Kit) -> None:
    previous = await _earlier(tool, kit, answers(flagged={"library-first", "is-smart"}))
    assert previous.spec_adherence is not None
    findings = previous.spec_adherence.findings
    findings[1] = findings[1].model_copy(update={"id": "gone-check"})
    fake = Reviewers()

    review = await review_smart_tool(directory=tool, intelligence=fake, previous=previous)

    assert fake.asked == ["library-first"]
    assert "No longer on the checklist, so not re-reviewed: gone-check." in review.output_message


@pytest.mark.parametrize(
    ("earlier", "tiers", "checks", "code"),
    [
        ("another-tool", None, None, "previous-review-other-tool"),
        ("open", ["spec-adherence"], None, "previous-review-with-selection"),
        ("open", None, ["library-first"], "previous-review-with-selection"),
        ("all-adhere", None, None, "nothing-to-re-review"),
        ("left-the-checklist", None, None, "nothing-to-re-review"),
    ],
)
async def test_a_re_review_that_cannot_confirm_anything_is_refused_before_the_kit_or_a_reviewer(
    tool: Path, kit: Kit, earlier: str, tiers: list[Tier] | None, checks: list[str] | None, code: str
) -> None:
    previous = await _earlier(tool, kit, answers(flagged=set() if earlier == "all-adhere" else {"library-first"}))
    findings = previous.spec_adherence.findings if previous.spec_adherence is not None else []
    if earlier == "another-tool":
        previous = previous.model_copy(update={"root": tool.parent})
    if earlier == "left-the-checklist":
        findings[0] = findings[0].model_copy(update={"id": "gone-check"})
    fake = Reviewers()

    with pytest.raises(SmartToolCreatorError) as failure:
        await review_smart_tool(directory=tool, tiers=tiers, checks=checks, intelligence=fake, previous=previous)

    assert failure.value.code == code
    assert (kit.runs, fake.runs, fake.preflights) == ([], [], 0)
    if earlier == "left-the-checklist":
        assert "gone-check" in failure.value.message


async def test_a_re_review_prompt_holds_the_earlier_review_its_commit_and_each_check_s_earlier_finding(
    tool: Path, kit: Kit
) -> None:
    _commit_all(tool)
    first = Reviewers(answers(flagged={"library-first"}))
    previous = await review_smart_tool(directory=tool, intelligence=first)
    read: list[SmartToolReview] = []
    confirm = answers()

    async def reads_the_earlier_review(run: FakeRun) -> AgentResult:
        match = re.search(r"The earlier review is at (.+), as JSON\.", run.request.initial_message)
        assert match is not None
        read.append(SmartToolReview.model_validate_json(Path(match.group(1)).read_text(encoding="utf-8")))
        return await confirm(run)

    fake = Reviewers(reads_the_earlier_review)
    await review_smart_tool(directory=tool, intelligence=fake, previous=previous)

    assert read == [previous]
    prompt = fake.runs[0].request.initial_message
    assert "## This is a re-review" in prompt
    assert f"`git diff {previous.commit}`" in prompt
    assert f"`git log --oneline {previous.commit}..HEAD`" in prompt
    assert "- library-first: deviates. The summary of library-first." in prompt
    assert _schema_properties(fake.runs[0]) == (["id", "status", "summary", "evidence", "suggestion", "also_seen"],) * 2
    for run in first.runs:
        assert "re-review" not in run.request.initial_message
        assert "also_seen" not in run.request.initial_message
        assert "also_seen" not in _schema_properties(run)[0]


async def test_also_seen_has_its_own_section_and_never_fails_a_re_review(tool: Path, kit: Kit) -> None:
    previous = await _earlier(tool, kit, answers(flagged={"library-first"}))
    older = "An older problem the earlier review did not report: cli.py:9"
    fake = Reviewers(answers(also_seen={"library-first": [older]}))

    review = await review_smart_tool(directory=tool, intelligence=fake, previous=previous)

    assert "The tool was not in a git repository at the earlier review" in fake.runs[0].request.initial_message
    assert review.spec_adherence is not None
    assert review.spec_adherence.findings[0].also_seen == [older]
    assert not review.failed
    message = review.output_message
    assert "Required:" not in message
    assert "Also seen, not part of this re-review:" in message
    assert f"  1. {_title('library-first')} (library-first)\n     - {older}" in message
    assert f"Fixed since the earlier review: {_title('library-first')}." in message
    assert message.endswith("Next: nothing to fix.")


async def test_a_re_review_names_the_version_that_made_the_earlier_review_when_it_is_another(
    tool: Path, kit: Kit
) -> None:
    previous = await _earlier(tool, kit, answers(flagged={"library-first"}))
    older = previous.model_copy(update={"creator_version": "0.0.1"})

    same = await review_smart_tool(directory=tool, intelligence=Reviewers(), previous=previous)
    other = await review_smart_tool(directory=tool, intelligence=Reviewers(), previous=older)

    note = f"The earlier review was made by smart-tool-creator 0.0.1, and this is {version()}"
    assert "The earlier review was made by" not in same.output_message
    assert note in other.output_message


async def test_a_problem_still_there_fails_the_re_review_and_points_to_confirming_again(tool: Path, kit: Kit) -> None:
    previous = await _earlier(tool, kit, answers(flagged={"library-first", "is-smart"}))

    review = await review_smart_tool(
        directory=tool, intelligence=Reviewers(answers(flagged={"library-first"})), previous=previous
    )

    assert review.failed
    assert review.saved_to is not None
    assert review.saved_to != previous.saved_to
    message = review.output_message
    assert "Required: problems the earlier review found that are still there" in message
    assert f"Fixed since the earlier review: {_title('is-smart')}." in message
    assert message.endswith(
        "Next: fix the required items, then confirm with "
        f"`smart-tool-creator review-smart-tool --directory {tool.resolve()} --previous-review {review.saved_to}`."
    )


def test_the_cli_reads_the_previous_review_and_passes_it_to_the_library(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    earlier = SmartToolReview(
        root=tmp_path,
        conformance=None,
        spec_adherence=None,
        best_practices=None,
        incomplete=[],
        failed=True,
        output_message=OUTPUT_MESSAGE,
        commit="abc123",
    )
    path = tmp_path / "earlier.json"
    path.write_text(earlier.model_dump_json(), encoding="utf-8")
    received: dict[str, object] = {}

    async def fake(**keywords: object) -> SmartToolReview:
        received.update(keywords)
        return earlier.model_copy(update={"failed": False})

    monkeypatch.setattr("smart_tool_creator.lib.review_smart_tool", fake)

    result = runner.invoke(app, ["review-smart-tool", "--previous-review", str(path)])

    assert (result.exit_code, received["previous"]) == (0, earlier)


@pytest.mark.parametrize(
    ("content", "code"),
    [
        (None, "previous-review-unreadable"),
        ("not json", "previous-review-invalid"),
        ('{"root": 1}', "previous-review-invalid"),
        (f'{{"root": 1, "creator_version": "{version()}"}}', "previous-review-invalid"),
        ('{"root": 1, "creator_version": "0.0.1"}', "previous-review-other-version"),
    ],
)
def test_the_cli_refuses_a_previous_review_it_cannot_read_before_the_review_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, content: str | None, code: str
) -> None:
    path = tmp_path / "earlier.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    called: list[object] = []

    async def fake(**keywords: object) -> SmartToolReview:
        called.append(keywords)
        raise AssertionError("unreachable")

    monkeypatch.setattr("smart_tool_creator.lib.review_smart_tool", fake)

    result = runner.invoke(app, ["review-smart-tool", "--previous-review", str(path)])

    assert isinstance(result.exception, SmartToolCreatorError)
    assert result.exception.code == code
    assert str(path) in result.exception.message
    assert called == []
