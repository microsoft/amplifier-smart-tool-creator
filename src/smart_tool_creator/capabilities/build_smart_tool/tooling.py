"""The files a build hands its agent beside the prompt: the creator's command for its PATH, and its skills."""

import contextlib
import hashlib
import json
from pathlib import Path
import shlex
import sys
import tempfile

import platformdirs

from smart_tool_creator.core.manifest import load_manifest
from smart_tool_creator.core.skill import skill, skill_directory

TOOLING_DIRECTORY = platformdirs.user_state_path("smart-tool-creator", appauthor=False) / "agent"
COMMAND = "smart-tool-creator"
# -P keeps the agent's working directory off sys.path, so a module in the tool being built cannot stand in for one the
# CLI imports.
CLI_ARGUMENTS = ("-P", "-m", "smart_tool_creator.cli")


def command_directory() -> Path:
    """A folder for the front of the agent's PATH, holding `smart-tool-creator` bound to this process's interpreter.

    On Windows it holds the command twice: a .cmd file for cmd and PowerShell, and a file with no extension for POSIX
    shells such as Git Bash.
    """
    folder = _installation_folder() / "bin"
    python = Path(sys.executable)
    _keep(folder / COMMAND, _shell_launcher(python), executable=True)
    if sys.platform == "win32":
        _keep(folder / f"{COMMAND}.cmd", _batch_launcher(python))
    return folder


def skill_directories() -> list[Path]:
    """The skill folders for the agent: the package's Agent Skills, then one holding the tool's skill as an Agent Skill."""
    manifest = load_manifest()
    folder = _installation_folder() / "skills"
    # A JSON string is also a YAML double-quoted scalar, so the description stays one valid line whatever it holds.
    lines = ["---", f"name: {manifest.name}", f"description: {json.dumps(manifest.description.strip())}", "---"]
    _keep(folder / manifest.name / "SKILL.md", "\n".join([*lines, "", skill(), ""]))
    return [skill_directory() / "skills", folder]


def _installation_folder() -> Path:
    """The folder kept for this interpreter and this copy of the package."""
    # The files name this interpreter and this package's location, so two installations, even of one version, never
    # share a folder and a build's agent never runs another installation's CLI. A digest names it because the paths
    # themselves can be too long for one folder name.
    identity = f"{sys.executable}\0{skill_directory()}".encode()
    return TOOLING_DIRECTORY / hashlib.sha256(identity).hexdigest()[:12]


def _shell_launcher(python: Path) -> str:
    command = " ".join(shlex.quote(part) for part in (python.as_posix(), *CLI_ARGUMENTS))
    return f'#!/bin/sh\nexec {command} "$@"\n'


def _batch_launcher(python: Path) -> str:
    # cmd expands %...% even inside quotes, so a percent sign in the path is doubled to stay literal.
    command = " ".join([f'"{str(python).replace("%", "%%")}"', *CLI_ARGUMENTS, "%*"])
    return "\r\n".join(["@echo off", command, "exit /b %errorlevel%", ""])


def _keep(path: Path, text: str, executable: bool = False) -> None:
    """Make `path` hold exactly `text`, rewriting it only when it differs, as it does after the package changes."""
    data = text.encode("utf-8")
    with contextlib.suppress(FileNotFoundError):
        if path.read_bytes() == data:
            return
    path.parent.mkdir(parents=True, exist_ok=True)
    # Staged beside it and swapped in whole, so a build starting at the same time never reads or runs half a file.
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as staged:
        staged.write(data)
    staging = Path(staged.name)
    try:
        staging.chmod(0o755 if executable else 0o644)
        try:
            staging.replace(path)
        except PermissionError:
            # Windows refuses to replace a file another build has open; that build may have written the same text.
            if path.read_bytes() != data:
                raise
    finally:
        staging.unlink(missing_ok=True)
