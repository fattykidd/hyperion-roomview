"""Start-up settings: from the command line, the environment, or not at all."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from hyperion_roomview import settings as settings_module
from hyperion_roomview.settings import default_data_folder, load_settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HYPERION_HOST", "ROOMVIEW_PORT", "ROOMVIEW_DATA", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)


def test_nothing_is_required() -> None:
    settings = load_settings([])
    assert settings.hyperion_host is None
    assert settings.port == 8780
    assert not settings.open_browser


def test_the_command_line_beats_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HYPERION_HOST", "10.0.0.1")
    assert load_settings([]).hyperion_host == "10.0.0.1"
    assert load_settings(["--hyperion", "10.0.0.2"]).hyperion_host == "10.0.0.2"


def test_the_packaged_program_keeps_settings_in_the_users_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(settings_module.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", "C:/Users/me/AppData/Roaming")
    assert default_data_folder() == Path("C:/Users/me/AppData/Roaming/hyperion-roomview")
    assert load_settings([]).open_browser


def test_run_from_the_source_settings_stay_in_data() -> None:
    assert default_data_folder() == Path("data")
