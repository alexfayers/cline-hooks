"""Copy a tool's files from its old folders into its folders, once per folder."""

from __future__ import annotations

import collections.abc
import contextlib
import errno
import fcntl
import os
import pathlib
import shutil
import tempfile

from .tool_paths import KINDS

Path = pathlib.Path
Copies = collections.abc.Iterable[tuple[Path, Path]]
CopyList = list[tuple[Path, Path]]
Folders = collections.abc.Mapping[str, Path]
MARKER = ".migrated"
LOCK = ".migrate.lock"


def _private_dir(path: Path) -> None:
    """Make sure ``path`` is a real folder, creating it as ``0700``.

    Raises:
        NotADirectoryError: ``path`` is a symlink or not a folder.
    """
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        if path.is_symlink() or not path.is_dir():
            message = "not a real folder"
            raise NotADirectoryError(errno.ENOTDIR, message, str(path)) from None


def _private_dirs(top: Path, path: Path) -> None:
    """Make each folder from ``top`` down to ``path`` a real folder.

    Raises:
        NotADirectoryError: A folder on the way is a symlink or not a folder.
    """
    relative = path.relative_to(top)
    for folder in (*reversed(relative.parents), relative):
        _private_dir(top / folder)


def _copy_missing(old: Path, new: Path, ancestors: tuple[Path, ...] = ()) -> None:
    """Copy each file under ``old`` to ``new``.

    ``new.parent`` MUST already be a real folder. Symlinks are copied as the file they point to,
    so a copy never leads back to ``old``.

    Raises:
        OSError: A file could not be copied, or a folder holds the other or links back to itself.
            The other files are still copied.
    """
    failed: OSError | None = None
    if old.is_dir():
        real_old, real_new = old.resolve(), new.resolve()
        if real_old in ancestors or real_old.is_relative_to(real_new):
            raise OSError(errno.ELOOP, "folder holds itself", str(old))
        if real_new.is_relative_to(real_old):
            raise OSError(errno.EINVAL, "destination is inside the source", str(old))
        _private_dir(new)
        for child in sorted(old.iterdir()):
            try:
                _copy_missing(child, new / child.name, (*ancestors, real_old))
            except OSError as error:
                failed = error
    elif old.exists():
        shutil.copy2(old, new)
    if failed:
        raise failed


def _is_ready(folder: Path) -> bool:
    """Return whether ``folder`` is a real folder holding the `MARKER` of a finished copy."""
    return folder.is_dir() and not folder.is_symlink() and (folder / MARKER).is_file()


def _kind_of(folders: Folders, path: Path) -> str:
    """Return the kind whose folder holds ``path``, the deepest one when folders nest.

    Raises:
        ValueError: No folder holds ``path``.
    """
    holders = [kind for kind, folder in folders.items() if path.is_relative_to(folder)]
    if not holders:
        raise ValueError(f"{path} is in none of the folders {dict(folders)}")
    return max(holders, key=lambda kind: len(folders[kind].parts))


def _pending(copies: Copies) -> CopyList:
    """Return the copies whose old path exists and is not already the new path."""
    return [(old, new) for old, new in copies if old != new and os.path.lexists(old)]


def unready_kinds(folders: Folders, copies: Copies) -> set[str]:
    """Return the kinds of ``folders`` that have an old path to copy and are not ready.

    A folder is ready when it is a real folder holding the `MARKER` that `migrate` writes last.
    A file, a symlink or a folder that cannot be read is not ready, and is not copied over.
    """
    kinds = {_kind_of(folders, new) for _, new in _pending(copies)}
    ready = set()
    for kind in kinds:
        try:
            if _is_ready(folders[kind]):
                ready.add(kind)
        except OSError:
            pass
    return kinds - ready


def _stage(staging: Path, folder: Path, copies: CopyList) -> None:
    """Copy each old path to its place under ``staging``, as it will sit under ``folder``."""
    for old, new in copies:
        target = staging / new.relative_to(folder)
        if target != staging:
            _private_dirs(staging, target.parent)
        _copy_missing(old, target)


def _is_tool_folder(path: Path) -> bool:
    """Return whether ``path`` is a real folder holding a kind folder, as under the old root."""
    real = path.is_dir() and not path.is_symlink()
    return real and any((path / kind).is_dir() for kind in KINDS)


def _move_in(folder: Path, staging: Path, held: list[Path]) -> str | None:
    """Rename each entry of ``staging`` into ``folder``, then write the `MARKER`.

    An entry already at ``folder`` with the same name is first moved, never overwritten, into a new
    ``<folder>.before-migration-*`` folder next to ``folder``. Other entries of ``folder`` stay.
    An entry that holds an old path in ``held``, or that holds a kind folder like another tool's
    folder under the old root, is never moved.

    Returns:
        Why an entry of ``folder`` may not be moved, or None when every entry is in.

    Raises:
        OSError: An entry could not be moved.
    """
    entries = sorted(staging.iterdir())
    for entry in entries:
        final = folder / entry.name
        holds_old = any(old.is_relative_to(final) for old in held)
        if holds_old or _is_tool_folder(final) or entry.name in {LOCK, MARKER}:
            return f"{final} holds an old path, a tool's old folder or the migration's own files"
    aside: Path | None = None
    for entry in entries:
        final = folder / entry.name
        if os.path.lexists(final):
            if aside is None:
                prefix = f"{folder.name}.before-migration-"
                aside = Path(tempfile.mkdtemp(prefix=prefix, dir=folder.parent))
            final.rename(aside / entry.name)
        # shortcut: a file a process without the lock writes at ``final`` after the move above is
        # replaced, upgrade with renameat2 RENAME_NOREPLACE
        entry.rename(final)
    (folder / MARKER).touch()
    return None


def _publish(folder: Path, copies: CopyList, held: list[Path]) -> str | None:
    """Copy the old paths into a temporary folder in ``folder``, then move them in with `_move_in`.

    Returns:
        Why the folder was not published, or None when it was.
    """
    staging = Path(tempfile.mkdtemp(prefix=".migrating-", dir=folder))
    try:
        _stage(staging, folder, copies)
        return _move_in(folder, staging, held)
    except OSError as error:
        return f"{error.filename or folder}: {error.strerror or error}"
    finally:
        shutil.rmtree(staging, ignore_errors=True)


@contextlib.contextmanager
def _locked(folder: Path) -> collections.abc.Generator[None, None, None]:
    """Make ``folder`` a real folder and hold the lock of its `LOCK` file.

    Raises:
        OSError: The folder or its lock file could not be set up.
    """
    folder.parent.mkdir(parents=True, exist_ok=True)
    _private_dir(folder)
    lock = os.open(folder / LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock) as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield


def _migrate_kind(folder: Path, copies: CopyList, held: list[Path]) -> str | None:
    """Publish ``copies`` into ``folder`` under its lock, unless another run did while this one waited.

    Returns:
        Why the folder was not published, or None when it was or already is.
    """
    try:
        with _locked(folder):
            return None if _is_ready(folder) else _publish(folder, copies, held)
    except OSError as error:
        return f"{error.filename or folder}: {error.strerror or error}"


def migrate(folders: Folders, copies: Copies) -> dict[str, str]:
    """Copy the old paths of each unready folder in ``folders``, keyed by kind, to their new paths.

    Each new path MUST sit under a folder of ``folders``, and may be the folder itself.
    A copy whose old path is its new path is skipped. Old files stay in place.
    Each folder is made a ``0700`` folder if it is missing, and the folders copied into it are ``0700``.
    The copy of a folder's old paths replaces the entries of the same name at the folder, which are
    moved next to it and never overwritten or removed.
    A folder that fails keeps its old paths in use and is tried again by the next run.
    Each folder is handled on its own, so a failure never undoes another folder.

    Returns:
        The reason for each folder that was not published, keyed by kind.
    """
    pending = _pending(copies)
    held = [old for old, _ in pending]
    failures: dict[str, str] = {}
    for kind in sorted(unready_kinds(folders, pending)):
        own = [(old, new) for old, new in pending if _kind_of(folders, new) == kind]
        if reason := _migrate_kind(folders[kind], own, held):
            failures[kind] = reason
    return failures
