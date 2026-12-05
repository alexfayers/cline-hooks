from __future__ import annotations

import time
from types import SimpleNamespace
from typing import TYPE_CHECKING

from cline_hooks.state import finished
from cline_hooks.state.finished import finished_keys, live_keys, mark_finished, mark_started, reset, touch_live

if TYPE_CHECKING:
    import pytest

_TASK = "task-1"


class TestFinishedTracker:
    def test_mark_is_idempotent_and_scoped_to_the_task_prefix(self) -> None:
        mark_finished(f"{_TASK}:agent-a")
        mark_finished(f"{_TASK}:agent-a")
        mark_finished("task-10:agent-a")
        assert finished_keys(_TASK) == {f"{_TASK}:agent-a"}

    def test_reset_clears_only_the_task(self) -> None:
        mark_finished(f"{_TASK}:agent-a")
        mark_finished("task-10:agent-a")
        reset(_TASK)
        assert finished_keys(_TASK) == set()
        assert finished_keys("task-10") == {"task-10:agent-a"}


class TestLiveExpiry:
    def test_a_subagent_that_went_silent_stops_counting_as_live(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mark_started(f"{_TASK}:agent-a")
        mark_started(f"{_TASK}:agent-b")
        later = time.time() + 31 * 60
        monkeypatch.setattr(finished, "time", SimpleNamespace(time=lambda: later))
        touch_live(f"{_TASK}:agent-b")
        assert live_keys(_TASK) == {f"{_TASK}:agent-b"}
