# Frontends

## Install targets

`cline-hook install --help` lists each assistant and the file it writes to. Kiro takes an agent config path, which must already exist.

A rerun repoints only entries whose binary is missing. `--force` repoints all of them. The Pi extension and the OpenCode plugin are always repointed.

Pi and OpenCode (2.x) have no command hooks. A bridge extension or plugin in `src/cline_hooks/frontends/<assistant>/` relays their events to `cline-hook`.

- Pi sends `session_compact` as a `TaskStart` with source `compact`. Reminders from tool calls nested in a script arrive on the script's own result.
- OpenCode runs `cline-hook` in the session's directory. It sends `session.start` with a session's first prompt, as `resume` for a session that ran before. It adds prompt context as a synthetic message, renames MCP tools to `mcp__<server>__<tool>`, and checks a `patch` call once per file.
- A blocked OpenCode `session.idle` continues the session with a synthetic message. Child sessions, and sessions still waiting on their own background work, skip this.

## Hook support matrix

The canonical hooks each frontend fires, with its native name.

<!-- HOOK_MATRIX_START -->
| Canonical hook | Antigravity | Claude Code | Codex | Kiro | OpenCode | Pi |
|---|---|---|---|---|---|---|
| PreToolUse | `PreToolUse` | `PreToolUse` | `PreToolUse` | `preToolUse` | `tool.execute.before` | `tool_call` |
| PostToolUse | `PostToolUse` | `PostToolUse` | `PostToolUse` | `postToolUse` | `tool.execute.after` | `tool_result` |
| TaskStart | - | `SessionStart` | `SessionStart` | `agentSpawn` | `session.start` | `session_start` |
| TaskResume | - | - | - | - | - | - |
| TaskCancel | - | - | - | - | - | - |
| TaskComplete | - | - | - | - | - | - |
| UserPromptSubmit | - | `UserPromptSubmit` | `UserPromptSubmit` | `userPromptSubmit` | `session.prompt` | `before_agent_start` |
| PreCompact | - | - | - | - | `session.compaction` | `session_before_compact` |
| Stop | `Stop` | `Stop` | `Stop` | `stop` | `session.idle` | `agent_end` |
| AgentIdle | - | - | - | - | - | `agent_settled` |
| SubagentStart | - | `SubagentStart` | `SubagentStart` | - | - | - |
| SubagentStop | - | `SubagentStop` | `SubagentStop` | - | - | `session_shutdown` |
| SessionEnd | - | `SessionEnd` | `SessionEnd` | - | - | - |
<!-- HOOK_MATRIX_END -->
