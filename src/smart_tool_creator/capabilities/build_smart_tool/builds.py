"""Every build on this machine, and one build in full."""

import os
from pathlib import Path

from pydantic import ValidationError

from smart_tool_creator.capabilities.build_smart_tool.record import (
    BUILD_ID_PATTERN,
    PROCESS_LOG,
    RECORD,
    REPORT,
    build_directory,
    build_state,
    builds_directory,
    load_record,
    next_command,
    read_atomically,
    resumable,
)
from smart_tool_creator.schemas import BuildDetail, BuildList, BuildRecord, BuildSummary, UnreadableBuild


def list_builds(directory: Path | None = None) -> BuildList:
    """Every build, or only those of the tool in `directory`, newest first.

    A build whose record cannot be read is named in `unreadable` rather than left out unseen.
    """
    records, unreadable = _records()
    if directory is not None:
        tool = os.path.normcase(directory.resolve())
        records = [record for record in records if os.path.normcase(record.directory) == tool]
    summaries = [_summary(record) for record in sorted(records, key=lambda record: record.started_at, reverse=True)]
    return BuildList(builds=summaries, unreadable=unreadable)


def read_build(build_id: str) -> BuildDetail:
    """One build as it stands: its record, its report, how to continue it, and the builds around it."""
    record = load_record(build_id)
    folder = build_directory(build_id)
    report_path = folder / REPORT
    log = folder / PROCESS_LOG
    resumed_by = [found for found in _records()[0] if found.resume == build_id]
    return BuildDetail(
        build=record,
        state=build_state(record),
        build_directory=folder,
        report=read_atomically(report_path) if report_path.is_file() else None,
        process_log=log if log.is_file() else None,
        resumable=resumable(record),
        next=next_command(build_id),
        resumes=record.resume,
        resumed_by=[found.build_id for found in sorted(resumed_by, key=lambda found: found.started_at)],
    )


def _records() -> tuple[list[BuildRecord], list[UnreadableBuild]]:
    """The records of every build, and the folders that cannot be read: the builds directory, or builds in it."""
    root = builds_directory()
    records: list[BuildRecord] = []
    unreadable: list[UnreadableBuild] = []
    # Listed so that it raises, since a glob passes over a directory this user cannot open as if it were empty.
    try:
        entries = list(root.iterdir())
    except FileNotFoundError:
        return records, unreadable
    except OSError as error:
        unreadable.append(
            UnreadableBuild(
                directory=root,
                reason=f"The builds directory cannot be read: {error.strerror or error}.",
                remedy=f"Make {root} readable to this user.",
            )
        )
        return records, unreadable
    # Each build folder, not each record, so a folder this user cannot open is named rather than passed over.
    for folder in entries:
        if not BUILD_ID_PATTERN.match(folder.name) or not folder.is_dir():
            continue
        try:
            records.append(BuildRecord.model_validate_json(read_atomically(folder / RECORD)))
        except FileNotFoundError:
            # A build starting, whose record is not written yet, or one removed since it was found.
            continue
        except (OSError, UnicodeDecodeError) as error:
            unreadable.append(
                UnreadableBuild(
                    directory=folder,
                    reason=f"Its {RECORD} cannot be read: {error}.",
                    remedy=f"Make {folder} and its {RECORD} readable to this user, or move the build out of {root}.",
                )
            )
        except ValidationError as error:
            unreadable.append(
                UnreadableBuild(
                    directory=folder,
                    reason=f"Its {RECORD} is not a build record this version reads: {error.errors()[0]['msg']}.",
                    remedy="Update smart-tool-creator if a newer version started the build; otherwise read the "
                    f"build's files directly, or move it out of {root}.",
                )
            )
    return records, unreadable


def _summary(record: BuildRecord) -> BuildSummary:
    return BuildSummary(
        build_id=record.build_id,
        state=build_state(record),
        request=record.request,
        directory=record.directory,
        started_at=record.started_at,
        ended_at=record.ended_at,
        agent_provider=record.agent_provider,
        model=record.model,
        resume=record.resume,
        detached=record.detached,
        resumable=resumable(record),
        has_report=(build_directory(record.build_id) / REPORT).is_file(),
    )
