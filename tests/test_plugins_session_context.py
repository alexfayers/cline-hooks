from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from cline_hooks.core.plugin import collect_hook_results, load_plugins
from cline_hooks.core.protocol import set_protocol
from cline_hooks.frontends.claude_code.protocol import ClaudeCodeProtocol
from cline_hooks.frontends.pi.protocol import PiProtocol
from cline_hooks.handlers.other_agents import MAX_OTHER_AGENTS
from cline_hooks.plugins.session_context import SessionContextPlugin

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def agent(index: int) -> dict[str, object]:
    return {
        "cwd": f"/ws/{index}",
        "kind": "background",
        "sessionId": f"s{index}",
        "name": f"job-{index}",
        "state": "working",
    }


def start_notes(use_plugins: Callable[..., None], task_id: str = "s0", agent_id: str = "") -> str:
    use_plugins(SessionContextPlugin())
    return "\n".join(
        collect_hook_results(load_plugins(), "TaskStart", task_id=task_id, workspace_roots=[], agent_id=agent_id).notes
    )


def test_other_running_agents_are_listed_without_the_session_itself(
    use_plugins: Callable[..., None], agents_cli: Callable[[str], object]
) -> None:
    set_protocol(ClaudeCodeProtocol("SessionStart"))
    agents_cli(json.dumps([agent(index) for index in range(MAX_OTHER_AGENTS + 2)]))

    lines = start_notes(use_plugins).splitlines()

    shown = lines[lines.index("Other agents:") + 1 :]
    assert shown[0] == "  background working /ws/1 - job-1"
    assert shown[-1] == "  +1 more"
    assert len(shown) == MAX_OTHER_AGENTS + 1
    assert not any("/ws/0 " in line for line in shown)


def test_a_subagent_leaves_its_own_session_out_of_the_list(
    use_plugins: Callable[..., None], agents_cli: Callable[[str], object]
) -> None:
    set_protocol(ClaudeCodeProtocol("SessionStart"))
    agents_cli(json.dumps([agent(0), agent(1)]))

    notes = start_notes(use_plugins, task_id="s0:sub-1", agent_id="sub-1")

    assert "/ws/1 " in notes
    assert "/ws/0 " not in notes


@pytest.mark.parametrize("output", ["", "not json", "{}"])
def test_no_section_when_the_listing_fails_or_is_empty(
    use_plugins: Callable[..., None], agents_cli: Callable[[str], object], output: str
) -> None:
    set_protocol(ClaudeCodeProtocol("SessionStart"))
    agents_cli(output)

    assert "Other agents" not in start_notes(use_plugins)


def test_no_section_where_the_listing_command_is_missing(
    use_plugins: Callable[..., None], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    set_protocol(ClaudeCodeProtocol("SessionStart"))
    monkeypatch.setenv("PATH", str(tmp_path))

    assert "Other agents" not in start_notes(use_plugins)


def test_a_frontend_without_an_agent_listing_adds_no_section(
    use_plugins: Callable[..., None], agents_cli: Callable[[str], object]
) -> None:
    set_protocol(PiProtocol())
    agents_cli(json.dumps([agent(1)]))

    assert "Other agents" not in start_notes(use_plugins)
