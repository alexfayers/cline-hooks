"""The one way cline-hooks runs git: a subprocess with a timeout."""

from __future__ import annotations

from pathlib import Path
import subprocess

GIT_TIMEOUT_SECONDS = 5


def run_git(root: str | Path, *args: str) -> str | None:
    """Run a git command in a directory.

    Args:
        root: The directory to run git in.
        *args: The git arguments.

    Returns:
        The command's stdout, or None where git fails or times out.
    """
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],  # ruff: ignore[start-process-with-partial-path]
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def is_repo_root(root: str | Path) -> bool:
    """Return whether a directory is the top level of a git work tree."""
    return run_git(root, "rev-parse", "--show-prefix") == "\n"


def repo_root(directory: str | Path) -> Path | None:
    """Return the top of the work tree holding a directory, or None outside any work tree."""
    top = run_git(directory, "rev-parse", "--show-toplevel")
    return Path(top.strip()) if top and top.strip() else None
