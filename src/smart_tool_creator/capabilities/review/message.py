"""The message a review hands its caller: what must be fixed, kept apart from what may be, in plain words."""

from pathlib import Path
from typing import Any

from smart_tool_creator.capabilities.review.reviewers import render
from smart_tool_creator.schemas import OPEN_STATUSES, ConformanceReport, Finding, IncompleteTier, PracticeFinding

OUTPUT_MESSAGE_PATH = Path(__file__).parent / "output_message.md.liquid"
KIT_LABEL = "conformance kit"
TOOL = "smart-tool-creator"


def output_message(
    command: str,
    root: Path,
    kit: ConformanceReport | None = None,
    spec: list[Finding] | None = None,
    practices: list[PracticeFinding] | None = None,
    incomplete: list[IncompleteTier] | None = None,
    rereview: bool = False,
    left_checklist: list[str] | None = None,
    saved_to: Path | None = None,
    not_saved: str | None = None,
    earlier_version: str | None = None,
    creator_version: str | None = None,
) -> str:
    """The message `command` prints: required fixes, optional suggestions, what is fine, and the next step.

    `command` is check-spec-adherence, check-best-practices, or review-smart-tool, and picks the wording. The rest is
    review-smart-tool's: whether it is a re-review, the earlier open checks no longer on the checklist, and where the
    review was saved, or why it could not be, and the version that made the earlier review when it is not this one.

    Spec sentences and kit details stay in the structured report; the message carries what a person needs to decide.
    """
    findings: list[Finding | PracticeFinding] = [*(spec or []), *(practices or [])]
    failed_rules = [rule for rule in kit.rules if rule.status == "FAIL"] if kit is not None else []
    fixes = [
        {"title": rule.id, "label": KIT_LABEL, "problem": rule.detail, "fix": "", "why": rule.spec, "evidence": []}
        for rule in failed_rules
    ] + [
        {
            "title": finding.title,
            "label": finding.id,
            "problem": finding.summary,
            "fix": finding.suggestion,
            "why": finding.why,
            "evidence": finding.evidence,
        }
        for finding in spec or []
        if finding.status == "deviates"
    ]
    suggestions = [
        {
            "title": finding.title,
            "label": finding.id,
            "problem": finding.summary,
            "suggestion": finding.suggestion,
            "why": finding.why,
            "skip_when": finding.skip_when,
            "evidence": finding.evidence,
        }
        for finding in practices or []
        if finding.status == "suggestion"
    ]
    fixed = [
        finding.title
        for finding in spec or []
        if finding.earlier_status in OPEN_STATUSES and finding.status == "adheres"
    ]
    confirm = f"{TOOL} {command} --directory {root} --previous-review {saved_to}" if saved_to is not None else None
    return render(
        OUTPUT_MESSAGE_PATH,
        command=command,
        root=str(root),
        kit=_kit(kit),
        fixes=fixes,
        deviating=[finding.id for finding in spec or [] if finding.status == "deviates"],
        suggestions=suggestions,
        fixed=fixed,
        fine=[
            finding.title
            for finding in findings
            if finding.status in ("adheres", "good") and finding.title not in fixed
        ],
        not_applicable=[finding.title for finding in findings if finding.status == "not-applicable"],
        unclear=[
            {"title": finding.title, "id": finding.id, "summary": finding.summary}
            for finding in findings
            if finding.status == "unclear"
        ],
        incomplete=[entry.model_dump() for entry in incomplete or []],
        rereview=rereview,
        also_seen=[
            {"title": finding.title, "id": finding.id, "entries": finding.also_seen}
            for finding in spec or []
            if finding.also_seen
        ],
        left_checklist=left_checklist or [],
        # A re-review of a failing kit runs only the kit, so once it passes the next step is a full review.
        kit_only=rereview and kit is not None and spec is None,
        full_review=f"{TOOL} {command} --directory {root}",
        confirm=confirm,
        saved_to=str(saved_to) if saved_to is not None else None,
        not_saved=not_saved,
        earlier_version=earlier_version,
        creator_version=creator_version,
    ).rstrip()


def _kit(kit: ConformanceReport | None) -> dict[str, Any] | None:
    """The kit's verdict as the summary line states it, None when the kit did not run."""
    if kit is None:
        return None
    return {
        "verdict": kit.verdict,
        "rules": sum(kit.counts.values()),
        "failed": kit.counts.get("fail", 0),
        "skipped": kit.counts.get("skip", 0),
    }
