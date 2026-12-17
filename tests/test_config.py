"""Saving and reading the room view's own settings."""

from __future__ import annotations

from pathlib import Path

import pytest

from hyperion_roomview.config import (
    Config,
    ConfigError,
    ConfigStore,
    parse_host,
    parse_mapping,
    parse_sub_positions,
)
from hyperion_roomview.layout import SPOTS


@pytest.fixture
def store(tmp_path: Path) -> ConfigStore:
    return ConfigStore(tmp_path / "data", set(SPOTS))


def test_no_file_means_the_defaults(store: ConfigStore) -> None:
    assert store.load() == Config()


def test_settings_survive_a_save_and_load(store: ConfigStore) -> None:
    config = Config(mode="mapped", mapping={3: "C", 17: "seat1", 5: "none"}, sub_positions={4: (10.0, 12.5)})
    store.save(config)
    assert store.load() == config


def test_a_damaged_file_is_set_aside(store: ConfigStore) -> None:
    store.path.parent.mkdir(parents=True)
    store.path.write_text("{ not json")
    assert store.load() == Config()
    assert store.path.with_suffix(".json.bad").exists()


def test_an_unknown_spot_is_refused() -> None:
    with pytest.raises(ConfigError, match="unknown spot"):
        parse_mapping({"3": "Moon"}, set(SPOTS))


def test_an_output_that_doesnt_exist_is_refused() -> None:
    with pytest.raises(ConfigError, match="doesn't exist"):
        parse_mapping({"21": "C"}, set(SPOTS))


def test_positions_are_kept_inside_the_room() -> None:
    assert parse_sub_positions({"4": [-5, 140]}) == {4: (0.0, 100.0)}


def test_a_position_must_be_two_numbers() -> None:
    with pytest.raises(ConfigError):
        parse_sub_positions({"4": [10]})


def test_the_address_is_kept(store: ConfigStore) -> None:
    store.save(Config(hyperion_host="192.168.50.170"))
    assert store.load().hyperion_host == "192.168.50.170"


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("192.168.1.20", "192.168.1.20"),
        (" http://192.168.1.20/ ", "192.168.1.20"),
        ("hyperion.local:80", "hyperion.local:80"),
    ],
)
def test_addresses_are_tidied(typed: str, kept: str) -> None:
    assert parse_host(typed) == kept


@pytest.mark.parametrize("typed", ["", "two words", "a/b", "http://"])
def test_things_that_arent_addresses_are_refused(typed: str) -> None:
    with pytest.raises(ConfigError):
        parse_host(typed)
