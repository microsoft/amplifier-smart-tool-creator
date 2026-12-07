"""Reviewer runs: one agent each, answering its checks about a smart tool it leaves as it found it."""

import asyncio
from collections.abc import Sequence
from pathlib import Path
import tempfile
from typing import Any, NamedTuple

from liquid import Environment, StrictUndefined
from pydantic import BaseModel, Field, ValidationError

from smart_tool_creator.core.skill import DISTRIBUTION
from smart_tool_creator.intelligence.interface import Intelligence
from smart_tool_creator.intelligence.schemas import AgentRequest, HostWorkspace
from smart_tool_creator.schemas import (
    DEFAULT_MAX_PARALLEL_REVIEWS,
    ReasoningEffort,
    ReviewCheck,
    SmartToolCreatorError,
    SmartToolReview,
)

# Every tier's statuses include it: a check its reviewer left unanswered is reported with it.
UNCLEAR = "unclear"
UNANSWERED = "The reviewer returned no finding for this check."
UNANSWERED_SUMMARY = "The reviewer did not answer this check."
SCRATCH_PREFIX = f"{DISTRIBUTION}-review-"
DESCRIPTOR = "smart-tool.json"
EARLIER_REVIEW = "earlier-review.json"

ENVIRONMENT = Environment(undefined=StrictUndefined)


class ReviewTier(NamedTuple):
    """What a tier of review brings to the reviewer runs; its checklist, findings, and report stay its own."""

    command: str  # the capability's command, which a failed reviewer's remedy says to run again
    statuses: tuple[str, ...]  # what a reviewer may answer with, `unclear` among them
    prompt: Path  # the Liquid template each reviewer is started with, given `root`, `scratch`, `checks`, and `earlier`


class Answer(BaseModel):
    """One reviewer's answer to one check, before the tier attaches what its checklist says about the check."""

    id: str
    status: str
    summary: str
    evidence: list[str]
    suggestion: str
    # Asked for only in a re-review, so a reviewer of a full review is never invited to report more.
    also_seen: list[str] = Field(default_factory=list)


class Submission(BaseModel):
    """What one reviewer submits: its answer to every check of its run."""

    findings: list[Answer]


def require_smart_tool(root: Path, command: str) -> None:
    """Refuse a directory that holds no smart tool, before anything is spent on reviewing it."""
    # The descriptor has to be at the root itself: walking up would review a neighbouring tool by
    # accident when this runs from a workspace holding several of them.
    if not (root / DESCRIPTOR).is_file():
        raise SmartToolCreatorError(
            code="not-a-smart-tool",
            message=f"No smart tool at {root}: {DESCRIPTOR} is not there.",
            remedy=f"Run 'smart-tool-creator init <name> --description \"...\" --directory {root}' first, "
            f"then call {command} again.",
        )


def parallel_limit(max_parallel_reviews: int) -> asyncio.Semaphore:
    """What every reviewer run waits on, so at most `max_parallel_reviews` go at once; tiers run together share one."""
    if max_parallel_reviews < 1:
        raise SmartToolCreatorError(
            code="max-parallel-reviews-invalid",
            message=f"max_parallel_reviews is {max_parallel_reviews}, so no reviewer could ever run.",
            remedy=f"Pass a whole number of 1 or more; the default is {DEFAULT_MAX_PARALLEL_REVIEWS}.",
        )
    return asyncio.Semaphore(max_parallel_reviews)


def require_timeout(timeout_seconds: int | None) -> None:
    """Refuse a reviewer time limit no reviewer could finish within, before anything runs."""
    if timeout_seconds is not None and timeout_seconds < 1:
        raise SmartToolCreatorError(
            code="invalid-timeout",
            message=f"The timeout is {timeout_seconds} seconds.",
            remedy="Give a timeout of 1 second or more, or leave it out for no limit.",
        )


async def run_reviewers[CheckT: ReviewCheck](
    tier: ReviewTier,
    runs: list[list[CheckT]],
    root: Path,
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
    previous: SmartToolReview | None = None,
) -> list[tuple[CheckT, Answer]]:
    """Every check of `runs` with its reviewer's answer, in the checklist's order.

    One reviewer per run, each starting once `limit` lets it and taking up to `timeout_seconds`, None for no limit.
    Every reviewer runs to its end even when another fails, and the failure raised is then the first run's in order.
    With `previous`, each run is a re-review that confirms the fixes to that earlier review's findings.
    """
    answers = await asyncio.gather(
        *(
            _review(tier, checks, root, intelligence, model, reasoning_effort, limit, timeout_seconds, previous)
            for checks in runs
        ),
        return_exceptions=True,
    )
    reviewed: list[tuple[CheckT, Answer]] = []
    for answer in answers:
        if isinstance(answer, BaseException):
            raise answer
        reviewed.extend(answer)
    # The checklist's order, so which reviewer finished first never shows in the report.
    return sorted(reviewed, key=lambda pair: pair[0].order)


def counts(statuses: tuple[str, ...], found: list[str]) -> dict[str, int]:
    """How many of `found` carry each status, every status present even at zero."""
    return {status: found.count(status) for status in statuses}


def render(template: Path, **variables: object) -> str:
    """A tier's Liquid template, where a variable it names and is not given fails rather than renders empty."""
    return ENVIRONMENT.render(template.read_text(encoding="utf-8"), **variables)


async def _review[CheckT: ReviewCheck](
    tier: ReviewTier,
    checks: list[CheckT],
    root: Path,
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
    previous: SmartToolReview | None,
) -> list[tuple[CheckT, Answer]]:
    """One reviewer in the tool's root, with a scratch directory of its own that is gone once the reviewer ends."""
    async with limit:
        # The scratch directory sits outside the tool, so a clone or a download never lands in what is reviewed.
        with tempfile.TemporaryDirectory(prefix=SCRATCH_PREFIX, ignore_cleanup_errors=True) as scratch:
            scratch_path = Path(scratch).resolve()
            prompt = render(
                tier.prompt,
                root=str(root),
                scratch=str(scratch_path),
                checks=[check.model_dump() for check in checks],
                earlier=None if previous is None else _earlier(previous, checks, scratch_path),
            )
            run = await intelligence.start(
                AgentRequest(
                    initial_message=prompt,
                    model=model,
                    workspace=HostWorkspace(path=root),
                    output_schema=_output_schema(tier, checks, rereview=previous is not None),
                    reasoning_effort=reasoning_effort,
                    timeout_seconds=timeout_seconds,
                )
            )
            try:
                result = await run.result()
            except asyncio.CancelledError:
                await run.cancel()
                raise
    if result.error is not None:
        raise SmartToolCreatorError(
            code="reviewer-failed",
            message=f"The reviewer of {_named(checks)} in {root} failed: {result.error}",
            remedy=f"Run {tier.command} again.",
        )
    return _answers(checks, _submission(tier, checks, result.output))


def _earlier(previous: SmartToolReview, checks: Sequence[ReviewCheck], scratch: Path) -> dict[str, Any]:
    """What a re-review's reviewer is told of the review it confirms: where to read it, its commit, and its findings."""
    # A copy in the scratch directory, so the reviewer reads exactly the review it confirms wherever the caller keeps it.
    review = scratch / EARLIER_REVIEW
    review.write_text(previous.model_dump_json(indent=2), encoding="utf-8")
    findings = {finding.id: finding for finding in previous.spec_adherence.findings} if previous.spec_adherence else {}
    return {
        "review": str(review),
        "commit": previous.commit,
        "findings": [
            {"id": check.id, "status": findings[check.id].status, "summary": findings[check.id].summary}
            for check in checks
            if check.id in findings
        ],
    }


def _submission(tier: ReviewTier, checks: Sequence[ReviewCheck], output: dict[str, Any] | None) -> Submission:
    """The reviewer's answer, held to the shape it was asked for."""
    try:
        submission = Submission.model_validate(output)
    except ValidationError as error:
        raise SmartToolCreatorError(
            code="reviewer-answer-invalid",
            message=f"The reviewer of {_named(checks)} did not answer in the shape it was asked for: {error}.",
            remedy=f"Run {tier.command} again.",
        ) from None
    statuses = [answer.status for answer in submission.findings if answer.status not in tier.statuses]
    if statuses:
        raise SmartToolCreatorError(
            code="reviewer-answer-invalid",
            message=f"The reviewer of {_named(checks)} answered with statuses it was not given: "
            f"{', '.join(statuses)}. The statuses are: {', '.join(tier.statuses)}.",
            remedy=f"Run {tier.command} again.",
        )
    known = [check.id for check in checks]
    unknown = [answer.id for answer in submission.findings if answer.id not in known]
    if unknown:
        raise SmartToolCreatorError(
            code="reviewer-answered-unknown-checks",
            message=f"The reviewer of {_named(checks)} answered about checks it was not given: {', '.join(unknown)}.",
            remedy=f"Run {tier.command} again.",
        )
    return submission


def _answers[CheckT: ReviewCheck](checks: list[CheckT], submission: Submission) -> list[tuple[CheckT, Answer]]:
    """One answer per check of the run; a check the reviewer skipped is unclear, and says so."""
    answers = {answer.id: answer for answer in submission.findings}
    return [
        (
            check,
            answers.get(check.id)
            or Answer(id=check.id, status=UNCLEAR, summary=UNANSWERED_SUMMARY, evidence=[UNANSWERED], suggestion=""),
        )
        for check in checks
    ]


def _named(checks: Sequence[ReviewCheck]) -> str:
    return ", ".join(f"'{check.id}'" for check in checks)


def _output_schema(tier: ReviewTier, checks: Sequence[ReviewCheck], rereview: bool = False) -> dict[str, Any]:
    """The shape a reviewer answers in: one finding per check, and only about the checks it was given.

    A re-review's finding also carries `also_seen`, the problems that were already there at the earlier review.
    """
    properties: dict[str, Any] = {
        "id": {"type": "string", "enum": [check.id for check in checks]},
        "status": {"type": "string", "enum": list(tier.statuses)},
        "summary": {"type": "string"},
        "evidence": {"type": "array", "items": {"type": "string"}},
        "suggestion": {"type": "string"},
    }
    if rereview:
        properties["also_seen"] = {"type": "array", "items": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": properties,
                    "required": list(properties),
                    "additionalProperties": False,
                },
            }
        },
        "required": ["findings"],
        "additionalProperties": False,
    }
