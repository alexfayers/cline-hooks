from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise
import logging
from pathlib import Path
import re
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    import bashlex.ast

logger = logging.getLogger("hooks.commands")

_ESCAPE_OR_SINGLE_QUOTED = re.compile(r"\\.|'([^']*)'?", re.DOTALL)
_UNCLOSED_BRACE_EXPANSION = re.compile(r"\$\{[^}]*\Z")
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*\+?=")
_RESERVED_STARTS = frozenset({"if", "then", "else", "elif", "do", "while", "until", "!", "time"})
_NON_COMMAND_HEADS = frozenset({"case", "for", "select", "function", "esac", "fi", "done"})
_Outer = tuple[list[tuple[str, int, int]], list[str], int, str, bool]
"""A substitution's enclosing segment, word, word start, redirect target and `[[` state."""


def parse_command(command: str) -> list[bashlex.ast.node]:
    """Parse a shell command with bashlex, or split it with `_fallback_nodes` where bashlex cannot parse it.

    Skips bashlex for a `${` with no `}` before the end of its single-quoted string, which bashlex parses forever.

    Returns:
        The parsed bashlex nodes.
    """
    import bashlex.errors  # ruff: ignore[import-outside-top-level]

    if not any(
        match[1] and _UNCLOSED_BRACE_EXPANSION.search(match[1]) for match in _ESCAPE_OR_SINGLE_QUOTED.finditer(command)
    ):
        try:
            nodes: list[bashlex.ast.node] = bashlex.parse(command)
        except (bashlex.errors.ParsingError, NotImplementedError):
            pass
        else:
            return nodes
    logger.debug("bashlex cannot parse the command, so it is split on its operators: %s", command)
    return _fallback_nodes(command)


def _fallback_nodes(command: str) -> list[bashlex.ast.node]:  # ruff: ignore[too-many-branches, too-many-statements, too-many-locals]
    """Split a shell line into command nodes at each operator, newline, `(`, `{` and `}`.

    Scans each `$(...)` and backtick substitution as its own commands and keeps it whole in the word around it.
    Skips comments, heredoc bodies, arithmetic, case patterns, redirect targets, leading assignments and reserved words,
    and the heads of `case`, `for`, `select` and `function`.
    Each word keeps its position in the line.

    Returns:
        One `command` node of `word` parts per command found.
    """
    import bashlex.ast  # ruff: ignore[import-outside-top-level]

    current: list[tuple[str, int, int]] = []
    segments = [current]
    stack: list[tuple[str, int, _Outer | None]] = []
    heredocs: list[tuple[str, bool]] = []
    word: list[str] | None = None
    start, target, in_test = 0, "", False

    def begin(at: int) -> list[str]:
        nonlocal word, start
        if word is None:
            word, start = [], at
        return word

    def new_segment() -> None:
        nonlocal current
        current = []
        segments.append(current)

    def end_word(end: int) -> None:
        nonlocal word, target, in_test
        if word is None:
            return
        value, word = "".join(word), None
        if target in {"<<", "<<-"}:
            heredocs.append((value, target == "<<-"))
        elif not target and value in {"{", "}"} and end - start == 1:
            new_segment()
        elif not target:
            starts_test = value == "[[" and all(head in _RESERVED_STARTS for head, _, _ in current)
            in_test = (in_test or starts_test) and value != "]]"
            current.append((value, start, end))
        target = ""

    def split(end: int) -> None:
        nonlocal target, in_test
        end_word(end)
        new_segment()
        target, in_test = "", False

    def open_substitution(at: int, kind: str) -> None:
        nonlocal word, target, in_test
        stack.append((kind, at, (current, begin(at), start, target, in_test)))
        new_segment()
        word, target, in_test = None, "", False

    def close_substitution(end: int) -> None:
        nonlocal current, word, start, target, in_test
        end_word(end - 1)
        _, at, saved = stack.pop()
        current, word, start, target, in_test = cast("_Outer", saved)
        word.append(command[at:end])

    def arithmetic_end(at: int) -> int:
        if not command.startswith("((", at + (command[at] == "$")):
            return -1
        depth = 0
        for index in range(at, length):
            depth += {"(": 1, ")": -1}.get(command[index], 0)
            if depth == 1 and command[index] == ")":
                return index + 1 if command[index + 1 : index + 2] == ")" else -1
        return -1

    def skip_heredocs(at: int) -> int:
        while heredocs:
            delimiter, tabs = heredocs.pop(0)
            while at < length:
                end = command.find("\n", at + 1)
                end = length if end == -1 else end
                line, at = command[at + 1 : end], end
                if (line.lstrip("\t") if tabs else line) == delimiter:
                    break
        return at

    i, length = 0, len(command)
    while i < length:
        char = command[i]
        top = stack[-1][0] if stack else ""
        if top == '"':
            if char == '"':
                stack.pop()
            elif char == "\\":
                begin(i).append(command[i + 1 : i + 2])
                i += 1
            elif char == "$" and (end := arithmetic_end(i)) != -1:
                begin(i).append(command[i : end + 1])
                i = end
            elif command.startswith("$(", i) or char == "`":
                open_substitution(i, "$(" if char == "$" else "`")
                i += char == "$"
            else:
                begin(i).append(char)
        elif char in " \t":
            end_word(i)
        elif char == "\n":
            split(i)
            i = skip_heredocs(i)
        elif char == "\\":
            if command[i + 1 : i + 2] != "\n":
                begin(i).append(command[i + 1 : i + 2])
            i += 1
        elif command.startswith("$'", i):
            close = i + 2
            while close < length and command[close] != "'":
                close += 2 if command[close] == "\\" else 1
            begin(i).append(command[i + 2 : close])
            i = close
        elif char == "'":
            close = command.find("'", i + 1)
            close = length if close == -1 else close
            begin(i).append(command[i + 1 : close])
            i = close
        elif char == '"':
            begin(i)
            stack.append(('"', i, None))
        elif char == "#" and word is None:
            end = command.find("\n", i)
            i = (length if end == -1 else end) - 1
        elif (char == "$" or word is None) and (end := arithmetic_end(i)) != -1:
            if char == "$":
                begin(i).append(command[i : end + 1])
            i = end
        elif command.startswith("${", i):
            close = command.find("}", i)
            close = length - 1 if close == -1 else close
            begin(i).append(command[i : close + 1])
            i = close
        elif command.startswith("$(", i):
            open_substitution(i, "$(")
            i += 1
        elif char == "`":
            if top == "`":
                close_substitution(i + 1)
            else:
                open_substitution(i, "`")
        elif in_test and char in "()|&<>" and "".join(word or []) != "]]":
            begin(i).append(char)
        elif char in "<>" and command[i + 1 : i + 2] == "(":
            open_substitution(i, "$(")
            i += 1
        elif command.startswith("()", i):
            word = None
            current.clear()
            i += 1
        elif char == "(":
            split(i)
            stack.append(("(", i, None))
        elif char == ")":
            if top == "$(":
                close_substitution(i + 1)
            else:
                if top == "(":
                    stack.pop()
                else:
                    word = None
                    current.clear()
                split(i)
        elif char in "<>" or command.startswith("&>", i):
            if word is not None and "".join(word).isdigit():
                word = None
            end_word(i)
            end = i + 1
            while end < length and command[end] in "<>&|":
                end += 1
            operator = command[i:end]
            if operator == "<<" and command[end : end + 1] == "-":
                operator, end = "<<-", end + 1
            target = operator if operator in {"<<", "<<-"} else "redirect"
            i = end - 1
        elif char in ";&|":
            split(i)
        else:
            begin(i).append(char)
        i += 1
    end_word(length)

    nodes = []
    for segment in segments:
        while segment and (segment[0][0] in _RESERVED_STARTS or _ASSIGNMENT.match(segment[0][0])):
            segment.pop(0)
        if segment and segment[0][0] not in _NON_COMMAND_HEADS:
            parts = [
                bashlex.ast.node(kind="word", word=value, pos=(first, last), parts=[]) for value, first, last in segment
            ]
            nodes.append(bashlex.ast.node(kind="command", parts=parts, pos=(parts[0].pos[0], parts[-1].pos[1])))
    return nodes


@dataclass(frozen=True)
class CommandRule:
    """Rule for blocking commands with specific flags."""

    command: str
    blocked_flags: frozenset[str] = field(default_factory=frozenset)
    message: str = "Command blocked"
    validator: Callable[[ParsedCommand, list[ParsedCommand]], bool] | None = None
    top_level_only: bool = False
    """Skip the rule for a call another tool made, such as a codemode script."""


@dataclass
class ParsedCommand:
    """Intermediate representation of a command extracted from a bashlex AST."""

    name: str
    flags: list[str]
    args: list[str]
    words: list[str] = field(default_factory=list, compare=False)
    piped_from: ParsedCommand | None = field(default=None, compare=False, repr=False)
    redirect_outputs: list[str] = field(default_factory=list, compare=False)
    redirect_inputs: list[str] = field(default_factory=list, compare=False)
    name_end: int = field(default=0, compare=False)
    word_ends: list[int] = field(default_factory=list, compare=False)
    typed_name: str = field(default="", compare=False)


def is_git_push(commands: list[ParsedCommand]) -> bool:
    """Check if any command in the list is a `git push`.

    Returns:
        bool: True if a `git push` command is present.
    """
    return any(cmd.name == "git" and "push" in cmd.args for cmd in commands)


_READ_ONLY_GIT_SUBCOMMANDS = frozenset({
    "status",
    "log",
    "diff",
    "show",
    "rev-parse",
    "ls-files",
    "blame",
    "merge-base",
    "rev-list",
    "cat-file",
    "describe",
    "shortlog",
    "grep",
    "ls-tree",
    "ls-remote",
    "for-each-ref",
    "show-ref",
    "name-rev",
    "diff-tree",
    "diff-index",
    "diff-files",
})
_BRANCH_LIST_FLAGS = frozenset({
    "--list",
    "-l",
    "--contains",
    "--no-contains",
    "--merged",
    "--no-merged",
    "--points-at",
})
_BRANCH_DISPLAY_FLAGS = frozenset({
    "--show-current",
    "--all",
    "--remotes",
    "--verbose",
    "--ignore-case",
    "--column",
    "--no-column",
    "--color",
    "--no-color",
    "--no-abbrev",
})
_BRANCH_DISPLAY_FLAG_PREFIXES = ("--abbrev=", "--sort=", "--format=")
_BRANCH_SHORT_FLAGS = re.compile(r"-[arvil]+")
_TAG_FLAGS = _BRANCH_LIST_FLAGS | _BRANCH_DISPLAY_FLAGS | {"-i"}
_STASH_REFLOG_FLAGS = frozenset({
    "-p",
    "--patch",
    "--stat",
    "--oneline",
    "--name-only",
    "--name-status",
    "--numstat",
    "--shortstat",
    "--no-patch",
    "--abbrev-commit",
    "--no-abbrev-commit",
    "--all",
})
_COUNT_FLAG = re.compile(r"-n\d*")


_GIT_OPTIONS_TAKING_A_VALUE = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace"})
_GH_OPTIONS_TAKING_A_VALUE = frozenset({"-R", "--repo", "--hostname"})
_READ_ONLY_GH_ACTIONS = frozenset({"view", "list", "diff", "checks", "status"})
_SED_ADDRESS = r"(?:\d+|\$|/[^/\\]*/)"
_SED_PRINT_SCRIPT = re.compile(rf"(?:{_SED_ADDRESS}(?:,{_SED_ADDRESS})?)?p")


def _split_git_words(words: list[str]) -> tuple[str | None, list[str]]:
    """Split the words after `git` into its subcommand and the words after it.

    Returns:
        The subcommand (None if absent) and the words after it.
    """
    return _split_subcommand(words, _GIT_OPTIONS_TAKING_A_VALUE)


def _split_subcommand(words: list[str], options_taking_a_value: frozenset[str]) -> tuple[str | None, list[str]]:
    """Split the words after a command into its subcommand and the words after it.

    Returns:
        The subcommand (None if absent) and the words after it.
    """
    remaining = iter(enumerate(words))
    for index, word in remaining:
        if word in options_taking_a_value:
            next(remaining, None)
        elif not word.startswith("-"):
            return word, words[index + 1 :]
    return None, []


def _is_branch_listing(words: list[str]) -> bool:
    """Check that `git branch` words only list branches.

    Returns:
        bool: True if every flag is a listing or display flag and any argument is a listing filter.
    """
    flags = [word for word in words if word.startswith("-")]
    short = [flag for flag in flags if _BRANCH_SHORT_FLAGS.fullmatch(flag)]
    listing = any(flag in _BRANCH_LIST_FLAGS for flag in flags) or any("l" in flag for flag in short)
    known = all(
        flag in _BRANCH_LIST_FLAGS | _BRANCH_DISPLAY_FLAGS or flag.startswith(_BRANCH_DISPLAY_FLAG_PREFIXES)
        for flag in flags
        if flag not in short
    )
    return known and (listing or len(flags) == len(words))


def _flags_known(words: list[str], known: frozenset[str] | set[str], prefixes: tuple[str, ...] = ()) -> bool:
    """Check that every flag is listed, starts with a listed prefix or is a `-n<count>` flag.

    Returns:
        bool: True if no flag falls outside those.
    """
    return all(
        word in known or word.startswith(prefixes) or _COUNT_FLAG.fullmatch(word)
        for word in words
        if word.startswith("-")
    )


def _is_tag_listing(words: list[str]) -> bool:
    """Check that `git tag` words only list tags; a pattern or ref needs `-l` or `--list`.

    Returns:
        bool: True if every flag is a listing flag and any argument comes with `-l` or `--list`.
    """
    flags = [word for word in words if word.startswith("-")]
    return _flags_known(words, _TAG_FLAGS, _BRANCH_DISPLAY_FLAG_PREFIXES) and (
        len(flags) == len(words) or "-l" in flags or "--list" in flags
    )


def _is_stash_or_reflog_listing(subcommand: str, words: list[str]) -> bool:
    """Check that `git stash` or `git reflog` words only show entries.

    Returns:
        bool: True for `stash list`, `stash show` and bare or `show` `reflog`, with only known flags.
    """
    if subcommand == "reflog" and not words:
        return True
    if not words or words[0] not in {"stash": {"list", "show"}, "reflog": {"show"}}[subcommand]:
        return False
    return _flags_known(words[1:], _STASH_REFLOG_FLAGS, ("--date=",))


def _is_remote_listing(words: list[str]) -> bool:
    """Check whether `git remote` words only list or show remotes.

    Returns:
        True if the words are empty, only verbose flags, or a `show`/`get-url` query.
    """
    return all(word in {"-v", "--verbose"} for word in words) or words[0] in {"show", "get-url"}


def is_read_only_git(cmd: ParsedCommand) -> bool:
    """Check if a command is a read-only `git` subcommand, after any global options.

    Returns:
        bool: True if the command is `git` whose subcommand is read-only.
    """
    if cmd.name != "git":
        return False
    subcommand, words = _split_git_words(cmd.words)
    if any(word == "--output" or word.startswith("--output=") for word in words):
        return False
    if subcommand == "branch":
        return _is_branch_listing(words)
    if subcommand == "tag":
        return _is_tag_listing(words)
    if subcommand == "remote":
        return _is_remote_listing(words)
    if subcommand in {"stash", "reflog"}:
        return _is_stash_or_reflog_listing(subcommand, words)
    return subcommand in _READ_ONLY_GIT_SUBCOMMANDS


def is_print_only_sed(cmd: ParsedCommand) -> bool:
    """Check if a command is `sed -n` with a print-only script and no flags after it.

    Returns:
        bool: True if the command can only print lines of its input.
    """
    if cmd.name != "sed":
        return False
    match cmd.words:
        case ["-n", "-e", script, *files] | ["-n" | "-ne", script, *files]:
            return _SED_PRINT_SCRIPT.fullmatch(script) is not None and not any(word.startswith("-") for word in files)
        case _:
            return False


def is_read_only_gh(cmd: ParsedCommand) -> bool:
    """Check if a command is a read-only `gh` query, after any global options.

    Returns:
        bool: True if the command is `gh status` or a view, list, diff, checks or status action.
    """
    if cmd.name != "gh":
        return False
    group, words = _split_subcommand(cmd.words, _GH_OPTIONS_TAKING_A_VALUE)
    return group == "status" or bool(words and words[0] in _READ_ONLY_GH_ACTIONS)


_GH_POSTING_GROUPS = frozenset({"issue", "pr"})
_GH_POSTING_ACTIONS = frozenset({"create", "comment", "edit"})
_GH_BODY_OPTIONS = {"--body": "-b", "--body-file": "-F"}


def gh_post_body_sources(cmd: ParsedCommand) -> tuple[list[str], list[str]]:
    """Return the inline bodies and body files of a `gh issue` or `gh pr` create, comment or edit call.

    Returns:
        The --body/-b values and the --body-file/-F paths, both empty for any other command.
    """
    if cmd.name != "gh":
        return [], []
    group, words = _split_subcommand(cmd.words, _GH_OPTIONS_TAKING_A_VALUE)
    if group not in _GH_POSTING_GROUPS or not words or words[0] not in _GH_POSTING_ACTIONS:
        return [], []
    sources: dict[str, list[str]] = {long: [] for long in _GH_BODY_OPTIONS}
    remaining = iter(words[1:])
    for word in remaining:
        for long, short in _GH_BODY_OPTIONS.items():
            if word in {long, short}:
                sources[long].append(next(remaining, ""))
            elif word.startswith((f"{long}=", short)):
                sources[long].append(word.removeprefix(f"{long}=").removeprefix(short))
    return sources["--body"], sources["--body-file"]


_TIDY_REBASE_FLAGS = frozenset({"-i", "--interactive", "--autosquash"})


def is_tidy_rebase(cmd: ParsedCommand) -> bool:
    """Check if a command is a `git rebase` that rewrites history interactively or by autosquash.

    Returns:
        bool: True if the command is `git rebase` with `-i`, `--interactive` or `--autosquash`.
    """
    subcommand, words = _split_git_words(cmd.words)
    return cmd.name == "git" and subcommand == "rebase" and not _TIDY_REBASE_FLAGS.isdisjoint(words)


def _iter_nodes(node: bashlex.ast.node) -> Iterator[bashlex.ast.node]:
    """Recursively yield all nodes in a bashlex AST.

    Yields:
        Iterator[bashlex.ast.node]: Every node in the tree.
    """
    import bashlex.ast  # ruff: ignore[import-outside-top-level]

    if not isinstance(node, bashlex.ast.node):
        return

    yield node

    for attr_name in ("parts", "list", "cmds", "thencmds", "elsecmds", "pipe"):
        if hasattr(node, attr_name):
            attr_value = getattr(node, attr_name)
            if isinstance(attr_value, list):
                for child in attr_value:
                    yield from _iter_nodes(child)


_TERMINAL_STREAMS = frozenset({"/dev/stdout", "/dev/stderr", "/dev/fd/1", "/dev/fd/2"})


def _redirect_targets(parts: list[bashlex.ast.node], is_wanted_type: Callable[[str], bool]) -> list[str]:
    """Return the file names of the command's redirects whose operator satisfies the predicate."""
    return [
        part.output.word
        for part in parts
        if getattr(part, "kind", None) == "redirect"
        and is_wanted_type(part.type)
        and getattr(part.output, "kind", None) == "word"
    ]


def _file_outputs(parts: list[bashlex.ast.node]) -> list[str]:
    """Return the files the command's output redirects write, leaving out the terminal streams."""
    targets = _redirect_targets(parts, lambda type_: type_.startswith((">", "&>")))
    return [target for target in targets if target not in _TERMINAL_STREAMS]


def _target_directory(words: list[str]) -> str | None:
    for index, word in enumerate(words):
        if word.startswith("--target-directory="):
            return word.partition("=")[2]
        if word in {"-t", "--target-directory"} and index + 1 < len(words):
            return words[index + 1]
    return None


def _copy_paths(operands: list[str], words: list[str]) -> tuple[list[str], list[str]]:
    """Return a copy-like command's sources and destinations."""
    directory = _target_directory(words)
    sources = [operand for operand in operands if operand != directory] if directory else operands[:-1]
    if directory is None and len(sources) > 1:
        directory = operands[-1]
    destinations = [str(Path(directory, Path(source).name)) for source in sources] if directory else operands[-1:]
    return sources, destinations


def written_targets(command: ParsedCommand) -> list[str]:
    """Return the files a command writes, moves or renames, as its command line names them.

    These are its output redirects, `sed -i` and `tee` files, `cp` and `mv`
    destinations, and `mv` sources. A destination directory with one source
    stays the directory.

    Returns:
        list[str]: The file names, relative to the command's directory where not absolute.
    """
    files = list(command.redirect_outputs)
    if command.name == "sed" and any(flag == "-i" or flag.startswith(("-i", "--in-place")) for flag in command.flags):
        files += command.args[1:]
    elif command.name == "tee":
        files += command.args
    elif command.name in {"cp", "mv"} and command.args:
        sources, destinations = _copy_paths(command.args, command.words)
        files += destinations + (sources if command.name == "mv" else [])
    return files


# Options that take the next word as their value, per command.
_VALUE_OPTIONS = {
    "install": frozenset({"-m", "-o", "-g", "-S", "--mode", "--owner", "--group", "--suffix"}),
    "touch": frozenset({"-d", "-t", "-r", "--date", "--reference"}),
    "truncate": frozenset({"-s", "-r", "--size", "--reference"}),
}


def changed_targets(command: ParsedCommand) -> list[str]:
    """Return the files a command changes, as its command line names them.

    These are its `written_targets`, plus `rm`, `touch` and `truncate` files,
    `install -d` directories, and `install` and `ln` destinations. `rm -r`
    names only the directory, not the files under it.

    Returns:
        list[str]: The file names, relative to the command's directory where not absolute.
    """
    values = _VALUE_OPTIONS.get(command.name, frozenset())
    operands = [
        word
        for index, word in enumerate(command.words)
        if not word.startswith("-") and (index == 0 or command.words[index - 1] not in values)
    ]
    files = written_targets(command)
    if command.name in {"rm", "touch", "truncate"} or (command.name == "install" and "-d" in command.flags):
        files += operands
    elif command.name in {"install", "ln"} and operands:
        single_link = command.name == "ln" and len(operands) == 1
        files += [Path(operands[0]).name] if single_link else _copy_paths(operands, command.words)[1]
    return files


def resolve_target(path: str, base: str) -> str | None:
    """Return the absolute path, or None where a shell variable or substitution makes it unknown."""
    if any(marker in path + base for marker in "$`"):
        return None
    return str(Path(base, Path(path).expanduser()))


def written_paths(command: ParsedCommand, base: str) -> list[str | None]:
    """Return the absolute paths of the command's `written_targets`, with None for each unknown one."""
    return [resolve_target(file, base) for file in written_targets(command)]


def extract_commands(ast: list[bashlex.ast.node]) -> list[ParsedCommand]:
    """Traverse a bashlex AST and return all commands found.

    Returns:
        list[ParsedCommand]: The commands found in the AST.
    """
    commands = []

    for root in ast:
        parsed_by_node: dict[int, ParsedCommand] = {}
        feeders: dict[int, int] = {}
        for node in _iter_nodes(root):
            if getattr(node, "kind", None) == "pipeline":
                stages = [part for part in node.parts if getattr(part, "kind", None) != "pipe"]
                feeders.update({id(consumer): id(feeder) for feeder, consumer in pairwise(stages)})
            if getattr(node, "kind", None) != "command":
                continue

            parts = getattr(node, "parts", [])
            name_index = next((i for i, part in enumerate(parts) if getattr(part, "kind", None) == "word"), None)
            if name_index is None:
                continue

            cmd_name = Path(parts[name_index].word).name
            if not cmd_name:
                continue

            flags = []
            args = []
            words = []
            for part in parts[name_index + 1 :]:
                if getattr(part, "kind", None) == "word":
                    word = getattr(part, "word", "")
                    words.append(word)
                    if word.startswith("-"):
                        flags.append(word)
                    else:
                        args.append(word)

            feeder_id = feeders.get(id(node))
            command = ParsedCommand(
                name=cmd_name,
                flags=flags,
                args=args,
                words=words,
                piped_from=parsed_by_node.get(feeder_id) if feeder_id is not None else None,
                redirect_outputs=_file_outputs(parts),
                redirect_inputs=_redirect_targets(parts, lambda type_: type_ == "<"),
                name_end=parts[name_index].pos[1],
                word_ends=[part.pos[1] for part in parts[name_index + 1 :] if getattr(part, "kind", None) == "word"],
                typed_name=parts[name_index].word,
            )
            parsed_by_node[id(node)] = command
            commands.append(command)

    return commands


def matches_rule(
    cmd: ParsedCommand,
    rule: CommandRule,
    all_commands: list[ParsedCommand] | None = None,
) -> bool:
    """Check if a command violates a rule.

    Returns:
        bool: True if the command matches (violates) the rule.
    """
    if cmd.name != rule.command:
        return False

    if not rule.blocked_flags and not rule.validator:
        return True

    if rule.validator and rule.validator(cmd, all_commands or []):
        return True

    for blocked_flag in rule.blocked_flags:
        if blocked_flag.startswith("--"):
            if blocked_flag in cmd.flags:
                return True
        elif len(blocked_flag) >= 2 and blocked_flag[0] == "-":  # ruff: ignore[magic-value-comparison]
            flag_char = blocked_flag[1]
            for cmd_flag in cmd.flags:
                if cmd_flag.startswith("-") and not cmd_flag.startswith("--") and flag_char in cmd_flag[1:]:
                    return True

    return False


def check_rules(commands: list[ParsedCommand], rules: list[CommandRule]) -> CommandRule | None:
    """Return the first violated rule, or None if all commands are clean."""
    for cmd in commands:
        for rule in rules:
            if matches_rule(cmd, rule, commands):
                logger.info("Command %s matches rule %s", cmd, rule)
                return rule
    return None


def extract_replacement_blocks(diff: str) -> list[str]:
    """Extract replacement content from SEARCH/REPLACE diff blocks.

    Format:
    - ``------- SEARCH`` starts a search block
    - ``=======`` ends search, starts replacement
    - ``+++++++ REPLACE`` ends replacement block

    Returns:
        list[str]: The replacement blocks found.
    """
    blocks = []
    lines = diff.split("\n")
    in_search = False
    in_replace = False
    current_block: list[str] = []

    for line in lines:
        stripped = line.strip()

        if stripped == "------- SEARCH":
            in_search = True
            in_replace = False
            current_block = []
        elif stripped == "=======" and in_search:
            in_search = False
            in_replace = True
            current_block = []
        elif stripped == "+++++++ REPLACE" and in_replace:
            blocks.append("\n".join(current_block))
            in_replace = False
            current_block = []
        elif in_replace:
            current_block.append(line)

    return blocks


def strip_strings(line: str) -> str:
    """Remove quoted strings to avoid false positives in comment detection.

    Returns:
        str: The line with string literals replaced by empty quotes.
    """
    line = re.sub(r'"[^"\\]*(?:\\.[^"\\]*)*"', '""', line)
    return re.sub(r"'[^'\\]*(?:\\.[^'\\]*)*'", "''", line)


def contains_comment(line: str) -> bool:
    """Detect if a line contains a comment, avoiding false positives.

    Returns:
        bool: True if the line contains a comment.
    """
    stripped_line = strip_strings(line)

    if re.search(r"(?<!:)//", stripped_line):
        return True

    return bool(re.search(r"^[^#]*#(?!!).*", stripped_line))
