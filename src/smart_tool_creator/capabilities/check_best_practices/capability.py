"""Check best practices: reviewers suggest what a smart tool's author may change, beyond what the spec requires."""

import asyncio
from pathlib import Path

from smart_tool_creator.capabilities.check_best_practices.checks import best_practice_checks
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
    BestPracticesReport,
    PracticeCheck,
    PracticeFinding,
    PracticeStatus,
    ReasoningEffort,
)

CHECKLIST = "best practices"
STATUSES: tuple[PracticeStatus, ...] = ("good", "suggestion", "not-applicable", "unclear")
TIER = ReviewTier(command="check-best-practices", statuses=STATUSES, prompt=Path(__file__).parent / "review.md.liquid")


async def check_best_practices(
    directory: Path | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
) -> BestPracticesReport:
    """Review the smart tool at `directory` against the best practices, and suggest what its author may change."""
    root = (Path.cwd() if directory is None else directory).resolve()
    limit = parallel_limit(max_parallel_reviews)
    require_timeout(timeout_seconds)
    intelligence, model = select_intelligence(intelligence, agent_provider, model, DEFAULT_REVIEW_MODELS)
    reasoning_effort = reasoning_effort_for(model, reasoning_effort, DEFAULT_REVIEW_REASONING_EFFORT)
    runs = preflight(root, checks, intelligence)
    return await review(root, runs, intelligence, model, reasoning_effort, limit, timeout_seconds)


def preflight(root: Path, checks: list[str] | None, intelligence: Intelligence) -> list[list[PracticeCheck]]:
    """Everything that can be known before a reviewer runs, so a bad call costs no tokens; the reviewer runs to start."""
    require_smart_tool(root, TIER.command)
    runs = reviewer_runs_for(checks)
    intelligence.preflight()
    return runs


def reviewer_runs_for(checks: list[str] | None) -> list[list[PracticeCheck]]:
    """The reviewer runs that answer `checks`, every check when None; an id not on the checklist is refused."""
    return reviewer_runs(select(best_practice_checks(), checks, CHECKLIST))


async def review(
    root: Path,
    runs: list[list[PracticeCheck]],
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
) -> BestPracticesReport:
    """The reviewers' findings on the tool at `root`, each run waiting on `limit`, which tiers run together share."""
    reviewed = await run_reviewers(TIER, runs, root, intelligence, model, reasoning_effort, limit, timeout_seconds)
    findings = [
        PracticeFinding.model_validate(
            {
                **answer.model_dump(),
                "title": check.title,
                "practice": check.practice,
                "why": check.why,
                "skip_when": check.skip_when,
            }
        )
        for check, answer in reviewed
    ]
    return BestPracticesReport(
        root=root,
        findings=findings,
        counts=counts(STATUSES, [finding.status for finding in findings]),
        suggestions=[finding.id for finding in findings if finding.status == "suggestion"],
        output_message=output_message(TIER.command, root, practices=findings),
    )
