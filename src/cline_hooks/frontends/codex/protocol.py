"""Codex hook protocol."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, NoReturn

from cline_hooks.core.frontend import frontend
from cline_hooks.core.protocol import exit_allow, exit_block
from cline_hooks.core.vocabulary import CanonicalTool
from cline_hooks.frontends.claude_code.protocol import ClaudeCodeHookSpec
from cline_hooks.frontends.codex.install import CodexInstaller, home_dir

if TYPE_CHECKING:
    from collections.abc import Mapping

    from cline_hooks.core.protocol import RawPayload


@frontend(
    name="codex",
    display_name="Codex",
    installer=CodexInstaller(),
    skills_dir=lambda: home_dir() / "skills",
)
class CodexProtocol(ClaudeCodeHookSpec):
    """Codex hook protocol.

    Codex reuses Claude Code's hook JSON shape and native tool names, except
    its own ask tool, so it inherits that payload spec: its output channel is
    the plain exit-code contract, and its transcript format is undocumented.
    Nothing distinguishes a Codex invocation from a real Claude Code one, so
    `detect()` is always False and Codex payloads fall through to
    `ClaudeCodeProtocol`, which parses them identically.
    """

    tool_map: ClassVar[Mapping[str, CanonicalTool]] = {
        **{name: tool for name, tool in ClaudeCodeHookSpec.tool_map.items() if tool is not CanonicalTool.ASK_USER},
        "request_user_input": CanonicalTool.ASK_USER,
    }

    @classmethod
    def detect(cls, payload: RawPayload) -> bool:
        """Never detect - nothing distinguishes Codex from Claude Code.

        Returns:
            False, always.
        """
        return False

    def allow(self, message: str | None = None, *, system_message: str | None = None) -> NoReturn:
        """Allow via exit 0, context on stdout."""
        exit_allow(message)

    def block(self, message: str) -> NoReturn:
        """Block via exit 2, error on stderr."""
        exit_block(message)
