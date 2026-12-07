"""Check spec adherence: reviewers judge a smart tool against the parts of the spec the kit cannot decide."""

import asyncio
from pathlib import Path

from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.capabilities.intelligence_models.intelligence_models import reasoning_effort_for
from smart_tool_creator.capabilities.review.checklist import reviewer_runs, select
from smart_tool_creator.capabilities.review.message import output_message
from smart_tool_creator.capabilities.review.reviewers import (
    ReviewTier,
    counts,
    parallel_limit,
    require_smart_tool,
    require_timeout,
    run_reviewers,
)
from smart_tool_creator.intelligence.interface import Intelligence, select_intelligence
from smart_tool_creator.schemas import (
    DEFAULT_MAX_PARALLEL_REVIEWS,
    DEFAULT_REVIEW_MODELS,
    DEFAULT_REVIEW_REASONING_EFFORT,
    AgentProvider,
    Finding,
    FindingStatus,
    ReasoningEffort,
    SmartToolReview,
    SpecAdherenceReport,
    SpecCheck,
)

CHECKLIST = "spec adherence"
STATUSES: tuple[FindingStatus, ...] = ("adheres", "deviates", "not-applicable", "unclear")
TIER = ReviewTier(command="check-spec-adherence", statuses=STATUSES, prompt=Path(__file__).parent / "review.md.liquid")


async def check_spec_adherence(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
) -> SpecAdherenceReport:
    """Review the smart tool at `directory` against the spec sentences the conformance kit cannot decide."""
    root = (Path.cwd() if directory is None else directory).resolve()
    limit = parallel_limit(max_parallel_reviews)
    require_timeout(timeout_seconds)
    intelligence, model = select_intelligence(intelligence, agent_provider, model, DEFAULT_REVIEW_MODELS)
    reasoning_effort = reasoning_effort_for(model, reasoning_effort, DEFAULT_REVIEW_REASONING_EFFORT)
    runs = preflight(root, checks, intelligence)
    return await review(root, runs, intelligence, model, reasoning_effort, limit, timeout_seconds)


def preflight(root: Path, checks: list[str] | None, intelligence: Intelligence) -> list[list[SpecCheck]]:
    """Everything that can be known before a reviewer runs, so a bad call costs no tokens; the reviewer runs to start."""
    require_smart_tool(root, TIER.command)
    runs = reviewer_runs_for(checks)
    intelligence.preflight()
    return runs


def reviewer_runs_for(checks: list[str] | None) -> list[list[SpecCheck]]:
    """The reviewer runs that answer `checks`, every check when None; an id not on the checklist is refused."""
    return reviewer_runs(select(spec_checks(), checks, CHECKLIST))


async def review(
    root: Path,
    runs: list[list[SpecCheck]],
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
    previous: SmartToolReview | None = None,
) -> SpecAdherenceReport:
    """The reviewers' findings on the tool at `root`, each run waiting on `limit`, which tiers run together share.

    With `previous`, the reviewers confirm the fixes to its findings, and each finding carries its earlier status.
    """
    reviewed = await run_reviewers(
        TIER, runs, root, intelligence, model, reasoning_effort, limit, timeout_seconds, previous
    )
    earlier = (
        {finding.id: finding.status for finding in previous.spec_adherence.findings}
        if previous is not None and previous.spec_adherence is not None
        else {}
    )
    findings = [
        Finding.model_validate(
            {
                **answer.model_dump(),
                "title": check.title,
                "why": check.why,
                "spec": check.spec,
                "earlier_status": earlier.get(check.id),
            }
        )
        for check, answer in reviewed
    ]
    return SpecAdherenceReport(
        root=root,
        findings=findings,
        counts=counts(STATUSES, [finding.status for finding in findings]),
        deviating=[finding.id for finding in findings if finding.status == "deviates"],
        output_message=output_message(TIER.command, root, spec=findings),
    )
