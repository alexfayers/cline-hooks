from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from cline_hooks.settings import load_settings, settings_schema
from cline_hooks.state.config_file import config_file

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_PROMPTS_HOME", str(tmp_path / "shared"))
    for name in ("SERVER", "FRONTEND", "DATA_DIR"):
        monkeypatch.delenv(f"CLINE_HOOKS_{name}", raising=False)


def test_the_config_file_is_config_toml_in_the_config_folder_of_cline_hooks() -> None:
    assert config_file().parts[-3:] == ("cline-hooks", "config", "config.toml")


def test_defaults_apply_without_a_config_file() -> None:
    settings = load_settings()

    assert settings.server is False
    assert settings.frontend == ""
    assert settings.data_dir is None


def test_the_config_file_sets_every_setting(tmp_path: Path, write_config: Callable[[str], None]) -> None:
    write_config(f'server = true\nfrontend = "pi"\ndata_dir = "{tmp_path}"\n')

    settings = load_settings()

    assert settings.server is True
    assert settings.frontend == "pi"
    assert settings.data_dir == tmp_path


def test_the_environment_beats_the_config_file(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    write_config('frontend = "pi"\nserver = false\n')
    monkeypatch.setenv("CLINE_HOOKS_FRONTEND", "codex")
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "1")

    settings = load_settings()

    assert (settings.frontend, settings.server) == ("codex", True)


@pytest.mark.parametrize("text", ["server = 5\n", 'server = "maybe"\n', "not toml ["])
def test_an_unusable_config_file_gives_the_defaults(text: str, write_config: Callable[[str], None]) -> None:
    write_config(text)

    assert load_settings().server is False


def test_the_schema_lists_every_setting_with_a_description_and_its_variable() -> None:
    properties = settings_schema()["properties"]

    assert set(properties) == {"server", "frontend", "data_dir"}
    assert all(entry["description"] for entry in properties.values())
    assert {name: entry["env"] for name, entry in properties.items()} == {
        "server": "CLINE_HOOKS_SERVER",
        "frontend": "CLINE_HOOKS_FRONTEND",
        "data_dir": "CLINE_HOOKS_DATA_DIR",
    }


def test_an_invalid_value_drops_only_that_setting(
    monkeypatch: pytest.MonkeyPatch,
    write_config: Callable[[str], None],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_config('server = "maybe"\nfrontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(tmp_path))

    settings = load_settings()

    assert (settings.server, settings.frontend, settings.data_dir) == (False, "pi", tmp_path)
    assert "server" in caplog.text
    assert "config.toml" in caplog.text


def test_an_invalid_environment_value_names_its_variable(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config('frontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "maybe")

    settings = load_settings()

    assert (settings.server, settings.frontend) == (False, "pi")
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
