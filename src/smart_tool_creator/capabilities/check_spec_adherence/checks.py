"""The spec adherence checklist: the parts of the spec the conformance kit cannot decide, one Markdown file each."""

from functools import cache
from pathlib import Path

from smart_tool_creator.capabilities.review.checklist import load_checklist
from smart_tool_creator.schemas import SpecCheck

CHECKS_ROOT = Path(__file__).parent / "checks"


@cache
def spec_checks() -> list[SpecCheck]:
    """The checklist as it ships under `checks/`, in its order, each check naming the reviewer run that answers it."""
    return load_checklist(CHECKS_ROOT, SpecCheck)
