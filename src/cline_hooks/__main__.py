"""The `cline-hook` command, which runs `serve` and served hook events before it imports the hook code.

With the `server` setting on Linux, a hook event goes to the hook server, which this command spawns where none
runs. Any event the server did not start runs in this process, as it does with the switch off.
"""

from __future__ import annotations

import io
import os
import sys
import tomllib
from typing import NoReturn

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
# Matches `_MAX_PAYLOAD_CHARS` in `_main`, which a served event must not import.
_MAX_PAYLOAD_CHARS = 16 * 1024 * 1024


def _is_true(value: object) -> bool:
    """Return whether ``value`` is one of the true values the `server` setting accepts."""
    return str(value).strip().lower() in _TRUE_VALUES


def _server_enabled() -> bool:
    """Return whether events go to the server: the environment, else `server = true` in `config.toml`."""
    if not sys.platform.startswith("linux"):
        return False
    if switch := os.environ.get("CLINE_HOOKS_SERVER"):
        return _is_true(switch)
    from cline_hooks.state.config_file import config_file  # ruff: ignore[import-outside-top-level]

    try:
        return _is_true(tomllib.loads(config_file().read_text(encoding="utf-8")).get("server"))
    except (OSError, ValueError):
        return False


def _serve_event() -> None:
    """Answer the event on stdin through the server and exit, else put it back on `sys.stdin`."""
    from cline_hooks import server  # ruff: ignore[import-outside-top-level]

    stdin = sys.stdin.readline(_MAX_PAYLOAD_CHARS + 1)
    outcome = server.send_event(stdin) if len(stdin) <= _MAX_PAYLOAD_CHARS else None
    if outcome is None:
        sys.stdin = io.StringIO(stdin)
        return
    code, stdout, stderr = outcome
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    sys.exit(code)


def main() -> NoReturn:
    """Run `serve`, `serve --stop` and served events from the hook server module alone, and the rest from `_main`."""
    if sys.argv[1:] in (["serve"], ["serve", "--stop"]):
        from cline_hooks import server  # ruff: ignore[import-outside-top-level]

        sys.exit(server.stop() if sys.argv[2:] else server.serve())
    if len(sys.argv) == 1 and _server_enabled():
        _serve_event()
    from cline_hooks._main import main as hook_main  # ruff: ignore[import-outside-top-level]

    hook_main()


if __name__ == "__main__":
    main()
