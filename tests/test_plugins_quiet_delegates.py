from __future__ import annotations

import logging

import pytest

from cline_hooks.core.protocol import set_protocol
from cline_hooks.frontends.claude_code import ClaudeCodeProtocol
from cline_hooks.plugins.nudges import NudgesPlugin
from cline_hooks.state.finished import mark_finished, mark_started

_LOGGER = logging.getLogger("test")


def _stop(**kwargs: object) -> list[str]:
    result = NudgesPlugin().on_hook("Stop", logger=_LOGGER, task_id="task-1", **kwargs)
    return [note for note in ([] if result is None else result.notes) if "DELEGATES STOPPED" in note]


@pytest.fixture(autouse=True)
def claude_code() -> None:
    set_protocol(ClaudeCodeProtocol())


def test_every_delegate_stopping_while_the_lead_waits_nudges_the_lead_once() -> None:
    mark_started("task-1:agent-1")
    mark_started("task-1:agent-2")
    assert _stop() == []
    mark_finished("task-1:agent-1")
    assert _stop() == []
    mark_finished("task-1:agent-2")
    assert len(_stop()) == 1
    assert _stop() == []


def test_delegates_that_finish_within_the_leads_turn_do_not_nudge() -> None:
    mark_started("task-1:agent-1")
    mark_finished("task-1:agent-1")
    assert _stop() == []
