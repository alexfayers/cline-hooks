from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import pytest

from cline_hooks.core.plugin import HookResult, HooksPlugin, hookimpl
from cline_hooks.core.vocabulary import CanonicalHook, CanonicalTool, PluginScope
from cline_hooks.plugins.build_tools import BuildToolsPlugin, all_build_commands

if TYPE_CHECKING:
    from collections.abc import Callable


class FakeBuildPlugin(HooksPlugin):
    @hookimpl
    def build_commands(self) -> frozenset[str]:
        return frozenset({"fakebuild"})


class TestBuildToolsPluginBuildCommands:
    def test_contributed_commands_join_the_defaults(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(BuildToolsPlugin(), FakeBuildPlugin())

        assert all_build_commands() == frozenset({"just", "pnpm", "npm", "pytest", "flutter", "dart", "fakebuild"})


class TestBuildToolsPluginWorkspaceContext:
    def test_on_hook_returns_none_for_unhandled_hook(self) -> None:
        plugin = BuildToolsPlugin()
        assert plugin.on_hook("TaskStart", logger=logging.getLogger("test"), workspace_roots=[]) is None


def _post_tool_use(tool_name: str, command: str, hook_name: str = CanonicalHook.POST_TOOL_USE) -> HookResult | None:
    return BuildToolsPlugin().on_hook(
        hook_name,
        logger=logging.getLogger("test"),
        tool_name=tool_name,
        parameters={"command": command},
        tool_result="BUILD FAILED: boom",
    )


class TestBuildToolsPluginFailureNotice:
    @pytest.mark.parametrize(
        "command",
        [
            "just",
            "cd repo && pytest -x",
            "npm run build > log 2>&1",
            "timeout 1800 just test",
            "uv run pytest",
            "bash -c 'just test'",
            "find . -name x | xargs pytest",
            "just 'unclosed",
        ],
    )
    def test_build_command_failure_alerts(self, use_plugins: Callable[..., None], command: str) -> None:
        use_plugins(BuildToolsPlugin())

        result = _post_tool_use(CanonicalTool.SHELL, command)

        assert result is not None
        assert result.notes == ["The build failed! It did NOT pass. It FAILED!!"]

    @pytest.mark.parametrize(
        ("tool_name", "command"),
        [
            (CanonicalTool.SHELL, "grep -rn 'BUILD FAILED' src"),
            (CanonicalTool.SHELL, "just --help"),
            (CanonicalTool.SHELL, "uv run pytest --version"),
            (CanonicalTool.SHELL, "echo 'unclosed"),
            (CanonicalTool.READ, "just"),
        ],
    )
    def test_non_build_result_with_marker_does_not_alert(
        self, use_plugins: Callable[..., None], tool_name: str, command: str
    ) -> None:
        use_plugins(BuildToolsPlugin())

        assert _post_tool_use(tool_name, command) is None

    def test_contributed_build_command_failure_alerts(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(BuildToolsPlugin(), FakeBuildPlugin())

        assert _post_tool_use(CanonicalTool.SHELL, "timeout 60 fakebuild") is not None

    def test_failed_build_tool_call_alerts(self, use_plugins: Callable[..., None]) -> None:
        use_plugins(BuildToolsPlugin())

        assert _post_tool_use(CanonicalTool.SHELL, "just", PluginScope.TOOL_FAILED) is not None
