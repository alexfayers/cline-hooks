from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from cline_hooks.settings import DEPRECATED_ENV, ENV_SETTINGS, Settings, load_settings
from cline_hooks.state.config_file import config_file, env_name

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_PROMPTS_HOME", str(tmp_path / "shared"))
    for name in Settings.model_fields:
        monkeypatch.delenv(env_name(name), raising=False)


def test_the_config_file_is_config_toml_in_the_config_folder_of_cline_hooks() -> None:
    assert config_file().parts[-3:] == ("cline-hooks", "config", "config.toml")


def test_defaults_apply_without_a_config_file() -> None:
    settings = load_settings()

    assert settings.push_block_markers == ()
    assert settings.max_memory_mb == 640
    assert settings.frontend == ""
    assert settings.data_dir is None
    assert settings.dev_bin_dir is None


def test_the_config_file_sets_every_setting(tmp_path: Path, write_config: Callable[[str], None]) -> None:
    write_config(
        'push_block_markers = ["a", "b"]\nmax_memory_mb = 512\nfrontend = "pi"\n'
        f'data_dir = "{tmp_path}"\ndev_bin_dir = "{tmp_path}"\n'
    )

    settings = load_settings()

    assert settings.push_block_markers == ("a", "b")
    assert settings.max_memory_mb == 512
    assert settings.frontend == "pi"
    assert settings.data_dir == tmp_path
    assert settings.dev_bin_dir == tmp_path


def test_the_environment_beats_the_config_file(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    write_config('frontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_FRONTEND", "codex")

    assert load_settings().frontend == "codex"


def _set_deprecated_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLINE_HOOKS_MAX_MEMORY_MB", "1")
    monkeypatch.setenv("CLINE_HOOKS_PUSH_BLOCK_MARKERS", "x,y")
    monkeypatch.setenv("CLINE_HOOKS_DEV_BIN_DIR", "/x")


def test_deprecated_variables_apply_where_the_config_file_leaves_them_unset(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    _set_deprecated_variables(monkeypatch)

    settings = load_settings()

    assert (settings.max_memory_mb, settings.push_block_markers, settings.dev_bin_dir) == (1, ("x", "y"), Path("/x"))
    assert 'CLINE_HOOKS_PUSH_BLOCK_MARKERS is deprecated: set `push_block_markers = ["<name>", ...]` in ' in caplog.text
    assert caplog.text.count("is deprecated") == 3
    assert not capsys.readouterr().err


def test_the_config_file_beats_deprecated_variables(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None], caplog: pytest.LogCaptureFixture
) -> None:
    _set_deprecated_variables(monkeypatch)
    write_config('max_memory_mb = 2\npush_block_markers = ["z"]\ndev_bin_dir = "/z"\n')

    settings = load_settings()

    assert (settings.max_memory_mb, settings.push_block_markers, settings.dev_bin_dir) == (2, ("z",), Path("/z"))
    assert f"CLINE_HOOKS_MAX_MEMORY_MB is ignored: {config_file()} sets `max_memory_mb`, so remove the variable" in (
        caplog.text
    )
    assert caplog.text.count("is ignored") == 3
    assert "is deprecated" not in caplog.text


@pytest.mark.parametrize("text", ["frontend = 5\n", "max_memory_mb = 0\n", 'max_memory_mb = "big"\n', "not toml ["])
def test_an_unusable_config_file_gives_the_defaults(text: str, write_config: Callable[[str], None]) -> None:
    write_config(text)

    settings = load_settings()

    assert (settings.frontend, settings.max_memory_mb) == ("", 640)


def test_every_env_setting_is_a_setting() -> None:
    assert Settings.model_fields.keys() >= ENV_SETTINGS | DEPRECATED_ENV.keys()


def test_an_invalid_value_drops_only_that_setting(
    monkeypatch: pytest.MonkeyPatch,
    write_config: Callable[[str], None],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_config('max_memory_mb = 0\nfrontend = "pi"\n')
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(tmp_path))

    settings = load_settings()

    assert (settings.max_memory_mb, settings.frontend, settings.data_dir) == (640, "pi", tmp_path)
    assert "max_memory_mb" in caplog.text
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


def _export() -> dict[str, Any]:
    from importlib.metadata import entry_points

    (entry,) = entry_points(group="llm_prompts.settings", name="cline-hooks")
    export: dict[str, Any] = entry.load()()
    return export


def test_the_settings_export_names_the_config_file_and_its_described_schema() -> None:
    export = _export()

    assert export["config_file"] == str(config_file())
    assert Path(export["config_file"]).is_absolute()
    assert export["schema"] == Settings.model_json_schema()
    properties = export["schema"]["properties"]
    assert set(properties) == {"push_block_markers", "max_memory_mb", "frontend", "data_dir", "dev_bin_dir", "server"}
    assert all(field.get("description") for field in properties.values())


def test_the_settings_export_does_not_create_the_config_file() -> None:
    _export()

    assert not config_file().exists()
    assert not config_file().parent.exists()


def test_the_settings_export_does_not_read_the_config_file(write_config: Callable[[str], None]) -> None:
    write_config("not toml [")

    assert _export()["config_file"] == str(config_file())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (None, False),
        ("server = true\n", True),
        ("server = false\n", False),
        ('server = "yes"\n', True),
        ("server = 5\n", False),
        ('server = "maybe"\n', False),
    ],
)
def test_server_reads_the_config_file_as_cline_hook_does(
    text: str | None, expected: bool, monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    from cline_hooks.__main__ import _server_enabled

    monkeypatch.setattr("sys.platform", "linux")
    if text is not None:
        write_config(text)

    assert load_settings().server is expected
    assert _server_enabled() is expected
    assert not Settings.dropped


def test_server_ignores_the_environment_variable_that_cline_hook_reads_first(
    monkeypatch: pytest.MonkeyPatch, write_config: Callable[[str], None]
) -> None:
    from cline_hooks.__main__ import _server_enabled

    monkeypatch.setattr("sys.platform", "linux")
    write_config("server = false\n")
    monkeypatch.setenv("CLINE_HOOKS_SERVER", "1")

    assert Settings().server is False
    assert _server_enabled() is True
