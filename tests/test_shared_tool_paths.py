"""Tests for the shared tool folders.

The sync copies this file to ``tests/`` of each repo and fills in the import of the
package that holds ``tool_paths``.
"""

from __future__ import annotations

import pathlib

import pytest

from cline_hooks.state import tool_paths

XDG_DEFAULTS = {
    "config": ("XDG_CONFIG_HOME", ".config"),
    "data": ("XDG_DATA_HOME", ".local/share"),
    "state": ("XDG_STATE_HOME", ".local/state"),
    "cache": ("XDG_CACHE_HOME", ".cache"),
}


@pytest.fixture
def no_path_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(tool_paths.ROOT_ENV, raising=False)
    for variable, _ in XDG_DEFAULTS.values():
        monkeypatch.delenv(variable, raising=False)


@pytest.mark.usefixtures("no_path_variables")
@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_each_kind_defaults_to_its_xdg_folder(kind: str) -> None:
    expected = pathlib.Path.home() / XDG_DEFAULTS[kind][1] / "tool"

    assert tool_paths.tool_dir("tool", kind) == expected


@pytest.mark.usefixtures("no_path_variables")
@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_each_xdg_variable_moves_only_its_kind(
    kind: str,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(XDG_DEFAULTS[kind][0], str(tmp_path))

    assert tool_paths.tool_dir("tool", kind) == tmp_path / "tool"
    for other in set(tool_paths.KINDS) - {kind}:
        expected = pathlib.Path.home() / XDG_DEFAULTS[other][1] / "tool"
        assert tool_paths.tool_dir("tool", other) == expected


@pytest.mark.usefixtures("no_path_variables")
@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_the_root_variable_holds_every_kind_and_beats_xdg(
    kind: str,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(tool_paths.ROOT_ENV, str(tmp_path / "root"))
    monkeypatch.setenv(XDG_DEFAULTS[kind][0], str(tmp_path / "xdg"))

    assert tool_paths.tool_dir("tool", kind) == tmp_path / "root" / "tool" / kind
    assert tool_paths.old_tool_dir("tool", kind) == tool_paths.tool_dir("tool", kind)


@pytest.mark.usefixtures("no_path_variables")
def test_the_root_is_the_llm_prompts_data_folder() -> None:
    assert tool_paths.root() == tool_paths.tool_dir("llm-prompts", "data")


@pytest.mark.usefixtures("no_path_variables")
def test_the_root_variable_expands_the_home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(tool_paths.ROOT_ENV, "~/root")

    assert tool_paths.root() == pathlib.Path.home() / "root"


@pytest.mark.usefixtures("no_path_variables")
def test_the_old_folders_sit_under_the_data_home(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    default = pathlib.Path.home() / ".local" / "share" / "llm-prompts"
    assert tool_paths.old_tool_dir("tool", "config") == default / "tool" / "config"

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    expected = tmp_path / "llm-prompts" / "tool" / "state"
    assert tool_paths.old_tool_dir("tool", "state") == expected


@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_a_home_ignores_every_variable(
    kind: str,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(tool_paths.ROOT_ENV, str(tmp_path / "root"))
    monkeypatch.setenv(XDG_DEFAULTS[kind][0], str(tmp_path / "xdg"))
    home = tmp_path / "home"

    expected = home / XDG_DEFAULTS[kind][1] / "tool"
    assert tool_paths.tool_dir("tool", kind, home=home) == expected
    assert tool_paths.root(home=home) == home / ".local" / "share" / "llm-prompts"
    old = tool_paths.old_tool_dir("tool", kind, home=home)
    assert old == tool_paths.root(home=home) / "tool" / kind


def test_a_home_must_be_named(tmp_path: pathlib.Path) -> None:
    with pytest.raises(TypeError):
        tool_paths.tool_dir("tool", "data", tmp_path)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        tool_paths.old_tool_dir("tool", "data", tmp_path)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        tool_paths.root(tmp_path)  # type: ignore[call-arg]


def test_an_unknown_kind_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown path kind"):
        tool_paths.tool_dir("tool", "logs")
    with pytest.raises(ValueError, match="unknown path kind"):
        tool_paths.old_tool_dir("tool", "logs")
