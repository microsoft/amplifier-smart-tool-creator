"""The best practices checklist: what a smart tool's author may weigh beyond the spec, one Markdown file each."""

from functools import cache
from pathlib import Path

from smart_tool_creator.capabilities.review.checklist import load_checklist
from smart_tool_creator.schemas import PracticeCheck

CHECKS_ROOT = Path(__file__).parent / "checks"


@cache
def best_practice_checks() -> list[PracticeCheck]:
    """The checklist as it ships under `checks/`, in its order, each check naming the reviewer run that answers it."""
    return load_checklist(CHECKS_ROOT, PracticeCheck)
