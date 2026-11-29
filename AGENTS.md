# Agent instructions

Rules for changing this repo. The README and `docs/` are for users.

## Build and test

- `uv sync` installs the dev environment.
- `just` runs lint, type-check and tests. Run it before every commit. CI runs the same checks on every push and PR.
- Other recipes: `just lint` (ruff fix and format), `just test`, `just lint-check` (what CI runs), `just type-check` (strict mypy), `just ts-lint` and `just ts-type-check` (the pi extension, needs pnpm), `just test-cov`.
- `tests/test_readme_matrix.py` fails when the hook matrix in `docs/frontends.md` or the extension point table in `docs/plugins.md` differs from the one built from the code. After a code change, update the table between the markers to match.

## Frontends

- A frontend is one package under `src/cline_hooks/frontends/`, registered with `@frontend`. Nothing in `core/` names a frontend. The registry imports every package, so detection, the CLI, install, the conformance tests and the matrix pick up a new one. Start from the closest existing package:

```python
@frontend(
    name="my-agent",                 # cline-hook install my-agent
    display_name="My Agent",
    installer=MyAgentInstaller(),
    detect_priority=EXACT_MATCH,     # or SHAPE_SNIFF, where detection guesses
)
class MyAgentProtocol(StandardPayloadProtocol):
    supported_hooks = {CanonicalHook.PRE_TOOL_USE: HookRegistration("preTool")}
    tool_map = {"run": CanonicalTool.SHELL}
    hook_models = {...}              # only where raw hook fields differ
    tool_models = {...}              # only where raw tool input differs
    mcp_prefix, mcp_separators = "mcp__", ("__",)

    @classmethod
    def detect(cls, payload): ...
    def allow(self, message=None, *, system_message=None): ...
    def block(self, message): ...
```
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

- The four files under `.github/instructions/` (`review`, `python`, `typescript` and `prompts`) are copies from `alexfayers/llm-prompts-ci`, updated by its sync PR. Edit them there. The `Review instructions parity` check fails when a copy differs.
- Copilot approvals do not count toward `min-reviews` labels.
