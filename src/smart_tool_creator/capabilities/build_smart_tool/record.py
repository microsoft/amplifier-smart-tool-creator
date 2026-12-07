"""The builds directory on disk: each build's build.json, its events, and whether the process running it is alive."""

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

import platformdirs
import psutil
from pydantic import ValidationError

from smart_tool_creator.schemas import BuildEvent, BuildRecord, BuildState, SmartToolCreatorError

# One directory for every build on this machine, so builds are found without knowing which tool they built.
BUILDS_DIRECTORY = platformdirs.user_state_path("smart-tool-creator", appauthor=False) / "builds"
RECORD = "build.json"
EVENTS = "events.jsonl"
# The agent provider's own state for this build's session, opaque to everything but that provider's implementation.
SESSION = "session"
STEER = "steer"
CANCEL = "cancel"
REPORT = "report.md"
# Where a detached build's own process writes once the build runs, beside its events.
PROCESS_LOG = "process.log"
BUILD_ID_PATTERN = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
# Windows refuses to replace a file another process has open, such as a reader of build.json, and to open one being
# replaced; both are brief.
REPLACE_ATTEMPTS = 20
REPLACE_WAIT_SECONDS = 0.05
# A process's start time can differ by rounding between reads; a process that takes over a dead one's pid starts well
# after it.
START_TOLERANCE_SECONDS = 1.0
# Codex keeps a thread's rollout in its home under sessions/, in folders by date, and moves it to archived_sessions/
# when the thread is archived; it resumes from both. The rollout is named by its start time and the thread's id, with
# `_<rollout id>` after the id once the thread is reverted, and `.zst` at the end once it is compressed.
CODEX_ROLLOUT_FOLDERS = ("sessions", "archived_sessions")
CODEX_ROLLOUT_NAME = re.compile(
    r"^rollout-\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}-(?P<thread>[^_.]+)(?:_[^_.]+)?\.jsonl(?:\.zst)?$"
)


def builds_directory() -> Path:
    """The directory every build on this machine is kept in."""
    return BUILDS_DIRECTORY


def build_directory(build_id: str) -> Path:
    """Where the build `build_id` keeps its files."""
    return BUILDS_DIRECTORY / build_id


def new_build_directory() -> tuple[str, Path]:
    """A build_id that sorts by time and is unique across processes, and its directory, made for it alone."""
    try:
        BUILDS_DIRECTORY.mkdir(parents=True, exist_ok=True)
        while True:
            build_id = f"{datetime.now(UTC).strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
            directory = BUILDS_DIRECTORY / build_id
            try:
                directory.mkdir()
            except FileExistsError:
                continue
            (directory / STEER).mkdir()
            return build_id, directory
    except OSError as error:
        raise SmartToolCreatorError(
            code="builds-directory-unusable",
            message=f"The builds directory {BUILDS_DIRECTORY} cannot hold builds: {error.strerror or error}.",
            remedy="Make it a directory this user can write to, then start the build again.",
        ) from None


def load_record(build_id: str) -> BuildRecord:
    """The record of the build `build_id`."""
    path = build_directory(build_id) / RECORD
    if not BUILD_ID_PATTERN.match(build_id) or not path.is_file():
        known = sorted(found.parent.name for found in BUILDS_DIRECTORY.glob(f"*/{RECORD}"))[-5:]
        raise SmartToolCreatorError(
            code="build-not-found",
            message=f"No build {build_id!r} in {BUILDS_DIRECTORY}.",
            remedy=f"Name a build that `smart-tool-creator list-builds` lists (the latest: {', '.join(known) or 'none'}).",
        )
    return BuildRecord.model_validate_json(read_atomically(path))


def next_command(build_id: str) -> str:
    """The command that continues the build's session in a new build, with the change to make in its quotes."""
    return f'smart-tool-creator build-smart-tool "<what to change>" --resume {build_id}'


def write_record(directory: Path, record: BuildRecord) -> None:
    write_atomically(directory / RECORD, record.model_dump_json(indent=2))


def write_steering(directory: Path, message: str) -> None:
    """Leave a steering message in the build's directory for the process running it to deliver."""
    steer = directory / STEER
    steer.mkdir(exist_ok=True)
    name = f"{datetime.now(UTC).strftime('%Y%m%d-%H%M%S-%f')}-{secrets.token_hex(3)}"
    # Written aside and renamed, so the running build never reads half a message.
    partial = steer / f"{name}.tmp"
    partial.write_text(json.dumps({"message": message}), encoding="utf-8")
    partial.replace(steer / f"{name}.json")


def read_atomically(path: Path) -> str:
    # Windows refuses to open a file in the moment another process replaces it, as write_atomically does.
    for _ in range(REPLACE_ATTEMPTS - 1):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            time.sleep(REPLACE_WAIT_SECONDS)
    return path.read_text(encoding="utf-8")


def write_atomically(path: Path, text: str) -> None:
    # Written aside and renamed, because other processes read it while this one writes it. Each write has a file of its
    # own to rename, so two at once never take each other's.
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
    ) as file:
        partial = Path(file.name)
        file.write(text)
    try:
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                partial.replace(path)
                return
            except PermissionError:
                if attempt == REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(REPLACE_WAIT_SECONDS)
    finally:
        partial.unlink(missing_ok=True)


def read_events(path: Path, offset: int = 0) -> tuple[list[BuildEvent], int]:
    """The events in a build's events.jsonl past `offset`, and the offset to read on from.

    Only whole lines are read, so a line the build is still writing waits for the next read.
    """
    try:
        with path.open("rb") as events:
            events.seek(offset)
            data = events.read()
    except FileNotFoundError:
        return [], offset
    end = data.rfind(b"\n") + 1
    try:
        read = [BuildEvent.model_validate_json(line) for line in data[:end].splitlines() if line.strip()]
    except ValidationError as error:
        raise SmartToolCreatorError(
            code="bad-events",
            message=f"{path} holds a line that is not a build event: {error.errors()[0]['msg']}.",
            remedy="Remove that line, or read another build.",
        ) from None
    return read, offset + end


def process_started(pid: int) -> float | None:
    """When the process `pid` started, in seconds since the machine booted, or None when there is no such process."""
    try:
        return _since_boot(psutil.Process(pid))
    except psutil.Error:
        return None


def alive(pid: int, started: float | None) -> bool:
    """Whether the process `pid` runs and is the one that started at `started`, when that is known."""
    try:
        process = psutil.Process(pid)
        if process.status() == psutil.STATUS_ZOMBIE:
            return False
        created = _since_boot(process)
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        # It exists, but belongs to another user, so its start time cannot be compared.
        return True
    return started is None or abs(created - started) < START_TOLERANCE_SECONDS


def build_state(record: BuildRecord) -> BuildState:
    """The build's status, or `crashed` when its record says running and its process is gone."""
    if record.status == "running" and record.pid is not None and not alive(record.pid, record.pid_started):
        return "crashed"
    return record.status


def resumable(record: BuildRecord) -> bool:
    """Whether a new build on this machine can continue the build's session, judged from files alone, with no SDK."""
    if record.session_id is None:
        return False
    if record.agent_provider == "codex":
        return _codex_has_thread(record.session_id)
    # Copilot, Claude, and Amplifier Agent continue from the copy in the build's session folder, which a resumed build
    # takes over.
    kept = build_directory(record.build_id) / SESSION
    return kept.is_dir() and next(kept.iterdir(), None) is not None


def _codex_has_thread(thread_id: str) -> bool:
    """Whether Codex on this machine still keeps a rollout of the thread `thread_id`, which is all it resumes from."""
    # Codex ignores an empty CODEX_HOME, as it does an unset one.
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    for folder in CODEX_ROLLOUT_FOLDERS:
        for path in (home / folder).rglob("rollout-*"):
            named = CODEX_ROLLOUT_NAME.match(path.name)
            if named is not None and named["thread"] == thread_id and path.is_file():
                return True
    return False


def _since_boot(process: psutil.Process) -> float:
    # Relative to boot, because the wall-clock start time shifts with the boot time the platform reports, which WSL
    # moves by whole seconds between reads.
    return process.create_time() - psutil.boot_time()
