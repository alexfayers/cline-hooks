# Frontends

## Install targets

`cline-hook install <assistant>` writes to:

| Assistant | Writes to |
|-----------|-----------|
| Antigravity | `~/.gemini/config/hooks.json` |
| Claude Code | `~/.claude/settings.json` |
| Codex | `~/.codex/hooks.json` |
| Kiro | The agent config you give, which must already exist |
| OpenCode | `plugins/cline-hooks.ts` in `$OPENCODE_CONFIG_DIR`, `$XDG_CONFIG_HOME/opencode` or `~/.config/opencode` |
| Pi | `~/.pi/agent/extensions/cline-hooks.ts` (or under `$PI_CODING_AGENT_DIR`) |

A rerun repoints only entries whose binary is missing. `--force` repoints all of them. The Pi extension and the OpenCode plugin are always repointed.

Pi and OpenCode (2.x) have no command hooks. A bridge extension or plugin relays their events to `cline-hook`.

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
