#!/bin/sh
# Runs each Claude Code hook command that matches the regex $1 (default: all) on a PreToolUse Read payload.
set -eu
settings="$HOME/.claude/settings.json"
fail() { printf '%s%s\n' "${GITHUB_ACTIONS:+::error::}" "upgrade-smoke: $*" >&2; exit 1; }
commands="$(jq -r --arg match "${1:-}" '[.hooks[]?[]?.hooks[]? | select(.type == "command") | .command | select(test($match))] | unique[]' "$settings")"
[ -n "$commands" ] || fail "$settings has no hook commands that match '${1:-}'."
payload="$(jq -cn --arg cwd "$PWD" '{session_id: "upgrade-smoke", transcript_path: "", cwd: $cwd, hook_event_name: "PreToolUse", tool_name: "Read", tool_input: {file_path: ($cwd + "/README.md")}}')"
printf '%s\n' "$commands" | while IFS= read -r command; do
    set -f
    # shellcheck disable=SC2086
    set -- $command
    set +f
    while [ $# -gt 0 ]; do
        case "$1" in *=*) shift ;; *) break ;; esac
    done
    [ $# -gt 0 ] || fail "the hook command '$command' names no program."
    case "$1" in
        *[\'\"\$~]*) ;;
        */*) [ -f "$1" ] && [ -x "$1" ] || fail "the hook command '$command' runs $1, which is missing or not executable." ;;
        *) command -v "$1" > /dev/null || fail "the hook command '$command' runs $1, which is not on PATH." ;;
    esac
    if ! output="$(printf '%s' "$payload" | sh -c "$command" 2>&1)"; then
        printf '%s\n' "$output" >&2
        fail "the hook command '$command' failed on a PreToolUse payload."
    fi
    printf 'upgrade-smoke: ok: %s\n' "$command"
done
