"""Review a smart tool: the conformance kit as a gate, then the spec adherence and best practice reviewers together."""

import asyncio
from datetime import UTC, datetime
import hashlib
from pathlib import Path
import shutil
import subprocess
from typing import NamedTuple

import platformdirs

from smart_tool_creator.capabilities.check_best_practices import capability as practices
from smart_tool_creator.capabilities.check_best_practices.checks import best_practice_checks
from smart_tool_creator.capabilities.check_conformance import capability as conformance
from smart_tool_creator.capabilities.check_spec_adherence import capability as adherence
from smart_tool_creator.capabilities.check_spec_adherence.checks import spec_checks
from smart_tool_creator.capabilities.intelligence_models.intelligence_models import reasoning_effort_for
from smart_tool_creator.capabilities.review.message import output_message
from smart_tool_creator.capabilities.review.reviewers import parallel_limit, require_smart_tool, require_timeout
from smart_tool_creator.core.skill import version
from smart_tool_creator.intelligence.interface import Intelligence, select_intelligence
from smart_tool_creator.schemas import (
    DEFAULT_MAX_PARALLEL_REVIEWS,
    DEFAULT_REVIEW_MODELS,
    DEFAULT_REVIEW_REASONING_EFFORT,
    OPEN_STATUSES,
    TIERS,
    AgentProvider,
    BestPracticesReport,
    ConformanceReport,
    IncompleteTier,
    PracticeCheck,
    ReasoningEffort,
    SmartToolCreatorError,
    SmartToolReview,
    SpecAdherenceReport,
    SpecCheck,
    Tier,
)

COMMAND = "review-smart-tool"
# The per-user state root the agent providers keep their sessions in, so all of the tool's state is in one place.
REVIEWS_DIRECTORY = platformdirs.user_state_path("smart-tool-creator", appauthor=False) / "reviews"
KEY_HASH_LENGTH = 12


class Selection(NamedTuple):
    """What one review runs: whether the kit runs, and the reviewer runs of each model-backed tier."""

    kit: bool
    spec: list[list[SpecCheck]]
    practices: list[list[PracticeCheck]]
    left_checklist: tuple[str, ...] = ()  # in a re-review, the earlier open checks no longer on the checklist


async def review_smart_tool(
    directory: Path | None = None,
    tiers: list[Tier] | None = None,
    checks: list[str] | None = None,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort | None = None,
    max_parallel_reviews: int = DEFAULT_MAX_PARALLEL_REVIEWS,
    timeout_seconds: int | None = None,
    intelligence: Intelligence | None = None,
    previous: SmartToolReview | None = None,
) -> SmartToolReview:
    """Review the smart tool at `directory`: the kit first as a gate, then both reviewer tiers under one limit.

    With `previous`, a re-review confirms the fixes to that earlier review of the same tool, and it decides what runs.
    """
    root = (Path.cwd() if directory is None else directory).resolve()
    limit = parallel_limit(max_parallel_reviews)
    require_timeout(timeout_seconds)
    selection = select(tiers, checks) if previous is None else select_rereview(previous, root, tiers, checks)
    # Every check that costs nothing runs before the kit is fetched or a provider is reached.
    if selection.kit:
        conformance.preflight(root)
    agent = _agent(selection, root, intelligence, agent_provider, model, reasoning_effort)
    commit = _commit(root)

    kit = await asyncio.to_thread(conformance.check_conformance, root) if selection.kit else None
    if agent is None or (kit is not None and kit.verdict == "FAIL"):
        return _review(root, commit, previous, selection, kit, None, None, [])
    intelligence, model, reasoning_effort = agent

    spec, practice = await asyncio.gather(
        _spec_adherence(root, selection.spec, intelligence, model, reasoning_effort, limit, timeout_seconds, previous),
        _best_practices(root, selection.practices, intelligence, model, reasoning_effort, limit, timeout_seconds),
        return_exceptions=True,
    )
    failures: list[tuple[Tier, SmartToolCreatorError]] = []
    outcomes: tuple[tuple[Tier, object], ...] = (("spec-adherence", spec), ("best-practices", practice))
    for tier, outcome in outcomes:
        if isinstance(outcome, SmartToolCreatorError):
            failures.append((tier, outcome))
        elif isinstance(outcome, BaseException):
            raise outcome
    spec_report = spec if isinstance(spec, SpecAdherenceReport) else None
    practice_report = practice if isinstance(practice, BestPracticesReport) else None
    # A review where nothing finished is a failure, not a partial result.
    if failures and kit is None and spec_report is None and practice_report is None:
        raise failures[0][1]
    incomplete = [
        IncompleteTier(tier=tier, code=error.code, message=error.message, remedy=error.remedy)
        for tier, error in failures
    ]
    return _review(root, commit, previous, selection, kit, spec_report, practice_report, incomplete)


def select(tiers: list[Tier] | None, checks: list[str] | None) -> Selection:
    """What runs for `tiers` and `checks`: every tier and check when both are None, exactly the checks when named."""
    chosen = _tiers(tiers)
    if checks is None:
        return Selection(
            kit="conformance" in chosen,
            spec=adherence.reviewer_runs_for(None) if "spec-adherence" in chosen else [],
            practices=practices.reviewer_runs_for(None) if "best-practices" in chosen else [],
        )
    owners = _owners()
    if not checks:
        raise SmartToolCreatorError(
            code="no-checks-selected",
            message="No checks were selected.",
            remedy=f"Pass None to review every check, or at least one of: {', '.join(owners)}.",
        )
    unknown = [identifier for identifier in checks if identifier not in owners]
    if unknown:
        raise SmartToolCreatorError(
            code="unknown-check",
            message=f"Not a check of the spec adherence or best practices checklist: {', '.join(unknown)}.",
            remedy=f"The checks are: {', '.join(owners)}.",
        )
    excluded = [identifier for identifier in checks if owners[identifier] not in chosen]
    if excluded:
        raise SmartToolCreatorError(
            code="check-tier-not-selected",
            message=f"The selected tiers leave out the tier of {', '.join(excluded)}.",
            remedy=f"Add {', '.join(sorted({owners[identifier] for identifier in excluded}))} to the tiers, or drop "
            "those checks.",
        )
    spec = [identifier for identifier in checks if owners[identifier] == "spec-adherence"]
    named = [identifier for identifier in checks if owners[identifier] == "best-practices"]
    return Selection(
        # With checks named, exactly those run: the kit only when its tier is named as well.
        kit=tiers is not None and "conformance" in chosen,
        spec=adherence.reviewer_runs_for(spec) if spec else [],
        practices=practices.reviewer_runs_for(named) if named else [],
    )


def select_rereview(
    previous: SmartToolReview, root: Path, tiers: list[Tier] | None, checks: list[str] | None
) -> Selection:
    """What a re-review of `previous` runs: the kit when it failed, else the spec checks it left open; never practices."""
    if previous.root.resolve() != root:
        raise SmartToolCreatorError(
            code="previous-review-other-tool",
            message=f"The earlier review is of {previous.root}, not of {root}.",
            remedy=f"Pass an earlier review of {root}, or review {previous.root} instead.",
        )
    if tiers is not None or checks is not None:
        raise SmartToolCreatorError(
            code="previous-review-with-selection",
            message="A re-review takes no tiers or checks: the earlier review decides what runs.",
            remedy="Drop the tiers and checks to re-review, or drop the earlier review to run exactly those.",
        )
    if previous.conformance is not None and previous.conformance.verdict == "FAIL":
        return Selection(kit=True, spec=[], practices=[])
    findings = previous.spec_adherence.findings if previous.spec_adherence is not None else []
    known = {check.id for check in spec_checks()}
    open_checks = [finding.id for finding in findings if finding.status in OPEN_STATUSES]
    kept = [identifier for identifier in open_checks if identifier in known]
    left = [identifier for identifier in open_checks if identifier not in known]
    if not kept:
        reason = (
            f"its open checks are no longer on the checklist: {', '.join(left)}"
            if left
            else "its conformance kit did not fail and no spec adherence check deviates or is unclear"
        )
        raise SmartToolCreatorError(
            code="nothing-to-re-review",
            message=f"The earlier review leaves nothing to re-review: {reason}.",
            remedy=f"Run a full review of {root} without the earlier review.",
        )
    return Selection(kit=False, spec=adherence.reviewer_runs_for(kept), practices=[], left_checklist=tuple(left))


def _commit(root: Path) -> str | None:
    """The git commit the tool's HEAD is at, None when git is missing or the tool is not in a git repository."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        completed = subprocess.run([git, "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
    except OSError:
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


def _agent(
    selection: Selection,
    root: Path,
    intelligence: Intelligence | None,
    agent_provider: AgentProvider | None,
    model: str | None,
    reasoning_effort: ReasoningEffort | None,
) -> tuple[Intelligence, str, ReasoningEffort | None] | None:
    """What the reviewers run through, checked before anything is spent; None when no reviewer runs."""
    if not (selection.spec or selection.practices):
        return None
    require_smart_tool(root, COMMAND)
    intelligence, model = select_intelligence(intelligence, agent_provider, model, DEFAULT_REVIEW_MODELS)
    reasoning_effort = reasoning_effort_for(model, reasoning_effort, DEFAULT_REVIEW_REASONING_EFFORT)
    intelligence.preflight()
    return intelligence, model, reasoning_effort


async def _spec_adherence(
    root: Path,
    runs: list[list[SpecCheck]],
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
    previous: SmartToolReview | None,
) -> SpecAdherenceReport | None:
    if not runs:
        return None
    return await adherence.review(root, runs, intelligence, model, reasoning_effort, limit, timeout_seconds, previous)


async def _best_practices(
    root: Path,
    runs: list[list[PracticeCheck]],
    intelligence: Intelligence,
    model: str,
    reasoning_effort: ReasoningEffort | None,
    limit: asyncio.Semaphore,
    timeout_seconds: int | None,
) -> BestPracticesReport | None:
    if not runs:
        return None
    return await practices.review(root, runs, intelligence, model, reasoning_effort, limit, timeout_seconds)


def _tiers(tiers: list[Tier] | None) -> list[Tier]:
    """The selected tiers, every one when None; an empty or unknown selection is refused."""
    if tiers is None:
        return list(TIERS)
    if not tiers:
        raise SmartToolCreatorError(
            code="no-tiers-selected",
            message="No tiers were selected.",
            remedy=f"Pass None to run every tier, or at least one of: {', '.join(TIERS)}.",
        )
    unknown = [tier for tier in tiers if tier not in TIERS]
    if unknown:
        raise SmartToolCreatorError(
            code="unknown-tier",
            message=f"Not a tier of the review: {', '.join(unknown)}.",
            remedy=f"The tiers are: {', '.join(TIERS)}.",
        )
    return [tier for tier in TIERS if tier in tiers]


def _owners() -> dict[str, Tier]:
    """Every check id of both checklists, in their order, with the tier that answers it."""
    owners: dict[str, Tier] = {check.id: "spec-adherence" for check in spec_checks()}
    owners.update({check.id: "best-practices" for check in best_practice_checks()})
    return owners


def _review(
    root: Path,
    commit: str | None,
    previous: SmartToolReview | None,
    selection: Selection,
    kit: ConformanceReport | None,
    spec: SpecAdherenceReport | None,
    practice: BestPracticesReport | None,
    incomplete: list[IncompleteTier],
) -> SmartToolReview:
    """The combined report, saved for a later re-review, its message putting what must be fixed before what may be."""
    deviates = spec is not None and bool(spec.deviating)
    creator_version = version()
    earlier_version = (
        previous.creator_version if previous is not None and previous.creator_version != creator_version else None
    )

    def reviewed(saved_to: Path | None, not_saved: str | None) -> SmartToolReview:
        return SmartToolReview(
            root=root,
            conformance=kit,
            spec_adherence=spec,
            best_practices=practice,
            incomplete=incomplete,
            failed=(kit is not None and kit.verdict == "FAIL") or deviates or bool(incomplete),
            commit=commit,
            saved_to=saved_to,
            creator_version=creator_version,
            output_message=output_message(
                COMMAND,
                root,
                kit=kit,
                spec=spec.findings if spec is not None else None,
                practices=practice.findings if practice is not None else None,
                incomplete=incomplete,
                rereview=previous is not None,
                left_checklist=list(selection.left_checklist),
                earlier_version=earlier_version,
                creator_version=creator_version,
                saved_to=saved_to,
                not_saved=not_saved,
            ),
        )

    path = _review_path(root)
    review = reviewed(path, None)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    except OSError as error:
        # The review itself finished, so a state directory it cannot write to costs only the later re-review.
        return reviewed(None, f"{error.strerror or error} ({path})")
    return review


def _review_path(root: Path) -> Path:
    """Where a review of the tool at `root` is saved: a folder per tool, and a file per review named by when."""
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()[:KEY_HASH_LENGTH]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    return REVIEWS_DIRECTORY / f"{root.name or 'root'}-{digest}" / f"{stamp}.json"
