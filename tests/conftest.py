"""Shared test setup: every review a test runs is saved under its own temporary directory, never the user's."""

from pathlib import Path

import pytest

from smart_tool_creator.capabilities.review_smart_tool import capability


@pytest.fixture(autouse=True)
def reviews_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "state" / "reviews"
    monkeypatch.setattr(capability, "REVIEWS_DIRECTORY", directory)
    return directory
