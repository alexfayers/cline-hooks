# Agent instructions

Rules for changing this repo. The README and `docs/` are for users.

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

## Commits

- One line, conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`, `style:`, `chore:`), no body.

## Pull requests

- `main` is protected and merges by squash or rebase only.
- Title: `type: subject`. Body: bullets that say what changed and why, not how. No restating the diff and no filler.
- List a PR that must merge first as a `Depends on <PR URL>` line. The `check-dependencies` check fails until it merges, and re-checks when that PR closes.

## Copilot review

- The files under `.github/instructions/` are copies from `alexfayers/llm-prompts-ci`. Edit them there. A CI check fails when a copy differs.
- Copilot approvals do not count toward the review count a `min-reviews` label sets.
