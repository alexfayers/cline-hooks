from __future__ import annotations

import logging

import pytest

from cline_hooks.core.vocabulary import CanonicalHook, CanonicalTool
from cline_hooks.handlers.ai_tells import find_ai_tells
from cline_hooks.plugins.nudges import NudgesPlugin
from cline_hooks.plugins.tool_guards import ToolGuardsPlugin

_LOGGER = logging.getLogger("test")


@pytest.mark.parametrize(
    ("text", "tells"),
    [
        ("This is a footgun.", ["footgun"]),
        ("The load-bearing check stays.", ["load-bearing"]),
        ("Let's delve into the parser and make it Seamless.", ["delve", "Seamless"]),
        ("We are leveraging the cache, so we leverage it again.", ["leveraging", "leverage"]),
        ("This will elevate the docs.", ["elevate"]),
        (
            "A testament to a pivotal, meticulous tapestry in the realm of tests.",
            [
                "testament",
                "pivotal",
                "meticulous",
                "tapestry",
                "realm",
            ],
        ),
    ],
)
def test_ai_tell_words_are_found(text: str, tells: list[str]) -> None:
    assert sorted(find_ai_tells(text)) == sorted(tells)


@pytest.mark.parametrize(
    "text",
    [
        "Unlock the mutex before returning.",
        "The process runs with elevated privileges.",
        "Financial leverage is a noun here.",
        "The realms_file setting and footguns_count field are identifiers.",
    ],
)
def test_ordinary_technical_words_are_not_ai_tells(text: str) -> None:
    assert find_ai_tells(text) == []


def test_a_file_edit_adding_an_ai_tell_gets_a_note() -> None:
    result = ToolGuardsPlugin().on_hook(
        CanonicalHook.PRE_TOOL_USE,
        logger=_LOGGER,
        tool_name=CanonicalTool.WRITE,
        parameters={"path": "docs/guide.md", "diff": "------- SEARCH\n=======\nA seamless setup.\n+++++++ REPLACE"},
    )
    assert result is not None
    assert any("seamless" in note for note in result.notes)


@pytest.mark.parametrize(
    ("path", "diff"),
    [
        ("docs/guide.md", "------- SEARCH\nA seamless setup.\n=======\nA setup.\n+++++++ REPLACE"),
        ("src/auth.py", "------- SEARCH\n=======\nrealm = config.realm\n+++++++ REPLACE"),
        ("docs/guide.md", "------- SEARCH\nA seamless setup.\n=======\nA seamless install.\n+++++++ REPLACE"),
    ],
)
def test_a_file_edit_adding_no_ai_tell_to_prose_gets_no_note(path: str, diff: str) -> None:
    result = ToolGuardsPlugin().on_hook(
        CanonicalHook.PRE_TOOL_USE,
        logger=_LOGGER,
        tool_name=CanonicalTool.EDIT,
        parameters={"path": path, "diff": diff},
    )
    assert result is None


def test_a_turn_ending_with_an_ai_tell_gets_a_nudge() -> None:
    result = NudgesPlugin().on_hook(
        CanonicalHook.STOP,
        logger=_LOGGER,
        task_id="task-1",
        last_assistant_message="The fix is pivotal.",
    )
    assert result is not None
    assert any("pivotal" in note for note in result.notes)
