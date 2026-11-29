# Configuration

| Variable | Effect |
|----------|--------|
| `CLINE_HOOKS_DATA_DIR` | Where state files and `cline-hooks.log` live. Default: `cline-hooks/state` under `$LLM_PROMPTS_HOME`, else `$XDG_DATA_HOME/llm-prompts`, else `~/.local/share/llm-prompts`. The first run copies the old platform data directory there and keeps the old files. The log rotates at 10 MB and keeps 3 backups. |
| `LLM_PROMPTS_HOME` | The root shared with llm-prompts and mcp-memory, one folder per tool. |
| `CLINE_HOOKS_FRONTEND` | The assistant to load. Unset, it is detected from the payload. |
| `CLINE_HOOKS_PUSH_BLOCK_MARKERS` | Comma-separated file or directory names. `git push` is blocked in a repo with one of them at or above its root. Empty by default. |
| `CLINE_HOOKS_MAX_MEMORY_MB` | Data-segment cap (`RLIMIT_DATA`) in MB for one hook process and its git commands. Default 640. A hook that runs out of memory or its 30 seconds of CPU allows the tool call. |
| `CLINE_HOOKS_DEV_BIN_DIR` | Directory searched first for `cline-hook` on install, even inside a virtual environment. Prints a warning. |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` | Any non-empty value turns on the delegation nudges. |
| `PI_CODING_AGENT_DIR` | Pi's agent directory for `install pi`. Default `~/.pi/agent`. |
| `PI_CONTEXT_WORKTREE` | Set by pi-context for a writer delegate. The pi frontend sends it as the payload's `cwd`. |
| `HERDR_PANE_ID` | The session's Herdr pane, read by the handoff acknowledgement plugin. |

## Commands

| Command | Does |
|---------|------|
| `cline-hook` | Reads one hook payload from stdin. The assistants run this. |
| `cline-hook install <assistant> [target] [--force]` | Registers the hooks. Installs use the user-wide `cline-hook`, never one in a virtual environment. |
| `cline-hook uninstall <assistant> [target]` | Removes only the cline-hooks entries. |
| `cline-hook plugins` | Lists loaded plugins, their extension points, whether each is enabled and whether the set validates. Exits 1 and names each plugin that failed to load on stderr. |
| `cline-hook plugins --disable <Name> [--reason <text>]` | Turns a plugin off in every session. The reason and time show in the plugin list. Names match case-insensitively. |
| `cline-hook plugins --enable <Name>` | Turns a disabled plugin back on. Also removes the entry of a disabled plugin that is no longer installed. |
| `cline-hook retro-count --get` / `--reset` | Prints or resets the sessions since the last retrospective. |
| `cline-hook unlock [path]` | Drops the session's file and working tree locks, or only the lock on `path`. |
| `cline-hook handoff-ack --clear` | Releases sessions blocked on a handoff acknowledgement. |
| `cline-hook serve` / `--stop` | Starts or stops the Linux hook server. It listens on `hook.sock` in `$XDG_RUNTIME_DIR/cline-hooks`, else `~/.cache/cline-hooks/run`, and runs each request in a forked child. One server runs per user. It stops after 30 idle minutes or when newer code is installed. Nothing starts it yet. |
