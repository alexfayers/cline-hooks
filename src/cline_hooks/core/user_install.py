# ruff: file-ignore[print]
"""Locate binaries of the user-wide install, never those of a project virtual environment."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

from cline_hooks.state.config_file import env_name

DEV_BIN_DIR_ENV = env_name("dev_bin_dir")


def _dev_bin_dir() -> Path | None:
    from cline_hooks.settings import load_settings  # ruff: ignore[import-outside-top-level]

    return load_settings().dev_bin_dir


def is_venv_scripts_dir(directory: Path) -> bool:
    """Report whether a directory holds the scripts of a virtual environment.

    Args:
        directory: A directory such as one from `PATH`.

    Returns:
        True where the directory (links followed) has a parent holding a `pyvenv.cfg`.
    """
    return (directory.resolve().parent / "pyvenv.cfg").exists()


def user_path(path: str | None = None) -> str:
    """Build a `PATH` without virtual environment scripts directories.

    Args:
        path: The `PATH` to filter, defaulting to the current one.

    Returns:
        The entries that are not virtual environment scripts directories, led by
        the directory named by the `dev_bin_dir` setting where that is set.
    """
    entries = (os.environ.get("PATH", "") if path is None else path).split(os.pathsep)
    kept = [entry for entry in entries if entry and not is_venv_scripts_dir(Path(entry))]
    dev_dir = _dev_bin_dir()
    return os.pathsep.join([str(dev_dir), *kept] if dev_dir else kept)


def resolve_user_binary(name: str) -> Path | None:
    """Find a binary of the user-wide install.

    Args:
        name: The binary's file name.

    Returns:
        The path as found on `PATH`, without resolving links, or None where absent.
        A binary found through the `dev_bin_dir` setting is reported on stderr.
    """
    found = shutil.which(name, path=user_path())
    if not found:
        return None
    dev_dir = _dev_bin_dir()
    if dev_dir and Path(found).parent == dev_dir:
        print(f"warning: using {found} from the dev_bin_dir setting", file=sys.stderr)
    return Path(found)
