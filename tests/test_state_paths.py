from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from cline_hooks.server import socket_dir
from cline_hooks.state.paths import get_data_dir

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway HOME with no data directory env var, and the shared root inside it."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LLM_PROMPTS_HOME", str(tmp_path / "shared"))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("CLINE_HOOKS_DATA_DIR", raising=False)
    get_data_dir.cache_clear()
    return tmp_path


def test_the_data_dir_env_var_overrides_the_shared_root(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    override = home / "custom" / "state"
    monkeypatch.setenv("CLINE_HOOKS_DATA_DIR", str(override))

    assert get_data_dir() == override
    assert override.is_dir()


def test_the_data_dir_is_the_state_folder_of_cline_hooks_under_the_shared_root(home: Path) -> None:
    assert get_data_dir() == home / "shared" / "cline-hooks" / "state"
    assert get_data_dir().is_dir()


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


def test_files_in_folders_from_before_the_xdg_layout_are_not_copied(xdg_home: Path) -> None:
    for old in (
        xdg_home / ".local" / "share" / "llm-prompts" / "cline-hooks" / "state",
        xdg_home / ".local" / "share" / "cline-hooks",
    ):
        old.mkdir(parents=True)
        (old / "hook-state.json").write_text("old", encoding="utf-8")

    assert get_data_dir() == xdg_home / ".local" / "state" / "cline-hooks"
    assert not (get_data_dir() / "hook-state.json").exists()


@pytest.fixture
def open_umask() -> Iterator[None]:
    previous = os.umask(0o022)
    yield
    os.umask(previous)


@pytest.mark.usefixtures("open_umask")
@pytest.mark.parametrize("socket_first", [False, True])
def test_the_state_folder_is_created_private(
    xdg_home: Path, monkeypatch: pytest.MonkeyPatch, socket_first: bool
) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    if socket_first:
        socket_dir()

    assert get_data_dir().stat().st_mode & 0o777 == 0o700
