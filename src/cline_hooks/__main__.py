"""The `cline-hook` command, which runs `serve` and served hook events before it imports the hook code.

With `CLINE_HOOKS_SERVER=1` on Linux, a hook event goes to the hook server, which this command spawns where none
runs. Any event the server did not start runs in this process, as it does with the switch off.
"""

from __future__ import annotations

import io
import os
import sys
from typing import NoReturn

# Matches `_MAX_PAYLOAD_CHARS` in `_main`, which a served event must not import.
_MAX_PAYLOAD_CHARS = 16 * 1024 * 1024


def _server_enabled() -> bool:
    return os.environ.get("CLINE_HOOKS_SERVER") == "1" and sys.platform.startswith("linux")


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
