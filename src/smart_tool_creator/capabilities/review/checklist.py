"""A review checklist: a flat directory of Markdown files, one per check, read into a tier's own check model."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError
import yaml

from smart_tool_creator.schemas import ReviewCheck, SmartToolCreatorError

# The checklist ships as Markdown rather than as Python constants so each check reads like what it is: its fields in
# the frontmatter, and the reviewer's calibration below it.
CHECK_SUFFIX = ".md"
LOOK_AT_HEADING = "## Look at"
# Taken from the file itself, so no frontmatter can give a check another's id.
FROM_THE_FILE = ("id", "guidance")


def load_checklist[CheckT: ReviewCheck](directory: Path, check_model: type[CheckT]) -> list[CheckT]:
    """Every check in `directory`, in the order their frontmatter declares.

    A file's stem is the check's id and the Markdown below its frontmatter the reviewer's guidance. The frontmatter
    carries `order`, an optional `reviewer`, and the fields `check_model` adds; a check naming no reviewer is answered
    in a run of its own.
    """
    if not directory.is_dir():
        raise SmartToolCreatorError(
            code="checklist-missing",
            message=f"The checklist is missing: {directory} is not a directory.",
            remedy="Reinstall the tool so the checklist ships with the package.",
        )
    entries = sorted(directory.iterdir())
    stray = [entry.name for entry in entries if not (entry.is_file() and entry.suffix == CHECK_SUFFIX)]
    if stray:
        raise SmartToolCreatorError(
            code="checklist-not-flat",
            message=f"The checklist at {directory} holds entries that are not check files: {', '.join(stray)}.",
            remedy=f"Keep one <id>{CHECK_SUFFIX} file per check directly in it, and move or delete the rest.",
        )
    if not entries:
        raise SmartToolCreatorError(
            code="checklist-empty",
            message=f"The checklist at {directory} holds no checks.",
            remedy="Reinstall the tool so the checklist ships with the package.",
        )
    checks = sorted((_check(path, check_model) for path in entries), key=lambda check: check.order)
    _one_order_each(checks)
    _reviewers_are_not_checks(checks)
    return checks


def select[CheckT: ReviewCheck](checks: list[CheckT], ids: list[str] | None, checklist: str) -> list[CheckT]:
    """The checks `ids` names, in the checklist's order; every check when `ids` is None.

    `checklist` is how a refusal names the checklist, such as "spec adherence".
    """
    if ids is None:
        return list(checks)
    known = [check.id for check in checks]
    if not ids:
        raise SmartToolCreatorError(
            code="no-checks-selected",
            message="No checks were selected.",
            remedy=f"Pass None to review every check, or at least one of: {', '.join(known)}.",
        )
    unknown = [identifier for identifier in ids if identifier not in known]
    if unknown:
        raise SmartToolCreatorError(
            code="unknown-check",
            message=f"Not a check of the {checklist} checklist: {', '.join(unknown)}.",
            remedy=f"The checks are: {', '.join(known)}.",
        )
    wanted = set(ids)
    return [check for check in checks if check.id in wanted]


def reviewer_runs[CheckT: ReviewCheck](checks: list[CheckT]) -> list[list[CheckT]]:
    """The checks split into reviewer runs, those naming one reviewer together, in the order of each run's first check."""
    runs: dict[str, list[CheckT]] = {}
    for check in checks:
        runs.setdefault(check.reviewer, []).append(check)
    return list(runs.values())


def _check[CheckT: ReviewCheck](path: Path, check_model: type[CheckT]) -> CheckT:
    """One check: its fields from the frontmatter, its id from the file's name, the guidance from the body."""
    frontmatter, guidance = _document(path)
    fields = [name for name in check_model.model_fields if name not in FROM_THE_FILE]
    claimed = [name for name in FROM_THE_FILE if name in frontmatter]
    if claimed:
        raise SmartToolCreatorError(
            code="checklist-check-invalid",
            message=f"The frontmatter of {path} sets {', '.join(claimed)}, which the file itself decides.",
            remedy="Drop them: the id is the file's stem and the guidance is the Markdown below the frontmatter.",
        )
    if not guidance:
        raise SmartToolCreatorError(
            code="checklist-check-without-guidance",
            message=f"The check at {path} carries no guidance below its frontmatter.",
            remedy="Write what the reviewer decides, what adheres, what deviates, and where to look, or delete the "
            "file.",
        )
    if LOOK_AT_HEADING not in guidance.splitlines():
        raise SmartToolCreatorError(
            code="checklist-check-without-look-at",
            message=f"The guidance of the check at {path} has no '{LOOK_AT_HEADING}' section.",
            remedy=f"Add a '{LOOK_AT_HEADING}' section naming the files, commands, and spec links the reviewer starts "
            "from.",
        )
    try:
        return check_model.model_validate({"reviewer": path.stem, **frontmatter, "id": path.stem, "guidance": guidance})
    except ValidationError as error:
        raise SmartToolCreatorError(
            code="checklist-check-invalid",
            message=f"The frontmatter of {path} is not a checklist check: {error}.",
            remedy=f"Its fields are {', '.join(fields)}, and only reviewer may be left out.",
        ) from None


def _document(path: Path) -> tuple[dict[str, object], str]:
    """A checklist file's frontmatter and body, read the way the manifest's are."""
    parts = path.read_text(encoding="utf-8").split("---", 2)
    if len(parts) != 3:
        raise SmartToolCreatorError(
            code="checklist-frontmatter-missing",
            message=f"{path} has no YAML frontmatter.",
            remedy="Open the file with a '---' line, close it with another, and write the Markdown below that.",
        )
    frontmatter = yaml.safe_load(parts[1])
    if not isinstance(frontmatter, dict):
        raise SmartToolCreatorError(
            code="checklist-frontmatter-not-a-mapping",
            message=f"The frontmatter of {path} is not a YAML mapping.",
            remedy="Write it as `key: value` lines between the '---' markers.",
        )
    return frontmatter, parts[2].strip()


def _one_order_each(checks: Sequence[ReviewCheck]) -> None:
    """Two checks claiming one order would leave the report's order up to the filesystem."""
    seen: dict[int, str] = {}
    for check in checks:
        if check.order in seen:
            raise SmartToolCreatorError(
                code="checklist-order-repeated",
                message=f"The checks '{seen[check.order]}' and '{check.id}' both declare order {check.order}.",
                remedy="Give each check an order of its own in its frontmatter.",
            )
        seen[check.order] = check.id


def _reviewers_are_not_checks(checks: Sequence[ReviewCheck]) -> None:
    """A reviewer named after another check would pull that check into the shared run."""
    ids = {check.id for check in checks}
    for check in checks:
        if check.reviewer != check.id and check.reviewer in ids:
            raise SmartToolCreatorError(
                code="checklist-reviewer-is-a-check",
                message=f"The check '{check.id}' names the reviewer '{check.reviewer}', which is also a check's id.",
                remedy="Name the shared reviewer something no check is called.",
            )
