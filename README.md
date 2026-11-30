# cline-hooks

One `cline-hook` command runs lifecycle hooks for Antigravity, Claude Code, Codex, Kiro, OpenCode and Pi. Plugins add notes to a session or block a tool call.

## Install

```bash
uv tool install "git+https://github.com/llm-prompts/cline-hooks.git"
```

With [llm-prompts](https://github.com/llm-prompts/llm-prompts), add this to `~/.config/llm-prompts/config.toml` and run `llm-prompts setup`:

```toml
[[tools]]
name = "cline-hooks"
source = "git+https://github.com/llm-prompts/cline-hooks.git"
```

## Use

Register the hooks with each assistant:

```bash
cline-hook install claude-code
cline-hook install pi
cline-hook install kiro ~/.kiro/agents/my-agent.json
```

`cline-hook install --help` lists every assistant. `cline-hook uninstall <assistant>` removes only the cline-hooks entries. `cline-hook plugins` lists the loaded plugins.

## Docs

- [Configuration](docs/configuration.md): env vars and command notes
- [Frontends](docs/frontends.md): install notes and the hooks each assistant fires
- [Plugins](docs/plugins.md): what the bundled plugins do and how to write your own
