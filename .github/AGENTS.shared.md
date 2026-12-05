# Shared agent instructions

Rules for changing the fayers-ai prompts, ci, hooks and memory repos. Each repo's `AGENTS.md` holds its own rules.
This file is a copy from [fayers-ai/ci](https://github.com/fayers-ai/ci/blob/main/.github/AGENTS.shared.md). Edit it there. A CI check fails when a copy differs.

## Commits

- One line, conventional commits (`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`) with a scope where it fits, no body. Match `git log --oneline -20`.

## Pull requests

- In the prompts, hooks and memory repos, open and change a PR as the [contribute skill](https://github.com/fayers-ai/prompts/blob/main/src/llm_prompts/prompts/shared/skills/llm-prompts/contribute.md) says. `llm-prompts contribute --help` lists its commands.
- `main` is protected and merges by squash only.
- Title: `type: subject`. Body: follow `.github/PULL_REQUEST_TEMPLATE.md`, with bullets that say what changed and why, not how. No restating the diff, no process notes, no filler.
- List a PR that must merge first as a `Depends on <PR URL>` line. The `check-dependencies` check fails until that PR merges, and re-checks when it closes.

## Review

- The files under `.github/instructions/` are copies from fayers-ai/ci. Edit them there. A CI check fails when a copy differs.
- Run the local `pr-review` loop before a PR is ready, then add the `review:agent` label. Do not wait for a Copilot review.
