# Agent instructions

Rules for changing this repo. The README and `docs/` are for users.
Rules shared by every repo, such as commits, PRs and Copilot review, are in [.github/AGENTS.shared.md](.github/AGENTS.shared.md).

## Build and test

- `uv sync` installs the dev environment.
- `just` runs lint, type-check and tests. Run it before every commit. CI runs the same checks on every push and PR.
- `just --list` lists the other recipes, and the `justfile` shows what each runs.
- `tests/test_readme_matrix.py` fails when the hook matrix in `docs/frontends.md` or the extension point table in `docs/plugins.md` differs from the one built from the code. After a code change, update the table between the markers to match.

## Frontends

- A frontend is one package under `src/cline_hooks/frontends/`, registered with `@frontend`. Nothing in `core/` names a frontend. The registry imports every package, so detection, the CLI, install, the conformance tests and the matrix pick up a new one. Copy the closest existing package, including its `@frontend(...)` arguments.
- The package holds at most `protocol.py` (hooks, tool names, output channel), `models.py` (payload fields that differ from canonical), `install.py` (an `Installer`), `transcript.py` (a `TranscriptReader`) and a bridge `extension.ts` or `plugin.ts`.
- A frontend that speaks another's payload shape subclasses that spec and overrides only what differs, as Codex does.
- Handlers see only canonical hooks and tools, a normalised `HookInput`, and the active `Protocol`'s capabilities. A hook a frontend does not declare never reaches it.

## Plugins

- [docs/plugins.md](docs/plugins.md) gives the plugin API.
