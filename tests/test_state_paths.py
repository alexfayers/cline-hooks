from __future__ import annotations

from pathlib import Path
import shutil
import socket
from typing import TYPE_CHECKING
from unittest.mock import Mock

from platformdirs import user_data_dir
import pytest

from cline_hooks.server import socket_dir
from cline_hooks.state.paths import get_data_dir

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway HOME with no data directory env var, and the shared root inside it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LLM_PROMPTS_HOME", str(tmp_path / "shared"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("CLINE_HOOKS_DATA_DIR", raising=False)
    get_data_dir.cache_clear()
    return tmp_path


def _old_dir() -> Path:
    return Path(user_data_dir("cline-hooks"))


def test_the_data_dir_env_var_overrides_the_shared_root(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    override = home / "custom" / "state"
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(override))

    assert get_data_dir() == override
    assert override.is_dir()


def test_the_data_dir_is_the_state_folder_of_cline_hooks_under_the_shared_root(home: Path) -> None:
    assert get_data_dir() == home / "shared" / "cline-hooks" / "state"
    assert get_data_dir().is_dir()


def test_old_files_are_copied_to_the_shared_root_and_kept(home: Path) -> None:
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("{}", encoding="utf-8")

    assert get_data_dir() == home / "shared" / "cline-hooks" / "state"
    assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "{}"
    assert (old / "hook-state.json").is_file()


def test_old_files_are_copied_where_the_socket_folder_comes_first(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("old", encoding="utf-8")
    socket_dir()

    assert (home / "shared" / "cline-hooks" / "state" / "run").is_dir()
    assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "old"


def test_a_non_empty_shared_root_folder_is_used_as_it_is(home: Path) -> None:
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("old", encoding="utf-8")
    new = home / "shared" / "cline-hooks" / "state"
    new.mkdir(parents=True)
    (new / "agents-state.json").write_text("new", encoding="utf-8")

    assert get_data_dir() == new
    assert sorted(path.name for path in new.iterdir()) == ["agents-state.json"]


def test_the_old_folder_stays_in_use_while_the_copy_fails(home: Path) -> None:
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("old", encoding="utf-8")
    (home / "shared").mkdir()
    (home / "shared" / "cline-hooks").write_text("in the way", encoding="utf-8")

    assert get_data_dir() == old


def test_a_failed_copy_is_tried_again_by_the_next_run(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("old", encoding="utf-8")
    with monkeypatch.context() as patch:
        patch.setattr(shutil, "copy2", Mock(side_effect=OSError("disk full")))
        assert get_data_dir() == old

    assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "old"


def test_the_data_dir_setting_in_the_config_file_sets_the_data_dir(
    home: Path, write_config: Callable[[str], None]
) -> None:
    override = home / "from-file"
    write_config(f'data_dir = "{override}"')

    assert get_data_dir() == override


@pytest.fixture
def xdg_home(home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The throwaway HOME with no shared root variable, so the state folder is under the XDG state home."""
    monkeypatch.delenv("LLM_PROMPTS_HOME")
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    return home


def test_the_state_folder_is_cline_hooks_in_the_xdg_state_home(xdg_home: Path) -> None:
    assert get_data_dir() == xdg_home / ".local" / "state" / "cline-hooks"


def test_the_shared_root_state_folder_is_copied_to_the_xdg_state_home(xdg_home: Path) -> None:
    shared = xdg_home / ".local" / "share" / "llm-prompts" / "cline-hooks" / "state"
    shared.mkdir(parents=True)
    (shared / "hook-state.json").write_text("shared", encoding="utf-8")
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("platform", encoding="utf-8")

    assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "shared"
    assert (shared / "hook-state.json").is_file()


def test_the_live_socket_folder_of_the_shared_root_is_not_copied(
    xdg_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = xdg_home / ".local" / "share" / "llm-prompts" / "cline-hooks" / "state"
    (shared / "run").mkdir(parents=True)
    (shared / "hook-state.json").write_text("shared", encoding="utf-8")
    monkeypatch.chdir(shared / "run")
    with socket.socket(socket.AF_UNIX) as server:
        server.bind("hook.sock")

        assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "shared"
        assert not (get_data_dir() / "run").exists()
        assert (shared / "run" / "hook.sock").is_socket()


def test_the_platform_data_directory_is_copied_where_the_shared_root_has_no_state_folder(xdg_home: Path) -> None:
    old = _old_dir()
    old.mkdir(parents=True)
    (old / "hook-state.json").write_text("platform", encoding="utf-8")

    assert get_data_dir() == xdg_home / ".local" / "state" / "cline-hooks"
    assert (get_data_dir() / "hook-state.json").read_text(encoding="utf-8") == "platform"
    assert (old / "hook-state.json").is_file()
