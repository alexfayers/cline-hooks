from __future__ import annotations

import bashlex.errors
import pytest

from cline_hooks.handlers.commands import (
    ParsedCommand,
    _split_git_words,
    contains_comment,
    extract_commands,
    extract_replacement_blocks,
    is_git_push,
    is_read_only_git,
    parse_command,
    strip_strings,
)


class TestParseCommand:
    def test_rejects_an_unclosed_brace_expansion(self) -> None:
        with pytest.raises(bashlex.errors.ParsingError):
            parse_command("echo a'${b' x}")

    def test_parses_closed_brace_expansions(self) -> None:
        commands = extract_commands(parse_command('echo "${x:-a b}"; git push'))
        assert [cmd.name for cmd in commands] == ["echo", "git"]


class TestExtractCommands:
    def test_uses_basename_for_absolute_path_commands(self) -> None:
        commands = extract_commands(parse_command("/usr/bin/git push"))
        assert commands == [ParsedCommand(name="git", flags=[], args=["push"])]

    @pytest.mark.parametrize("command", ["./gradlew test && echo done", "bin/test -x", "test -x"])
    def test_keeps_the_name_as_typed(self, command: str) -> None:
        assert extract_commands(parse_command(command))[0].typed_name == command.split(maxsplit=1)[0]

    def test_uses_bare_name_unchanged(self) -> None:
        commands = extract_commands(parse_command("git push"))
        assert commands == [ParsedCommand(name="git", flags=[], args=["push"])]

    def test_records_every_word_in_order(self) -> None:
        commands = extract_commands(parse_command("find . -maxdepth 2 -name x"))
        assert commands[0].words == [".", "-maxdepth", "2", "-name", "x"]

    def test_skips_leading_variable_assignments(self) -> None:
        commands = extract_commands(parse_command("GIT_SEQUENCE_EDITOR=: git rebase -i x"))
        assert [(cmd.name, cmd.words) for cmd in commands] == [("git", ["rebase", "-i", "x"])]

    def test_skips_leading_redirects(self) -> None:
        commands = extract_commands(parse_command("GIT_EDITOR=true >log git commit -m x"))
        assert [(cmd.name, cmd.words, cmd.redirect_outputs) for cmd in commands] == [
            ("git", ["commit", "-m", "x"], ["log"])
        ]


class TestIsGitPush:
    def test_detects_git_push(self) -> None:
        commands = [ParsedCommand(name="git", flags=[], args=["push"])]
        assert is_git_push(commands) is True

    def test_ignores_other_git_subcommands(self) -> None:
        commands = [ParsedCommand(name="git", flags=[], args=["commit"])]
        assert is_git_push(commands) is False

    def test_ignores_non_git_commands(self) -> None:
        commands = [ParsedCommand(name="push", flags=[], args=[])]
        assert is_git_push(commands) is False

    def test_detects_git_push_among_other_commands(self) -> None:
        commands = [
            ParsedCommand(name="cd", flags=[], args=["subdir"]),
            ParsedCommand(name="git", flags=[], args=["push"]),
        ]
        assert is_git_push(commands) is True


class TestIsReadOnlyGit:
    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("git status", True),
            ("git -P log --oneline", True),
            ("git diff HEAD", True),
            ("git commit -m x", False),
            ("git -C /x status", True),
            ("git -C /x -P log --oneline", True),
            ("git --git-dir=/x/.git status", True),
            ("git -c core.pager=cat diff", True),
            ("git -C /x commit -m x", False),
            ("git branch --contains abc123", True),
            ("git branch -a --list 'feat/*'", True),
            ("git branch --show-current", True),
            ("git -C /x branch -vv", True),
            ("git branch", True),
            ("git branch feature", False),
            ("git branch -D feature", False),
            ("git branch -m old new", False),
            ("git branch --contains abc123 -D feature", False),
            ("git branch --set-upstream-to=origin/main", False),
            ("git tag", True),
            ("git tag -n", True),
            ("git tag -l 'v1.*'", True),
            ("git tag --list -n5 --contains abc123", True),
            ("git tag --list --sort=-creatordate", True),
            ("git tag v1", False),
            ("git tag -d v1", False),
            ("git tag -l -d v1", False),
            ("git tag -a v1 -m msg", False),
            ("git tag --contains abc123", False),
            ("git stash list", True),
            ("git stash list --oneline", True),
            ("git stash show", True),
            ("git stash show -p stash@{1}", True),
            ("git stash", False),
            ("git stash push", False),
            ("git stash pop", False),
            ("git stash drop", False),
            ("git stash apply", False),
            ("git stash clear", False),
            ("git stash show --unknown", False),
            ("git reflog", True),
            ("git reflog show", True),
            ("git reflog show --date=iso -n5 HEAD@{1}", True),
            ("git reflog expire --all", False),
            ("git reflog delete HEAD@{1}", False),
            ("git reflog show --expire=now", False),
            ("git remote", True),
            ("git remote -v", True),
            ("git remote show origin", True),
            ("git remote get-url origin", True),
            ("git remote add origin url", False),
            ("git remote remove origin", False),
            ("git remote set-url origin url", False),
            ("git name-rev HEAD", True),
            ("git diff-tree HEAD", True),
            ("git -C /x", False),
            ("git", False),
            ("status", False),
        ],
    )
    def test_matches_only_read_only_git_subcommands(self, command: str, expected: bool) -> None:
        assert is_read_only_git(extract_commands(parse_command(command))[0]) is expected


class TestSplitGitWords:
    def test_skips_global_options_before_the_subcommand(self) -> None:
        assert _split_git_words(["-C", "/x", "-c", "a=b", "status", "-s"]) == ("status", ["-s"])


class TestExtractReplacementBlocks:
    def test_extracts_single_block(self) -> None:
        diff = "------- SEARCH\nold\n=======\nnew content\n+++++++ REPLACE"
        assert extract_replacement_blocks(diff) == ["new content"]

    def test_extracts_multiple_blocks(self) -> None:
        diff = (
            "------- SEARCH\nold1\n=======\nnew1\n+++++++ REPLACE\n------- SEARCH\nold2\n=======\nnew2\n+++++++ REPLACE"
        )
        assert extract_replacement_blocks(diff) == ["new1", "new2"]

    def test_no_markers_returns_empty_list(self) -> None:
        assert extract_replacement_blocks("no markers here") == []

    def test_unclosed_replace_block_is_dropped(self) -> None:
        diff = "------- SEARCH\nold\n=======\nnew content"
        assert extract_replacement_blocks(diff) == []

    def test_multiline_replacement_is_preserved(self) -> None:
        diff = "------- SEARCH\nold\n=======\nline1\nline2\n+++++++ REPLACE"
        assert extract_replacement_blocks(diff) == ["line1\nline2"]


class TestStripStrings:
    def test_strips_double_quoted_string(self) -> None:
        assert strip_strings('x = "hello world"') == 'x = ""'

    def test_strips_single_quoted_string(self) -> None:
        assert strip_strings("x = 'hello world'") == "x = ''"

    def test_preserves_escaped_quotes_within_string(self) -> None:
        assert strip_strings('x = "a \\"quoted\\" value"') == 'x = ""'

    def test_leaves_unquoted_text_unchanged(self) -> None:
        assert strip_strings("x = 1 + 2") == "x = 1 + 2"


class TestContainsComment:
    def test_detects_hash_comment(self) -> None:
        assert contains_comment("x = 1  # comment") is True

    def test_detects_double_slash_comment(self) -> None:
        assert contains_comment("x = 1;  // comment") is True

    def test_hash_inside_string_is_not_a_comment(self) -> None:
        assert contains_comment('x = "#not-a-comment"') is False

    def test_double_slash_inside_string_is_not_a_comment(self) -> None:
        assert contains_comment('x = "https://example.com"') is False

    def test_shebang_is_not_a_comment(self) -> None:
        assert contains_comment("#!/usr/bin/env python") is False

    def test_no_comment_returns_false(self) -> None:
        assert contains_comment("x = 1 + 2") is False
