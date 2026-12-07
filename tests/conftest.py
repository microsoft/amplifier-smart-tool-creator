"""Shared test setup: every review and build a test runs is kept under its own temporary directory, never the user's."""

from pathlib import Path

import pytest

from smart_tool_creator.capabilities.build_smart_tool import record, tooling
from smart_tool_creator.capabilities.review_smart_tool import capability


@pytest.fixture(autouse=True)
def reviews_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "state" / "reviews"
    monkeypatch.setattr(capability, "REVIEWS_DIRECTORY", directory)
    return directory


@pytest.fixture(autouse=True)
def builds_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "state" / "builds"
    monkeypatch.setattr(record, "BUILDS_DIRECTORY", directory)
    monkeypatch.setattr(tooling, "TOOLING_DIRECTORY", tmp_path / "state" / "agent")
    return directory
