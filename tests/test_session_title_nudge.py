"""A main session with no title the user chose gets a nudge to set one."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pytest

from cline_hooks.core.protocol import set_protocol
from cline_hooks.core.vocabulary import CanonicalHook
from cline_hooks.frontends.claude_code.protocol import ClaudeCodeProtocol
from cline_hooks.frontends.pi.protocol import PiProtocol
from cline_hooks.plugins.nudges import NudgesPlugin
from tests.conftest import CanonicalProtocol

_CLAUDE_PROMPT = {"type": "user", "message": {"role": "user", "content": "hello"}}
_PI_PROMPT = {"type": "message", "id": "1", "parentId": None, "message": {"role": "user", "content": "hello"}}


def _transcript(tmp_path: Path, *entries: dict[str, Any]) -> str:
    path = tmp_path / "session.jsonl"
    path.write_text("".join(json.dumps(entry) + "\n" for entry in entries), encoding="utf-8")
    return str(path)


def _title_note(transcript_path: str, *, task_id: str = "task-1", agent_id: str = "") -> str | None:
    result = NudgesPlugin().on_hook(
        CanonicalHook.USER_PROMPT_SUBMIT,
        logger=logging.getLogger(__name__),
        task_id=task_id,
        message="do the thing",
        transcript_path=transcript_path,
        agent_id=agent_id,
    )
    notes = [note for note in (result.notes if result else []) if "title" in str(note)]
    return str(notes[0]) if notes else None


@pytest.fixture(autouse=True)
def claude_code() -> None:
    set_protocol(ClaudeCodeProtocol())


def test_an_untitled_session_is_nudged_on_its_first_prompt_and_every_twentieth_after(tmp_path: Path) -> None:
    path = _transcript(tmp_path, _CLAUDE_PROMPT)
    nudged = [number for number in range(1, 62) if _title_note(path) is not None]
    assert nudged == [1, 21, 41, 61]
    assert "/rename" in (_title_note(_transcript(tmp_path, _CLAUDE_PROMPT), task_id="task-2") or "")


def test_an_automatic_title_does_not_count(tmp_path: Path) -> None:
    path = _transcript(tmp_path, _CLAUDE_PROMPT, {"type": "ai-title", "aiTitle": "Fix the build"})
    assert _title_note(path) is not None


def test_a_title_the_user_set_ends_the_nudges(tmp_path: Path) -> None:
    path = _transcript(tmp_path, _CLAUDE_PROMPT)
    assert _title_note(path) is not None
    with Path(path).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"type": "custom-title", "customTitle": "late-title"}) + "\n")
    assert [_title_note(path) for _ in range(40)] == [None] * 40


def test_a_subagent_is_never_nudged(tmp_path: Path) -> None:
    assert _title_note(_transcript(tmp_path, _CLAUDE_PROMPT), agent_id="agent-1") is None


def test_a_new_task_starts_the_count_again(tmp_path: Path) -> None:
    path = _transcript(tmp_path, _CLAUDE_PROMPT)
    assert _title_note(path) is not None
    assert _title_note(path) is None
    NudgesPlugin().on_hook(CanonicalHook.TASK_START, logger=logging.getLogger(__name__), task_id="task-1")
    assert _title_note(path) is not None


def test_an_unreadable_transcript_gets_one_note_and_no_more(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing.jsonl")
    first = _title_note(missing)
    assert first is not None
    assert "cannot read" in first
    assert [_title_note(missing) for _ in range(40)] == [None] * 40


def test_a_frontend_without_session_titles_is_never_nudged(tmp_path: Path) -> None:
    set_protocol(CanonicalProtocol())
    assert _title_note(_transcript(tmp_path, _CLAUDE_PROMPT)) is None


def test_a_pi_session_named_with_slash_name_is_not_nudged(tmp_path: Path) -> None:
    set_protocol(PiProtocol())
    untitled = _transcript(tmp_path, {"type": "session", "id": "s"}, _PI_PROMPT)
    note = _title_note(untitled)
    assert note is not None
    assert "/name" in note
    named = {"type": "session_info", "id": "2", "parentId": "1", "name": "refactor-auth"}
    assert _title_note(_transcript(tmp_path, {"type": "session", "id": "s"}, _PI_PROMPT, named), task_id="t2") is None
