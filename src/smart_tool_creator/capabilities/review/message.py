"""The message a review hands its caller: what must be fixed, kept apart from what may be, in plain words."""

from pathlib import Path
from typing import Any

from smart_tool_creator.capabilities.review.reviewers import render
from smart_tool_creator.schemas import ConformanceReport, Finding, IncompleteTier, PracticeFinding

OUTPUT_MESSAGE_PATH = Path(__file__).parent / "output_message.md.liquid"
KIT_LABEL = "conformance kit"


def output_message(
    command: str,
    root: Path,
    kit: ConformanceReport | None = None,
    spec: list[Finding] | None = None,
    practices: list[PracticeFinding] | None = None,
    incomplete: list[IncompleteTier] | None = None,
) -> str:
    """The message `command` prints: required fixes, optional suggestions, what is fine, and the next step.

    `command` is check-spec-adherence, check-best-practices, or review-smart-tool, and picks the wording.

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
    return render(
        OUTPUT_MESSAGE_PATH,
        command=command,
        root=str(root),
        kit=_kit(kit),
        fixes=fixes,
        deviating=[finding.id for finding in spec or [] if finding.status == "deviates"],
        suggestions=suggestions,
        fine=[finding.title for finding in findings if finding.status in ("adheres", "good")],
        not_applicable=[finding.title for finding in findings if finding.status == "not-applicable"],
        unclear=[
            {"title": finding.title, "id": finding.id, "summary": finding.summary}
            for finding in findings
            if finding.status == "unclear"
        ],
        incomplete=[entry.model_dump() for entry in incomplete or []],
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
