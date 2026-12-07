"""A build's activity: its events in their short form, or whole, picked by their ids."""

from smart_tool_creator.capabilities.build_smart_tool.record import (
    EVENTS,
    PROCESS_LOG,
    build_directory,
    build_state,
    load_record,
    read_events,
)
from smart_tool_creator.schemas import BuildActivity, SmartToolCreatorError, brief


def read_build_activity(
    build_id: str,
    after_event: int | None = None,
    before_event: int | None = None,
    tail_events: int | None = None,
    truncate: bool = True,
) -> BuildActivity:
    """The build as it stands and its events, from any process, each with its id, its line in events.jsonl."""
    for name, value in (("after_event", after_event), ("before_event", before_event), ("tail_events", tail_events)):
        if value is not None and value < 0:
            raise SmartToolCreatorError(
                code="bad-event-selection",
                message=f"{name} is {value}, and it cannot be negative.",
                remedy="Pass 0 or more, or leave it out.",
            )
    record = load_record(build_id)
    folder = build_directory(build_id)
    events, _ = read_events(folder / EVENTS)
    last = events[-1].id if events else 0
    if after_event is not None and after_event > last:
        raise SmartToolCreatorError(
            code="event-not-found",
            message=f"Build {build_id} has no event {after_event}; its last is {last}.",
            remedy="Pass an id an earlier read returned, or read without after_event from the first event.",
        )
    picked = [
        short
        for event in events
        if (after_event is None or event.id > after_event) and (before_event is None or event.id < before_event)
        if (short := brief(event, truncate)) is not None
    ]
    if tail_events is not None:
        picked = picked[-tail_events:] if tail_events else []
    log = folder / PROCESS_LOG
    return BuildActivity(
        build=record, state=build_state(record), process_log=log if log.is_file() else None, events=picked
    )
