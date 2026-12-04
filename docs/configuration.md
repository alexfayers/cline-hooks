# Configuration

Settings come from the environment, then `config.toml`, then the default. The file is `~/.config/cline-hooks/config.toml`, or `cline-hooks/config/config.toml` under `LLM_PROMPTS_HOME` where that is set (`src/cline_hooks/state/tool_paths.py`). A value that does not fit its type is ignored with a warning that names its source, and only that setting takes its default. A deprecated variable still applies where `config.toml` leaves its setting unset. A `cline-hook` subcommand prints a warning on stderr for each one set, and a hook run logs it. The warning names the `config.toml` line to use, or says to remove the variable where `config.toml` already sets its setting.

| Setting | Environment variable | Effect |
|---------|----------------------|--------|
| `data_dir` | `CLINE_HOOKS_DATA_DIR` | Where state files and `cline-hooks.log` live. `~` expands, and a relative path is ignored with a warning. Unset, it is `~/.local/state/cline-hooks` (`$XDG_STATE_HOME/cline-hooks` where that is set), or `cline-hooks/state` under `LLM_PROMPTS_HOME` where that is set. Files in an older data directory, `llm-prompts/cline-hooks/state` or `cline-hooks` in `~/.local/share` (`$XDG_DATA_HOME` where that was set), or `~/Library/Application Support/cline-hooks` on macOS, are not read. Copy them there by hand, except `run`. The log rotates at `_LOG_MAX_BYTES` and keeps `_LOG_BACKUP_COUNT` backups (`src/cline_hooks/_main.py`). |
| `frontend` | `CLINE_HOOKS_FRONTEND` | The assistant to load. Unset, it is detected from the payload. |
| `push_block_markers` | `CLINE_HOOKS_PUSH_BLOCK_MARKERS` (deprecated, comma-separated) | List of file or directory names. `git push` is blocked in a repo with one of them at or above its root. Empty by default, so the push block is off. |
| `max_memory_mb` | `CLINE_HOOKS_MAX_MEMORY_MB` (deprecated) | Data-segment cap (`RLIMIT_DATA`) in MB for one hook process and its git commands. The default is in `src/cline_hooks/settings.py`. A hook that runs out of memory or CPU time allows the tool call. |
| `dev_bin_dir` | `CLINE_HOOKS_DEV_BIN_DIR` (deprecated) | Directory searched first for `cline-hook` on install, even inside a virtual environment. Prints a warning. |
| `server` | `CLINE_HOOKS_SERVER` | `true` in the file or in the environment (`1`, `true`, `yes` or `on`) sends each hook event on Linux to the hook server, which `cline-hook` starts where none runs. An event the server did not start runs in the `cline-hook` process. A failed start or a missed ack writes `server-unavailable` next to `hook.sock`, and events run in-process for `_UNAVAILABLE_SECONDS` (`src/cline_hooks/server.py`) after its last change. Delete the file to retry sooner. Off by default. |

The `cline-hooks` entry point in the `llm_prompts.settings` group points to `settings_export` in `src/cline_hooks/settings.py`. It returns the path of `config.toml` and the JSON schema of these settings, which `llm-prompts settings` reads. It neither reads nor creates the file.

Other environment variables:

| Variable | Effect |
|----------|--------|
| `LLM_PROMPTS_HOME` | Replaces the XDG folders with one root shared with llm-prompts and mcp-memory, one folder per tool and kind. |
| `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` | Any non-empty value turns on the delegation nudges. |
| `PI_CODING_AGENT_DIR` | Pi's agent directory for `install pi`. |
| `PI_CONTEXT_WORKTREE` | Set by pi-context for a writer delegate. The pi frontend sends it as the payload's `cwd`. |
| `HERDR_PANE_ID` | The session's Herdr pane, read by the handoff acknowledgement plugin. |

## Commands

`cline-hook --help` lists the commands, and `cline-hook <command> --help` gives each one's options. The assistants run bare `cline-hook`, which reads one hook payload from stdin.

- `install` uses the user-wide `cline-hook`, never one in a virtual environment.
- `plugins` exits 1 and names each plugin that failed to load on stderr. `--disable` and `--enable` match plugin names case-insensitively. `--enable` also removes the entry of a disabled plugin that is no longer installed.
- `unlock` drops the session's file and working tree locks, or only the lock on the path you give.
- `serve` starts the Linux hook server. It listens on `hook.sock` in `$XDG_RUNTIME_DIR/cline-hooks`, else `run` in the cline-hooks state folder, and runs each request in a forked child. One server runs per user. It stops after `_IDLE_EXIT_SECONDS` idle (`src/cline_hooks/server.py`) or when newer code is installed. `CLINE_HOOKS_SERVER=1` starts it on demand.
