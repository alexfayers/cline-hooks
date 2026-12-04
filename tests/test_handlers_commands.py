from __future__ import annotations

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
    def test_splits_an_unclosed_brace_expansion_without_bashlex(self) -> None:
        commands = extract_commands(parse_command("echo a'${b' x}; git push"))
        assert [(cmd.name, cmd.words) for cmd in commands] == [("echo", ["a${b", "x}"]), ("git", ["push"])]

    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("[[ -n x ]] && git push origin", [("[[", ["-n", "x", "]]"]), ("git", ["push", "origin"])]),
            ("a=(1 2); FOO=1 git push", [("1", ["2"]), ("git", ["push"])]),
            ("ls $((1+2)) | gh pr create", [("ls", ["$((1+2))"]), ("gh", ["pr", "create"])]),
            ('[[ -n "$(git push)" ]]', [("[[", ["-n", "$(git push)", "]]"]), ("git", ["push"])]),
            (
                '[[ -d .git ]] && git -C "$(git rev-parse --show-toplevel)" push --force',
                [
                    ("[[", ["-d", ".git", "]]"]),
                    ("git", ["-C", "$(git rev-parse --show-toplevel)", "push", "--force"]),
                    ("git", ["rev-parse", "--show-toplevel"]),
                ],
            ),
            ("[[ x ]] && X=$(pwd)/y git push", [("[[", ["x", "]]"]), ("git", ["push"]), ("pwd", [])]),
            (
                "git commit -m \"$(cat <<'EOF'\nmsg; git push\nEOF\n)\" --no-verify",
                [("git", ["commit", "-m", "$(cat <<'EOF'\nmsg; git push\nEOF\n)", "--no-verify"]), ("cat", [])],
            ),
            ('[[ x ]]; : > "$(git push)"', [("[[", ["x", "]]"]), (":", []), ("git", ["push"])]),
            (
                "[[ x ]]; case $CI in\n true) npm test;;\n *) ls;;\nesac",
                [("[[", ["x", "]]"]), ("npm", ["test"]), ("ls", [])],
            ),
            (
                "[[ $v =~ ^(true|false)$ ]] && git push",
                [("[[", ["$v", "=~", "^(true|false)$", "]]"]), ("git", ["push"])],
            ),
            ("if [[ $c =~ ^(git|rm)$ ]]; then ls; fi", [("[[", ["$c", "=~", "^(git|rm)$", "]]"]), ("ls", [])]),
            ("[[ -n $x ]]&& git push", [("[[", ["-n", "$x", "]]"]), ("git", ["push"])]),
            ("[[ x ]]; rm -f $((2*(n+1)))", [("[[", ["x", "]]"]), ("rm", ["-f", "$((2*(n+1)))"])]),
            ("x=$((cd r; git push) 2>&1); [[ x ]]", [("cd", ["r"]), ("git", ["push"]), ("[[", ["x", "]]"])]),
            ("f() { git push; }; [[ x ]]", [("git", ["push"]), ("[[", ["x", "]]"])]),
            (
                "[[ x ]] && gh pr create --body-file <(echo b) --title x",
                [
                    ("[[", ["x", "]]"]),
                    ("gh", ["pr", "create", "--body-file", "<(echo b)", "--title", "x"]),
                    ("echo", ["b"]),
                ],
            ),
            ("[[ x ]]; function f { git push; }", [("[[", ["x", "]]"]), ("git", ["push"])]),
            ("(( n <<= 1 )); [[ x ]]\ngit push", [("[[", ["x", "]]"]), ("git", ["push"])]),
            ("cat <<-EOF\n  EOF\n\tEOF\n[[ x ]]", [("cat", []), ("[[", ["x", "]]"])]),
            ("[[ x ]] && ls $'a\\'; rm -f x'", [("[[", ["x", "]]"]), ("ls", ["a\\'; rm -f x"])]),
            ("if [[ x ]]; then\n  ./gradlew test 2>&1 >log\nfi", [("[[", ["x", "]]"]), ("gradlew", ["test"])]),
            (
                "cat <<'EOF' >f\ngit push\nEOF\n[[ x ]] && gh pr create",
                [("cat", []), ("[[", ["x", "]]"]), ("gh", ["pr", "create"])],
            ),
            ("[[ x ]] # git push", [("[[", ["x", "]]"])]),
            ("case $x in a) git push;; esac", [("git", ["push"])]),
        ],
    )
    def test_splits_a_line_bashlex_cannot_parse(self, command: str, expected: list[tuple[str, list[str]]]) -> None:
        assert [(cmd.name, cmd.words) for cmd in extract_commands(parse_command(command))] == expected

    def test_keeps_word_positions_of_a_line_bashlex_cannot_parse(self) -> None:
        command = "[[ x ]] && ./gradlew  'a b'"
        (_, cmd) = extract_commands(parse_command(command))
        assert (cmd.typed_name, command[: cmd.name_end], command[: cmd.word_ends[0]]) == (
            "./gradlew",
            "[[ x ]] && ./gradlew",
            command,
        )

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
