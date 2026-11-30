from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from cline_hooks.settings import load_settings
from cline_hooks.state.config_file import config_file

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_PROMPTS_HOME", str(tmp_path / "shared"))
    for name in ("FRONTEND", "DATA_DIR"):
        monkeypatch.delenv(f"CLINE_HOOKS_{name}", raising=False)


def test_the_config_file_is_config_toml_in_the_config_folder_of_cline_hooks() -> None:
    assert config_file().parts[-3:] == ("cline-hooks", "config", "config.toml")


def test_defaults_apply_without_a_config_file() -> None:
    settings = load_settings()

    assert settings.frontend == ""
    assert settings.data_dir is None


def test_the_config_file_sets_every_setting(tmp_path: Path, write_config: Callable[[str], None]) -> None:
    write_config(f'frontend = "pi"\ndata_dir = "{tmp_path}"\n')

    settings = load_settings()

    assert settings.frontend == "pi"
    assert settings.data_dir == tmp_path


def test_the_environment_beats_the_config_file(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    write_config('frontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_FRONTEND", "codex")

    assert load_settings().frontend == "codex"


@pytest.mark.parametrize("text", ["frontend = 5\n", "not toml ["])
def test_an_unusable_config_file_gives_the_defaults(text: str, write_config: Callable[[str], None]) -> None:
    write_config(text)

    assert load_settings().frontend == ""


def test_an_invalid_value_drops_only_that_setting(
    monkeypatch: pytest.MonkeyPatch,
    write_config: Callable[[str], None],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_config("frontend = 5\n")
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(tmp_path))

    settings = load_settings()

    assert (settings.frontend, settings.data_dir) == ("", tmp_path)
    assert "frontend" in caplog.text
    assert "config.toml" in caplog.text


def test_an_invalid_environment_value_names_its_variable(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config('frontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", "relative/state")

    settings = load_settings()

    assert (settings.data_dir, settings.frontend) == (None, "pi")
    assert "CLINE_HOOKS_DATA_DIR" in caplog.text


def test_the_data_dir_expands_the_home_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", "~/state")

    assert load_settings().data_dir == tmp_path / "state"


def test_empty_environment_variables_are_unset(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config('frontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", "")
    monkeypatch.setenv("CLINE_HOOKS_FRONTEND", "")

    settings = load_settings()

    assert (settings.data_dir, settings.frontend) == (None, "pi")
    assert not caplog.text


def test_settings_are_read_and_warned_about_once_per_process(
    write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    write_config("frontend = 5\n")
    load_settings()
    write_config('frontend = "pi"\n')

    assert load_settings().frontend == ""
    assert caplog.text.count("ignoring frontend") == 1
