"""Tests for the tool folders and the one-time copy of a tool's files into them.

The sync copies this file to ``tests/`` of each repo and fills in the import of the package
that holds ``path_migration``.
"""

from __future__ import annotations

import fcntl
import pathlib
import shutil

import pytest

from cline_hooks.state import tool_paths
from cline_hooks.state.path_migration import LOCK, MARKER, migrate, unready_kinds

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
def test_the_old_folders_sit_under_the_data_home(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    default = pathlib.Path.home() / ".local" / "share" / "llm-prompts"
    assert tool_paths.old_tool_dir("tool", "config") == default / "tool" / "config"

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    old = tool_paths.old_tool_dir("tool", "state")
    assert old == tmp_path / "llm-prompts" / "tool" / "state"


@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_a_home_ignores_every_variable(
    kind: str,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(tool_paths.ROOT_ENV, str(tmp_path / "root"))
    monkeypatch.setenv(XDG_DEFAULTS[kind][0], str(tmp_path / "xdg"))
    home = tmp_path / "home"

    new = home / XDG_DEFAULTS[kind][1] / "tool"
    assert tool_paths.tool_dir("tool", kind, home=home) == new
    old = home / ".local" / "share" / "llm-prompts" / "tool" / kind
    assert tool_paths.old_tool_dir("tool", kind, home=home) == old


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


Folders = dict[str, pathlib.Path]


def _layout(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Folders]:
    """Return a tool's old folder under the old root, with a config kind, and its new folders."""
    old = tmp_path / "root" / "tool"
    (old / "config" / "plugins").mkdir(parents=True)
    (old / "config" / "config.toml").write_text("a = 1\n", encoding="utf-8")
    (old / "config" / "plugins" / "x").write_text("x", encoding="utf-8")
    folders = {kind: tmp_path / "xdg" / kind / "tool" for kind in tool_paths.KINDS}
    return old, folders


def _names(folder: pathlib.Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


def _asides(folders: Folders, kind: str) -> list[pathlib.Path]:
    return sorted(folders[kind].parent.glob("tool.before-migration-*"))


@pytest.mark.parametrize("kind", tool_paths.KINDS)
def test_copies_each_old_kind_folder_to_its_new_folder(
    tmp_path: pathlib.Path,
    kind: str,
) -> None:
    old, folders = _layout(tmp_path)
    (old / kind).mkdir(exist_ok=True)
    (old / kind / "file").write_text(kind, encoding="utf-8")

    assert migrate(folders, [(old / kind, folders[kind])]) == {}

    assert (folders[kind] / "file").read_text(encoding="utf-8") == kind
    assert (folders[kind] / MARKER).is_file()
    assert (old / kind / "file").read_text(encoding="utf-8") == kind
    assert not unready_kinds(folders, [(old / kind, folders[kind])])


def test_copies_files_and_folders(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]

    failures = migrate(
        folders,
        [
            (old / "config" / "config.toml", new / "config.toml"),
            (old / "config" / "plugins", new / "plugins"),
        ],
    )

    assert failures == {}
    assert (new / "config.toml").read_text(encoding="utf-8") == "a = 1\n"
    assert (new / "plugins" / "x").read_text(encoding="utf-8") == "x"
    assert _names(new) == [LOCK, MARKER, "config.toml", "plugins"]


def test_leaves_the_old_files_in_place(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)

    migrate(folders, [(old / "config", folders["config"])])

    assert _names(old / "config") == ["config.toml", "plugins"]
    assert (old / "config" / "config.toml").read_text(encoding="utf-8") == "a = 1\n"


def test_a_copy_onto_itself_is_skipped(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    folders["config"] = old / "config"

    assert migrate(folders, [(old / "config", old / "config")]) == {}

    assert _names(old / "config") == ["config.toml", "plugins"]


def test_an_entry_at_the_new_folder_is_moved_aside_never_overwritten(
    tmp_path: pathlib.Path,
) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]
    new.mkdir(parents=True)
    (new / "config.toml").write_text("b = 2\n", encoding="utf-8")
    (new / "mine").write_text("mine", encoding="utf-8")

    assert migrate(folders, [(old / "config", new)]) == {}

    assert (new / "config.toml").read_text(encoding="utf-8") == "a = 1\n"
    assert (new / "mine").read_text(encoding="utf-8") == "mine"
    [aside] = _asides(folders, "config")
    assert _names(aside) == ["config.toml"]
    assert (aside / "config.toml").read_text(encoding="utf-8") == "b = 2\n"


def test_old_files_at_the_new_config_folder_never_replace_the_live_ones(
    tmp_path: pathlib.Path,
) -> None:
    old, folders = _layout(tmp_path)
    (old / "data").mkdir()
    (old / "data" / "receipts.json").write_text("live", encoding="utf-8")
    new = folders["config"]
    new.mkdir(parents=True)
    (new / "config.toml").write_text("stale\n", encoding="utf-8")
    (new / "receipts.json").write_text("stale", encoding="utf-8")
    copies = [(old / "config", new), (old / "data", folders["data"])]

    assert migrate(folders, copies) == {}
    assert migrate(folders, copies) == {}

    assert (new / "config.toml").read_text(encoding="utf-8") == "a = 1\n"
    data = folders["data"] / "receipts.json"
    assert data.read_text(encoding="utf-8") == "live"
    [aside] = _asides(folders, "config")
    assert (aside / "config.toml").read_text(encoding="utf-8") == "stale\n"
    assert (new / "receipts.json").read_text(encoding="utf-8") == "stale"
    assert not _asides(folders, "data")


def test_a_new_folder_that_holds_the_old_root_gets_the_files_beside_it(
    tmp_path: pathlib.Path,
) -> None:
    old, folders = _layout(tmp_path)
    (old / "data").mkdir()
    (old / "data" / "receipts.json").write_text("live", encoding="utf-8")
    folders["data"] = old.parent

    assert migrate(folders, [(old / "data", folders["data"])]) == {}

    assert (old.parent / "receipts.json").read_text(encoding="utf-8") == "live"
    assert (old / "data" / "receipts.json").read_text(encoding="utf-8") == "live"


def test_an_entry_holding_an_old_path_is_never_moved(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    (old / "data" / "tool").mkdir(parents=True)
    folders["data"] = old.parent

    failures = migrate(folders, [(old / "data", folders["data"])])

    assert list(failures) == ["data"]
    assert (old / "config" / "config.toml").exists()
    assert not _asides(folders, "data")


def test_another_tools_old_folder_is_never_moved(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    (old / "data" / "other" / "data").mkdir(parents=True)
    other = old.parent / "other" / "data"
    other.mkdir(parents=True)
    (other / "db").write_text("db", encoding="utf-8")
    folders["data"] = old.parent

    failures = migrate(folders, [(old / "data", folders["data"])])

    assert list(failures) == ["data"]
    assert (other / "db").read_text(encoding="utf-8") == "db"
    assert not _asides(folders, "data")


def test_an_entry_written_during_the_copy_is_moved_aside(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]
    real_copy = shutil.copy2

    def racing_copy(source: str | pathlib.Path, target: str | pathlib.Path) -> object:
        (new / "config.toml").write_text("racer\n", encoding="utf-8")
        return real_copy(source, target)

    monkeypatch.setattr(shutil, "copy2", racing_copy)

    assert migrate(folders, [(old / "config", new)]) == {}

    assert (new / "config.toml").read_text(encoding="utf-8") == "a = 1\n"
    [aside] = _asides(folders, "config")
    assert (aside / "config.toml").read_text(encoding="utf-8") == "racer\n"


def test_copies_a_symlink_as_the_file_it_points_to(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    (old / "config" / "link").symlink_to("config.toml")

    migrate(folders, [(old / "config", folders["config"])])

    link = folders["config"] / "link"
    assert not link.is_symlink()
    assert link.read_text(encoding="utf-8") == "a = 1\n"


def test_the_lock_file_keeps_its_content(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]
    new.mkdir(parents=True)
    (new / LOCK).write_text("kept", encoding="utf-8")

    migrate(folders, [(old / "config", new)])

    assert (new / LOCK).read_text(encoding="utf-8") == "kept"


def test_a_symlinked_lock_file_stops_the_folder(tmp_path: pathlib.Path) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]
    new.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.write_text("kept", encoding="utf-8")
    (new / LOCK).symlink_to(outside)

    failures = migrate(folders, [(old / "config", new)])

    assert list(failures) == ["config"]
    assert outside.read_text(encoding="utf-8") == "kept"
    assert not (new / "config.toml").exists()


@pytest.mark.parametrize("link", ["", "plugins"])
def test_never_copies_through_a_symlinked_destination_folder(
    tmp_path: pathlib.Path,
    link: str,
) -> None:
    old, folders = _layout(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (folders["config"] / link).parent.mkdir(parents=True, exist_ok=True)
    (folders["config"] / link).symlink_to(outside)

    migrate(folders, [(old / "config", folders["config"])])

    assert list(outside.iterdir()) == []


def test_new_folders_are_private_and_files_keep_their_mode(
    tmp_path: pathlib.Path,
) -> None:
    old, folders = _layout(tmp_path)
    (old / "config" / "plugins" / "shared").mkdir(mode=0o755)
    (old / "config" / "plugins" / "shared").chmod(0o755)
    (old / "config" / "plugins" / "x").chmod(0o640)
    new = folders["config"]

    migrate(folders, [(old / "config", new)])

    assert new.stat().st_mode & 0o777 == 0o700
    assert (new / "plugins").stat().st_mode & 0o777 == 0o700
    assert (new / "plugins" / "shared").stat().st_mode & 0o777 == 0o700
    assert (new / "plugins" / "x").stat().st_mode & 0o777 == 0o640


def test_a_failed_folder_is_reported_left_unready_and_redone(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, folders = _layout(tmp_path)
    copies = [(old / "config", folders["config"])]
    real_copy = shutil.copy2

    def failing_copy(source: str | pathlib.Path, target: str | pathlib.Path) -> object:
        if pathlib.Path(source).name == "x":
            raise OSError("disk full")
        return real_copy(source, target)

    monkeypatch.setattr(shutil, "copy2", failing_copy)

    assert list(migrate(folders, copies)) == ["config"]
    assert _names(folders["config"]) == [LOCK]
    assert unready_kinds(folders, copies) == {"config"}

    monkeypatch.setattr(shutil, "copy2", real_copy)
    assert migrate(folders, copies) == {}
    assert (folders["config"] / "plugins" / "x").exists()


@pytest.mark.parametrize("kind_of_blocker", ["file", "symlink"])
def test_a_file_or_symlink_at_a_new_folder_is_a_conflict_and_is_kept(
    tmp_path: pathlib.Path,
    kind_of_blocker: str,
) -> None:
    old, folders = _layout(tmp_path)
    new = folders["config"]
    new.parent.mkdir(parents=True)
    if kind_of_blocker == "file":
        new.write_text("mine", encoding="utf-8")
    else:
        new.symlink_to(tmp_path)

    failures = migrate(folders, [(old / "config", new)])

    assert list(failures) == ["config"]
    assert unready_kinds(folders, [(old / "config", new)]) == {"config"}
    assert new.is_symlink() == (kind_of_blocker == "symlink")


def test_a_failed_folder_does_not_undo_a_published_one(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, folders = _layout(tmp_path)
    (old / "state").mkdir()
    (old / "state" / "log").write_text("l", encoding="utf-8")
    real_copy = shutil.copy2

    def copy(source: str | pathlib.Path, target: str | pathlib.Path) -> object:
        if pathlib.Path(source).name == "log":
            raise OSError("disk full")
        return real_copy(source, target)

    monkeypatch.setattr(shutil, "copy2", copy)
    copies = [(old / "config", folders["config"]), (old / "state", folders["state"])]

    assert list(migrate(folders, copies)) == ["state"]
    assert (folders["config"] / "config.toml").exists()
    assert unready_kinds(folders, copies) == {"state"}


def test_a_folder_published_during_the_lock_wait_is_skipped(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    old, folders = _layout(tmp_path)
    copies = [(old / "config", folders["config"])]
    real_flock = fcntl.flock
    other_results: list[dict[str, str]] = []

    def flock_after_other_process_published(lock_file: int, operation: int) -> None:
        monkeypatch.setattr(fcntl, "flock", real_flock)
        other_results.append(migrate(folders, copies))
        real_flock(lock_file, operation)

    monkeypatch.setattr(fcntl, "flock", flock_after_other_process_published)

    assert migrate(folders, copies) == {}

    assert other_results == [{}]
    assert (folders["config"] / "config.toml").read_text(encoding="utf-8") == "a = 1\n"
    assert not _asides(folders, "config")
