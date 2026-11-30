from __future__ import annotations

import subprocess
from typing import TYPE_CHECKING

from cline_hooks.core.git import run_git

if TYPE_CHECKING:
    from pathlib import Path

    from pytest_mock import MockerFixture


def test_a_git_call_that_times_out_returns_none(tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch("cline_hooks.core.git.subprocess.run", side_effect=subprocess.TimeoutExpired("git", 5))

    assert run_git(tmp_path, "status") is None
