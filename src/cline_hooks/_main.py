from __future__ import annotations

import argparse
import contextlib
from importlib.metadata import version
import logging
from logging.handlers import MemoryHandler, RotatingFileHandler
import os
import resource
import signal
import sys
from typing import TYPE_CHECKING, NoReturn

from cline_hooks.config import get_max_memory_mb
from cline_hooks.core.frontend import select_protocol
from cline_hooks.core.install import binary_names
from cline_hooks.core.protocol import Protocol, RawPayload, set_protocol
from cline_hooks.core.registry import HOOK_HANDLERS
from cline_hooks.core.response import allow, emit
from cline_hooks.core.state import set_hook_context
import cline_hooks.handlers.post_tool_use  # ruff: ignore[unused-import]
import cline_hooks.handlers.pre_compact  # ruff: ignore[unused-import]
import cline_hooks.handlers.pre_tool_use  # ruff: ignore[unused-import]
import cline_hooks.handlers.stop  # ruff: ignore[unused-import]
import cline_hooks.handlers.task_lifecycle  # ruff: ignore[unused-import]
import cline_hooks.handlers.user_prompt  # ruff: ignore[unused-import]
from cline_hooks.state.finished import touch_live
from cline_hooks.state.paths import get_data_dir
from cline_hooks.state.store import flush_counts
from cline_hooks.uninstall import uninstall_cline, uninstall_copilot

if TYPE_CHECKING:
    from types import FrameType

    from cline_hooks.core.models import HookInput


class _InvocationContextFilter(logging.Filter):
    """Stamps every record with the current invocation's frontend and agent."""

    def __init__(self) -> None:
        super().__init__()
        self.frontend = "-"
        self.agent = "-"

    def filter(self, record: logging.LogRecord) -> bool:
        """Attach the current invocation context to the record and always allow it through.

        Returns:
            True, unconditionally.
        """
        if self.frontend == "-" or self.agent == "main":
            record.context = self.frontend
        else:
            record.context = f"{self.frontend}/{self.agent}"
        return True


_invocation_filter = _InvocationContextFilter()

_LOG_MAX_BYTES = 10 * 1024 * 1024
_LOG_BACKUP_COUNT = 3
_BYTES_PER_MB = 1024 * 1024
_HOOK_CPU_SECONDS = 30
_CPU_KILL_GRACE_SECONDS = 5
_MAX_PAYLOAD_CHARS = 16 * 1024 * 1024
_GIT_PACK_SHARE_OF_MEMORY = 4
_GIT_PACK_WINDOW_MB = 32

logger = logging.getLogger("hooks")


def _configure_logging() -> None:
    """Send all log records to the rotating cline-hooks log file, including those logged while finding it."""
    held = MemoryHandler(capacity=sys.maxsize)
    logging.root.addHandler(held)
    try:
        log_file = get_data_dir() / "cline-hooks.log"
    finally:
        logging.root.removeHandler(held)
    logging.basicConfig(
        level=logging.DEBUG,
        handlers=[RotatingFileHandler(log_file, maxBytes=_LOG_MAX_BYTES, backupCount=_LOG_BACKUP_COUNT)],
        format="%(asctime)s %(levelname)s %(name)s[%(context)s]: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    logging.root.handlers[0].addFilter(_invocation_filter)
    held.setTarget(logging.root.handlers[0])
    held.close()


class _CpuTimeExceededError(BaseException):
    """The hook process used up its CPU time."""


def _raise_cpu_time_exceeded(_signum: int, _frame: FrameType | None) -> NoReturn:
    raise _CpuTimeExceededError


def _within_hard_limit(limit: int, value: int) -> int:
    """Return `value`, lowered to the resource's current hard limit.

    Returns:
        The value the resource limit can be set to.
    """
    hard = resource.getrlimit(limit)[1]
    return value if hard == resource.RLIM_INFINITY else min(value, hard)


def _fit_git_in_memory_cap(max_memory_mb: int) -> None:
    """Make git child processes, which inherit the memory cap, map pack files in windows that fit it."""
    pack_limit_mb = max_memory_mb // _GIT_PACK_SHARE_OF_MEMORY
    settings = {
        "core.packedGitLimit": f"{pack_limit_mb}m",
        "core.packedGitWindowSize": f"{min(_GIT_PACK_WINDOW_MB, pack_limit_mb)}m",
    }
    raw_count = os.environ.get("GIT_CONFIG_COUNT", "")
    count = int(raw_count) if raw_count.isdigit() else 0
    for index, (key, value) in enumerate(settings.items(), start=count):
        os.environ[f"GIT_CONFIG_KEY_{index}"] = key
        os.environ[f"GIT_CONFIG_VALUE_{index}"] = value
    os.environ["GIT_CONFIG_COUNT"] = str(count + len(settings))


def _limit_resources() -> None:
    """Cap this process's data segment and CPU time, raising _CpuTimeExceededError at the CPU cap."""
    signal.signal(signal.SIGXCPU, _raise_cpu_time_exceeded)
    max_memory_mb = get_max_memory_mb()
    _fit_git_in_memory_cap(max_memory_mb)
    memory_hard = resource.getrlimit(resource.RLIMIT_DATA)[1]
    # macOS can reject a finite RLIMIT_DATA, so the hook runs without a memory cap there.
    with contextlib.suppress(ValueError):
        resource.setrlimit(
            resource.RLIMIT_DATA,
            (_within_hard_limit(resource.RLIMIT_DATA, max_memory_mb * _BYTES_PER_MB), memory_hard),
        )
    resource.setrlimit(
        resource.RLIMIT_CPU,
        (
            _within_hard_limit(resource.RLIMIT_CPU, _HOOK_CPU_SECONDS),
            _within_hard_limit(resource.RLIMIT_CPU, _HOOK_CPU_SECONDS + _CPU_KILL_GRACE_SECONDS),
        ),
    )


def _tool_name(hook: HookInput) -> str:
    """Return the tool a hook is about, or "-" for a hook about no tool.

    Returns:
        The tool name.
    """
    fields = getattr(hook, "preToolUse", None) or getattr(hook, "postToolUse", None)
    return str(getattr(fields, "toolName", "-"))


def _add_plugins_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the `plugins` subcommand, which lists plugins or disables or enables one."""
    plugins_parser = sub.add_parser("plugins", help="List installed plugins, or disable or enable one")
    toggle_group = plugins_parser.add_mutually_exclusive_group()
    toggle_group.add_argument("--disable", metavar="NAME", help="Stop the named plugin running on any hook")
    toggle_group.add_argument("--enable", metavar="NAME", help="Let a disabled plugin run again")
    plugins_parser.add_argument("--reason", help="Why the plugin is disabled, shown in the plugin list")


def _build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser.

    Returns:
        The configured argument parser.
    """
    from cline_hooks.core.frontends import FRONTENDS  # ruff: ignore[import-outside-top-level]

    parser = argparse.ArgumentParser(prog=binary_names()[0], description="AI coding assistant lifecycle hooks")
    parser.add_argument("--version", action="version", version=f"%(prog)s {version('cline-hooks')}")
    sub = parser.add_subparsers(dest="command")

    install_parser = sub.add_parser("install", help="Install hooks")
    install_sub = install_parser.add_subparsers(dest="install_mode")
    uninstall_parser = sub.add_parser("uninstall", help="Remove installed hooks")
    uninstall_sub = uninstall_parser.add_subparsers(dest="uninstall_mode", required=True)

    for frontend in FRONTENDS:
        installer = frontend.installer
        if installer is None:
            continue
        frontend_parser = install_sub.add_parser(frontend.name, help=installer.help)
        if installer.argument is not None:
            frontend_parser.add_argument(installer.argument.name, help=installer.argument.help)
        frontend_parser.add_argument(
            "--force", action="store_true", help="Repoint existing cline-hook entries even where their binary exists"
        )
        uninstall_frontend = uninstall_sub.add_parser(frontend.name, help=f"Remove {frontend.display_name} hooks")
        if installer.argument is not None:
            uninstall_frontend.add_argument(installer.argument.name, help=installer.argument.help)

    cline_parser = uninstall_sub.add_parser("cline", help="Remove Cline hooks (symlinks/scripts)")
    cline_parser.add_argument("target_dir", help="Directory the Cline hooks were installed into")
    uninstall_sub.add_parser("copilot", help="Remove GitHub Copilot hooks from ~/.copilot/hooks/")

    _add_plugins_parser(sub)

    retro_parser = sub.add_parser("retro-count", help="Read or reset the retrospective session counter")
    retro_group = retro_parser.add_mutually_exclusive_group(required=True)
    retro_group.add_argument("--get", action="store_true", help="Print the current session count")
    retro_group.add_argument("--reset", action="store_true", help="Reset the session count to zero")

    ack_parser = sub.add_parser(
        "handoff-ack", help="Release sessions blocked by an owed or awaited handoff acknowledgement"
    )
    ack_parser.add_argument(
        "--clear", action="store_true", required=True, help="Clear every owed and awaited acknowledgement"
    )

    unlock_parser = sub.add_parser("unlock", help="Drop this session's checkout locks")
    unlock_parser.add_argument("path", nargs="?", help="Unlock only this file, default every lock the session holds")
    unlock_parser.add_argument("--session", required=True, help="The session whose locks are dropped")

    serve_parser = sub.add_parser("serve", help="Run the hook server, which answers hook requests on a local socket")
    serve_parser.add_argument("--stop", action="store_true", help="Stop the running hook server")

    return parser


def _parse_hook(payload: RawPayload) -> tuple[Protocol, HookInput]:
    """Detect the frontend, configure logging for it, parse the payload, and set the agent context state applies to.

    Returns:
        The detected protocol and the parsed hook input.
    """
    proto = select_protocol(payload).from_payload(payload)
    set_protocol(proto)
    proto.configure_logging()
    hook = proto.parse(payload)
    set_hook_context(hook.stateKey, hook.anchorId, hook.contextAnchors)
    if hook.agentId:
        touch_live(hook.stateKey)
    _invocation_filter.frontend = proto.frontend_spec.name if proto.frontend_spec else "-"
    _invocation_filter.agent = hook.agentId or hook.agentType or "main"
    return proto, hook


def _run_hook() -> NoReturn:
    """Read hook input from stdin, dispatch it, and write the session counts it gathered."""
    try:
        _dispatch_hook()
    finally:
        try:
            flush_counts()
        except Exception:
            logger.exception("Failed to write the session counts")


def _dispatch_hook() -> NoReturn:
    """Read hook input from stdin and dispatch to the appropriate handler."""
    logger.debug("=== start ===")
    raw = sys.stdin.readline(_MAX_PAYLOAD_CHARS + 1)
    if len(raw) > _MAX_PAYLOAD_CHARS:
        logger.warning("Allowed a hook payload over %d characters without reading it", _MAX_PAYLOAD_CHARS)
        unread = RawPayload.from_stdin("")
        set_protocol(select_protocol(unread).from_payload(unread))
        allow()
    try:
        payload = RawPayload.from_stdin(raw.removesuffix("\n"))
        proto, hook = _parse_hook(payload)
    except Exception:
        logger.exception("Failed to parse hook input")
        allow()

    if not proto.fires(hook.hookName):
        logger.debug("Ignoring %s: not a hook %s fires", hook.hookName, type(proto).__name__)
        allow()

    handler = HOOK_HANDLERS.get(hook.hookName)
    if handler is not None:
        try:
            outcome = handler(hook)
        except (MemoryError, _CpuTimeExceededError) as error:
            resource_name = "memory" if isinstance(error, MemoryError) else "CPU time"
            logger.warning("Allowed %s for %s: the hook ran out of %s", hook.hookName, _tool_name(hook), resource_name)
            allow()
        if outcome is not None:
            emit(outcome)

    allow()


def _plugins_command(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """List the plugins, or disable or enable the one `args` names, matching names case-insensitively.

    `--enable` also matches a disabled plugin that is no longer loaded, so its entry can be removed.

    Returns:
        The exit code: 1 when listing finds a plugin that failed to load, else 0.
    """
    from cline_hooks.core.plugin import load_plugins  # ruff: ignore[import-outside-top-level]
    from cline_hooks.state import disabled_plugins  # ruff: ignore[import-outside-top-level]

    requested = args.disable or args.enable
    if requested is None:
        return _list_plugins()
    names = {type(plugin).__name__ for plugin in load_plugins()}
    if args.enable:
        names |= disabled_plugins.disabled_plugins().keys()
    name = next((name for name in names if name.lower() == requested.lower()), None)
    if name is None:
        parser.error(f"unknown plugin: {requested}. Run `cline-hook plugins` to list them.")
    elif args.disable:
        disabled_plugins.disable(name, args.reason)
    else:
        disabled_plugins.enable(name)
    return 0


def _list_plugins() -> int:
    """Print all loaded plugins and their capabilities, then each plugin that failed to load to stderr.

    Returns:
        1 if any plugin failed to load, else 0.
    """
    import pluggy  # ruff: ignore[import-outside-top-level]

    from cline_hooks.core.plugin import (  # ruff: ignore[import-outside-top-level]
        HooksPlugin,
        get_plugin_load_failures,
        get_plugin_manager,
        list_extension_points,
        load_plugins,
    )
    from cline_hooks.state.disabled_plugins import disabled_plugins  # ruff: ignore[import-outside-top-level]

    plugins = load_plugins()
    load_failures = get_plugin_load_failures()
    for failure in load_failures:
        print(failure, file=sys.stderr)  # ruff: ignore[print]
    if not plugins:
        print("No plugins loaded.")  # ruff: ignore[print]
        return int(bool(load_failures))

    manager = get_plugin_manager()
    extension_points = list_extension_points(plugins)
    disabled = disabled_plugins()

    for plugin in plugins:
        name = type(plugin).__name__
        owned = [
            f"{point.name}({point.params}) -> {point.return_type}: {point.purpose}"
            for point in extension_points
            if point.owner == name
        ]
        contributions = sorted(caller.name for caller in manager.get_hookcallers(plugin) or [])
        overrides_on_hook = type(plugin).on_hook is not HooksPlugin.on_hook
        print(f"{name} ({type(plugin).__module__})")  # ruff: ignore[print]
        print("  extension points:")  # ruff: ignore[print]
        for line in owned or ["none"]:
            print(f"    {line}")  # ruff: ignore[print]
        print(f"  contributes to:  {', '.join(contributions) if contributions else 'none'}")  # ruff: ignore[print]
        print(f"  on_hook:         {'overridden' if overrides_on_hook else 'not overridden'}")  # ruff: ignore[print]
        if name in disabled:
            entry = disabled[name]
            state = f"disabled: {entry['reason'] or 'no reason given'} (since {entry['at']})"
        else:
            state = "enabled"
        print(f"  state:           {state}")  # ruff: ignore[print]

    try:
        manager.check_pending()
    except pluggy.PluginValidationError as error:
        print(f"check_pending: failed - {error}")  # ruff: ignore[print]
    else:
        print("check_pending: clean")  # ruff: ignore[print]
    return int(bool(load_failures))


def _parse_args(parser: argparse.ArgumentParser) -> argparse.Namespace:
    """Parse the command line, and for a subcommand print the deprecated variable warnings on stderr.

    Returns:
        The parsed arguments.
    """
    args = parser.parse_args()
    if args.command:
        from cline_hooks.settings import deprecation_warnings  # ruff: ignore[import-outside-top-level]

        for warning in deprecation_warnings():
            print(f"warning: {warning}", file=sys.stderr)  # ruff: ignore[print]
    return args


def main() -> NoReturn:  # ruff: ignore[too-many-branches]
    """Entrypoint - dispatches to install subcommands or hook processing."""
    _configure_logging()
    if len(sys.argv) == 1:
        _limit_resources()
        _run_hook()

    parser = _build_parser()
    args = _parse_args(parser)

    if args.command == "install":
        from cline_hooks.core.frontends import FRONTENDS_BY_NAME  # ruff: ignore[import-outside-top-level]

        frontend = FRONTENDS_BY_NAME.get(args.install_mode or "")
        if frontend is None or frontend.installer is None:
            _build_parser().parse_args(["install", "--help"])
        else:
            argument = frontend.installer.argument
            target = getattr(args, argument.name) if argument is not None else None
            frontend.install(target, force=args.force)
        sys.exit(0)

    if args.command == "uninstall":
        if args.uninstall_mode == "cline":
            uninstall_cline(args.target_dir)
        elif args.uninstall_mode == "copilot":
            uninstall_copilot()
        else:
            from cline_hooks.core.frontends import FRONTENDS_BY_NAME  # ruff: ignore[import-outside-top-level]

            frontend = FRONTENDS_BY_NAME[args.uninstall_mode]
            argument = frontend.installer.argument if frontend.installer is not None else None
            frontend.uninstall(getattr(args, argument.name) if argument is not None else None)
        sys.exit(0)

    if args.command == "plugins":
        sys.exit(_plugins_command(parser, args))

    if args.command == "retro-count":
        from cline_hooks.state import retrospective  # ruff: ignore[import-outside-top-level]

        if args.reset:
            retrospective.reset()
        else:
            print(retrospective.get_count())  # ruff: ignore[print]
        sys.exit(0)

    if args.command == "handoff-ack":
        from cline_hooks.plugins import handoff_ack  # ruff: ignore[import-outside-top-level]

        handoff_ack.clear_acks()
        sys.exit(0)

    if args.command == "unlock":
        from cline_hooks.plugins.checkout_lock import release  # ruff: ignore[import-outside-top-level]

        release(args.session, args.path)
        sys.exit(0)

    if args.command == "serve":
        from cline_hooks import server  # ruff: ignore[import-outside-top-level]

        sys.exit(server.stop() if args.stop else server.serve())

    _limit_resources()
    _run_hook()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.exception("Unexpected error", exc_info=e)
        raise
