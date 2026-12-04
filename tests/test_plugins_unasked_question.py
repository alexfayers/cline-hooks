from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest

from cline_hooks.core.protocol import set_protocol
from cline_hooks.core.vocabulary import CanonicalTool
from cline_hooks.frontends.claude_code import ClaudeCodeProtocol
from cline_hooks.frontends.codex import CodexProtocol
from cline_hooks.frontends.kiro import KiroProtocol
from cline_hooks.frontends.opencode import OpencodeProtocol
from cline_hooks.frontends.pi import PiProtocol
from cline_hooks.plugins.nudges import NudgesPlugin

if TYPE_CHECKING:
    from collections.abc import Callable

    from cline_hooks.core.protocol import Protocol
    from tests.conftest import StubTranscript

    StubTranscriptT = Callable[..., StubTranscript]

_LOGGER = logging.getLogger("test")
_QUESTION = "I found two options. **Which one should I use?**\n"


def _notes(hook_name: str, **kwargs: object) -> list[str]:
    result = NudgesPlugin().on_hook(hook_name, logger=_LOGGER, task_id="task-1", **kwargs)
    return [] if result is None else result.notes


def _stop(closing: str = _QUESTION, **kwargs: object) -> list[str]:
    notes = _notes("Stop", transcript_path="session.jsonl", last_assistant_message=closing, **kwargs)
    return [note for note in notes if "ASK TOOL" in note]


@pytest.fixture(autouse=True)
def claude_code() -> None:
    set_protocol(ClaudeCodeProtocol())


@pytest.mark.parametrize(
    ("protocol", "ask_tool"),
    [
        (ClaudeCodeProtocol(), "AskUserQuestion"),
        (CodexProtocol(), "request_user_input"),
        (OpencodeProtocol(), "question"),
        (PiProtocol(), "ask_user"),
    ],
)
def test_a_turn_ending_on_a_question_names_the_frontends_ask_tool(protocol: Protocol, ask_tool: str) -> None:
    set_protocol(protocol)
    assert ask_tool in _stop()[0]


def test_a_question_earlier_in_the_turn_is_not_a_closing_question() -> None:
    assert _stop("Is the build green? It is. The fix is committed.") == []


def test_an_ask_tool_call_this_turn_silences_the_nudge() -> None:
    _notes("UserPromptSubmit", message="do the thing")
    _notes("PostToolUse", tool_name=CanonicalTool.ASK_USER, parameters={})
    assert _stop() == []


def test_a_new_user_prompt_forgets_the_last_turns_ask_tool_call() -> None:
    _notes("PostToolUse", tool_name=CanonicalTool.ASK_USER, parameters={})
    _notes("UserPromptSubmit", message="do the next thing")
    assert _stop()


def test_a_subagent_is_never_nudged() -> None:
    assert _stop(agent_id="agent-1") == []


def test_a_frontend_without_an_ask_tool_is_never_nudged() -> None:
    set_protocol(KiroProtocol())
    assert _stop() == []


def test_a_question_before_a_tool_call_is_not_the_closing_response(stub_transcript: StubTranscriptT) -> None:
    stub_transcript(text=_QUESTION)
    assert _stop("") == []


@pytest.mark.parametrize("closing", ['The user asked "should we ship?"', "The guard matches `endswith('?')`"])
def test_a_statement_ending_in_a_quoted_question_is_not_a_question(closing: str) -> None:
    assert _stop(closing) == []


@pytest.mark.parametrize(
    ("protocol", "other_tool"),
    [(ClaudeCodeProtocol(), "request_user_input"), (CodexProtocol(), "AskUserQuestion")],
)
def test_each_frontend_names_only_its_own_ask_tool(protocol: Protocol, other_tool: str) -> None:
    set_protocol(protocol)
    assert other_tool not in _stop()[0]


def test_a_frontend_with_no_transcript_path_is_still_nudged() -> None:
    notes = _notes("Stop", last_assistant_message=_QUESTION)
    assert any("ASK TOOL" in note for note in notes)
