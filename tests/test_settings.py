from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from cline_hooks.settings import ENV_SETTINGS, Settings, load_settings, settings_schema
from cline_hooks.state.config_file import config_file, env_name

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(env_name(name), raising=False)


def test_the_config_file_is_config_toml_in_the_config_folder_of_cline_hooks() -> None:
    assert config_file().parts[-3:] == ("cline-hooks", "config", "config.toml")


def test_defaults_apply_without_a_config_file() -> None:
    settings = load_settings()

    assert settings.push_block_markers == ()
    assert settings.max_memory_mb == 640
    assert settings.server is False
    assert settings.frontend == ""
    assert settings.data_dir is None
    assert settings.dev_bin_dir is None


def test_the_config_file_sets_every_setting(tmp_path: Path, write_config: Callable[[str], None]) -> None:
    write_config(
        'push_block_markers = ["a", "b"]\nmax_memory_mb = 512\nserver = true\nfrontend = "pi"\n'
        f'data_dir = "{tmp_path}"\ndev_bin_dir = "{tmp_path}"\n'
    )

    settings = load_settings()

    assert settings.push_block_markers == ("a", "b")
    assert settings.max_memory_mb == 512
    assert settings.server is True
    assert settings.frontend == "pi"
    assert settings.data_dir == tmp_path
    assert settings.dev_bin_dir == tmp_path


def test_the_environment_beats_the_config_file(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    write_config('frontend = "pi"\nserver = false\n')
    monkeypatch.setenv("CLINE_HOOKS_FRONTEND", "codex")
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "1")

    settings = load_settings()

    assert (settings.frontend, settings.server) == ("codex", True)


def test_settings_without_an_environment_variable_ignore_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINE_HOOKS_MAX_MEMORY_MB", "1")
    monkeypatch.setenv("CLINE_HOOKS_PUSH_BLOCK_MARKERS", "x")
    monkeypatch.setenv("CLINE_HOOKS_DEV_BIN_DIR", "/x")

    settings = load_settings()

    assert (settings.max_memory_mb, settings.push_block_markers, settings.dev_bin_dir) == (640, (), None)


def test_an_ignored_environment_variable_warns_with_the_config_key(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("CLINE_HOOKS_PUSH_BLOCK_MARKERS", "x")

    load_settings()

    assert caplog.text.count("CLINE_HOOKS_PUSH_BLOCK_MARKERS") == 1
    assert "`push_block_markers`" in caplog.text
    assert "config.toml" in caplog.text


@pytest.mark.parametrize("text", ["max_memory_mb = 0\n", 'max_memory_mb = "big"\n', "not toml ["])
def test_an_unusable_config_file_gives_the_defaults(text: str, write_config: Callable[[str], None]) -> None:
    write_config(text)

    assert load_settings().max_memory_mb == 640


def test_the_schema_lists_every_setting_with_a_description() -> None:
    properties = settings_schema()["properties"]

    assert set(properties) == {"push_block_markers", "max_memory_mb", "server", "frontend", "data_dir", "dev_bin_dir"}
    assert all(entry["description"] for entry in properties.values())
    assert {name for name, entry in properties.items() if entry.get("env")} == set(ENV_SETTINGS)


def test_an_invalid_value_drops_only_that_setting(
    monkeypatch: pytest.MonkeyPatch,
    write_config: Callable[[str], None],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_config('max_memory_mb = 0\nfrontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "maybe")

    settings = load_settings()

    assert settings.max_memory_mb == 640
    assert (settings.frontend, settings.data_dir, settings.server) == ("pi", tmp_path, False)
    assert "max_memory_mb" in caplog.text
    assert "config.toml" in caplog.text
    assert "CLINE_HOOKS_SERVER" in caplog.text


def test_empty_environment_variables_are_unset(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config("server = true\n")
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", "")
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "")

    settings = load_settings()

    assert (settings.data_dir, settings.server) == (None, True)
    assert not caplog.text


def test_settings_are_read_and_warned_about_once_per_process(
    write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config("server = 5\n")
    load_settings()
    write_config("server = true\n")

    assert load_settings().server is False
    assert caplog.text.count("ignoring server") == 1
