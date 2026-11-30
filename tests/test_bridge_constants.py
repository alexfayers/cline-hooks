from __future__ import annotations

from pathlib import Path
import re

import pytest

from cline_hooks import server
from cline_hooks.core.protocol import BLOCK_EXIT_CODE
from cline_hooks.core.vocabulary import CanonicalTool
from cline_hooks.frontends.opencode import OpencodeProtocol
from cline_hooks.frontends.pi import PiProtocol

FRONTENDS = Path(__file__).parents[1] / "src" / "cline_hooks" / "frontends"
PI_BRIDGE = (FRONTENDS / "pi" / "extension.ts").read_text(encoding="utf-8")
OPENCODE_BRIDGE = (FRONTENDS / "opencode" / "plugin.ts").read_text(encoding="utf-8")


def _constant(bridge: str, name: str) -> str:
    match = re.search(rf"^const {name} = (.+);$", bridge, re.MULTILINE)
    assert match, f"{name} is not defined"
    return match.group(1)


@pytest.mark.parametrize("bridge", [PI_BRIDGE, OPENCODE_BRIDGE], ids=["pi", "opencode"])
def test_bridge_blocks_on_the_python_block_exit_code(bridge: str) -> None:
    assert int(_constant(bridge, "BLOCK_EXIT_CODE")) == BLOCK_EXIT_CODE


@pytest.mark.parametrize(
    ("bridge", "protocol"), [(PI_BRIDGE, PiProtocol), (OPENCODE_BRIDGE, OpencodeProtocol)], ids=["pi", "opencode"]
)
def test_bridge_sends_only_the_registered_hook_names(
    bridge: str, protocol: type[PiProtocol | OpencodeProtocol]
) -> None:
    sent = set(re.findall(r'hook_event_name: "([^"]+)"', bridge))
    assert sent == {registration.native_name for registration in protocol.supported_hooks.values()}


def test_pi_bridge_snapshots_every_pi_shell_tool() -> None:
    shell_tools = {name for name, tool in PiProtocol.tool_map.items() if tool == CanonicalTool.SHELL}
    assert set(re.findall(r'"([^"]+)"', _constant(PI_BRIDGE, "SHELL_TOOLS"))) == shell_tools


def test_pi_hook_timeout_outlasts_a_served_call() -> None:
    hook_timeout_ms = int(_constant(PI_BRIDGE, "HOOK_TIMEOUT_MS").replace("_", ""))
    assert hook_timeout_ms > (server._ACK_SECONDS + server._CHILD_DEADLINE_SECONDS) * 1000
