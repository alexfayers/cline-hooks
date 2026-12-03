from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from cline_hooks.core.outcome import Disposition, Outcome
from cline_hooks.core.parameters import (
    AttemptCompletionParameters,
    McpToolUse,
    ShellParameters,
)
from cline_hooks.core.payload import rewritten_parameters
from cline_hooks.core.plugin import collect_contributions, collect_hook_results, load_plugins
from cline_hooks.core.protocol import get_protocol
from cline_hooks.core.registry import TOOL_HANDLERS, hook_handler, tool_handler
from cline_hooks.core.vocabulary import (
    KNOWN_TOOLS,
    SHELL_TOOLS,
    CanonicalHook,
    CanonicalTool,
    PluginScope,
)
from cline_hooks.handlers.commands import check_rules, extract_commands, parse_command
from cline_hooks.plugins.command_rules import CommandRulesSpec
from cline_hooks.state.store import TaskStateStore

if TYPE_CHECKING:
    from cline_hooks.core.models import HookInputPostToolUse, HookInputPreToolUse, PostToolUseFields, PreToolUseFields
    from cline_hooks.core.plugin import HooksPlugin

logger = logging.getLogger("hooks.pre_tool_use")


def _hook_result_outcome(
    hook_name: str,
    plugins: list[HooksPlugin],
    task_id: str,
    tool_name: str,
    **kwargs: object,
) -> Outcome:
    """Collect plugin results as an Outcome.

    Args:
        hook_name: The hook or plugin-scope name.
        plugins: Loaded plugin instances.
        task_id: The task identifier.
        tool_name: The tool being validated.
        **kwargs: Additional kwargs passed to on_hook.

    Returns:
        A BLOCK Outcome for a plugin block, an ALLOW Outcome carrying plugin
        notes, otherwise an empty Outcome.
    """
    result = collect_hook_results(plugins, hook_name, task_id=task_id, tool_name=tool_name, **kwargs)
    if result.block:
        return Outcome.block(result.block)
    if result.notes or result.updated_input is not None or result.skills:
        return Outcome.allow(
            *result.notes,
            label="REMINDER",
            updated_input=result.updated_input,
            fallback_note="\n\n".join(result.fallback_notes),
            skills=result.skills,
        )
    return Outcome()


def notify_tool_allowed(
    plugins: list[HooksPlugin],
    hook: HookInputPreToolUse | HookInputPostToolUse,
    fields: PreToolUseFields | PostToolUseFields,
) -> None:
    """Tell plugins that the response carrying a tool call's notes reached the frontend.

    Args:
        plugins: Loaded plugin instances.
        hook: The hook input data.
        fields: The call's PreToolUse or PostToolUse fields.
    """
    collect_hook_results(
        plugins,
        PluginScope.TOOL_ALLOWED,
        task_id=hook.stateKey,
        tool_name=fields.toolName,
        parameters=fields.parameters,
        workspace_roots=hook.workspaceRoots,
        agent_type=hook.agentType,
        agent_id=hook.agentId,
        **fields.frontend_kwargs(),
    )


@tool_handler(CanonicalHook.PRE_TOOL_USE, *SHELL_TOOLS)
def _pre_shell(hook: HookInputPreToolUse, fields: PreToolUseFields, plugins: list[HooksPlugin]) -> Outcome:
    """Enforce command rules and dispatch to plugins' shell guards.

    Args:
        hook: The hook input data.
        fields: The PreToolUse fields.
        plugins: Loaded plugin instances.

    Returns:
        A BLOCK Outcome for a violated command rule, otherwise the
        plugin-derived Outcome.
    """
    command: str = ShellParameters.build(fields.parameters).command
    if not command:
        return Outcome()

    import bashlex.errors  # ruff: ignore[import-outside-top-level]

    try:
        parsed = parse_command(command)
    except (bashlex.errors.ParsingError, NotImplementedError):
        logger.debug("Failed to parse command (unsupported shell syntax): %s", command)
        return Outcome()

    commands = extract_commands(parsed)

    nested = bool(fields.frontend_kwargs().get("parent_tool_call_id"))
    rules = [
        rule
        for contributed in collect_contributions(CommandRulesSpec.command_rules, list)
        for rule in contributed
        if not (nested and rule.top_level_only)
    ]
    violated_rule = check_rules(commands, rules)

    plugin_outcome = _hook_result_outcome(
        PluginScope.PRE_SHELL,
        plugins,
        hook.stateKey,
        fields.toolName,
        command=command,
        parameters=fields.parameters,
        workspace_roots=hook.workspaceRoots,
        agent_type=hook.agentType,
        agent_id=hook.agentId,
        is_teammate=hook.isTeammate,
    )
    return Outcome.block(violated_rule.message) if violated_rule else plugin_outcome


@tool_handler(CanonicalHook.PRE_TOOL_USE, CanonicalTool.MCP)
def _pre_mcp(hook: HookInputPreToolUse, fields: PreToolUseFields, plugins: list[HooksPlugin]) -> Outcome:
    """Dispatch a use_mcp_tool call to plugins' PreMcpToolUse handling.

    Args:
        hook: The hook input data.
        fields: The PreToolUse fields.
        plugins: Loaded plugin instances.

    Returns:
        The plugin-derived Outcome for this MCP tool call.
    """
    tool = McpToolUse.build(fields.parameters)
    return _hook_result_outcome(
        PluginScope.PRE_MCP_TOOL_USE,
        plugins,
        hook.stateKey,
        fields.toolName,
        mcp_tool_name=tool.tool_name,
        mcp_arguments=tool.arguments,
        agent_type=hook.agentType,
        agent_id=hook.agentId,
        is_teammate=hook.isTeammate,
        **fields.frontend_kwargs(),
    )


@tool_handler(CanonicalHook.PRE_TOOL_USE, CanonicalTool.ATTEMPT_COMPLETION)
def _pre_attempt_completion(hook: HookInputPreToolUse, fields: PreToolUseFields, plugins: list[HooksPlugin]) -> Outcome:
    """Dispatch attempt_completion validation to plugins.

    Args:
        hook: The hook input data.
        fields: The PreToolUse fields.
        plugins: Loaded plugin instances.

    Returns:
        A BLOCK Outcome for a plugin block, an ALLOW Outcome carrying plugin
        notes, otherwise an empty Outcome.
    """
    task_progress: str = AttemptCompletionParameters.build(fields.parameters).task_progress or ""
    result = collect_hook_results(
        plugins,
        PluginScope.ATTEMPT_COMPLETION,
        task_id=hook.stateKey,
        workspace_roots=hook.workspaceRoots,
        task_progress=task_progress,
        agent_id=hook.agentId,
        is_teammate=hook.isTeammate,
    )
    if result.block:
        return Outcome.block(result.block)
    if result.notes:
        return Outcome.allow("\n\n".join(result.notes), label="IMPORTANT")
    return Outcome()


@hook_handler(CanonicalHook.PRE_TOOL_USE)
def handle_pre_tool_use(hook: HookInputPreToolUse) -> Outcome:
    """Handle PreToolUse hook events.

    Args:
        hook: The hook input data.

    Returns:
        The merged Outcome for this tool call.
    """
    if hook.preToolUse is None:
        return Outcome()

    tool_name = hook.preToolUse.toolName

    if tool_name not in KNOWN_TOOLS:
        logger.debug("Ignoring unhandled tool: %s", tool_name)
        return Outcome()

    logger.info("Called %s", tool_name)

    TaskStateStore().clear_blocks(hook.stateKey, discard_children=False)

    plugins = load_plugins()
    outcome = _hook_result_outcome(
        CanonicalHook.PRE_TOOL_USE,
        plugins,
        hook.stateKey,
        tool_name,
        parameters=hook.preToolUse.parameters,
        raw_tool_name=hook.preToolUse.rawToolName,
        workspace_roots=hook.workspaceRoots,
        agent_type=hook.agentType,
        agent_id=hook.agentId,
        is_teammate=hook.isTeammate,
        **hook.preToolUse.frontend_kwargs(),
    )

    handler = TOOL_HANDLERS.get((CanonicalHook.PRE_TOOL_USE, tool_name))
    if handler is not None:
        fields = hook.preToolUse
        if outcome.updated_input is not None:
            parameters = rewritten_parameters(tool_name, dict(outcome.updated_input))
            fields = fields.model_copy(update={"parameters": parameters})
        outcome = outcome.merge(handler(hook, fields, plugins))

    if outcome.disposition is Disposition.BLOCK:
        TaskStateStore().record_block(hook.stateKey, tool_name, outcome.message or "")
    elif not get_protocol().reports_note_delivery:
        notify_tool_allowed(plugins, hook, hook.preToolUse)

    return outcome
