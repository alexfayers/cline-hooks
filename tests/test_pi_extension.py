from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any

import pytest

HARNESS = Path(__file__).parent / "pi_extension_harness.mjs"
TUI_STUB = Path(__file__).parent / "pi_tui_stub.mjs"
TEMPLATE = Path(__file__).parents[1] / "src" / "cline_hooks" / "frontends" / "pi" / "extension.ts"

HOOK_TIMEOUT_MS = "35_000"
GIT_TIMEOUT_MS = "2_000"
PENDING_SNAPSHOT_MAX_MS = "3_600_000"
TEST_HOOK_TIMEOUT_MS = 500
HUNG_HOOK_SECONDS = 20
REINSTALL = "Reinstall cline-hooks or its plugins, then rerun `cline-hook install pi`, to repair it."
RECOVER_PLACEHOLDER = '["__CLINE_HOOK_RECOVER_SCRIPTS__"]'
MAX_FAILURE_CHARS = 200

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def _run_harness(  # ruff: ignore[too-many-arguments]
    tmp_path: Path,
    cases: str,
    tool_input: dict[str, Any],
    *harness_args: str,
    read_stdin: str = "$(cat)",
    executable: bool = True,
    recover_scripts: tuple[str, ...] = (),
    **constants: int | str,
) -> dict[str, Any]:
    """Runs the harness on the template, with each of `constants` (by lowercase name) set in place of its default."""
    binary = tmp_path / "cline-hook"
    binary.write_text(
        f'#!/bin/sh\ncase "{read_stdin}" in {cases}'
        ' *\'"source":"compact"\'*) printf recap;;'
        ' *\'"source":"startup"\'*) printf \'{"message":"ctx","system_message":"hello %s"}\' $CLINE_HOOKS_FRONTEND;;'
        " esac\n",
        encoding="utf-8",
    )
    binary.chmod(0o755 if executable else 0o644)
    script = tmp_path / "cline-hooks.ts"
    template = TEMPLATE.read_text(encoding="utf-8").replace("__CLINE_HOOK_BINARY__", str(binary))
    assert RECOVER_PLACEHOLDER in template
    template = template.replace(RECOVER_PLACEHOLDER, json.dumps(list(recover_scripts)))
    defaults = {
        "hook_timeout_ms": (HOOK_TIMEOUT_MS, TEST_HOOK_TIMEOUT_MS),
        "git_timeout_ms": (GIT_TIMEOUT_MS, TEST_HOOK_TIMEOUT_MS),
        "pending_snapshot_max_ms": (PENDING_SNAPSHOT_MAX_MS, PENDING_SNAPSHOT_MAX_MS),
    }
    for name, (default, test_value) in defaults.items():
        line = f"{name.upper()} = {default};"
        assert line in template
        template = template.replace(line, f"{name.upper()} = {constants.get(name, test_value)};")
    script.write_text(template)
    tui = tmp_path / "node_modules" / "@earendil-works" / "pi-tui"
    tui.mkdir(parents=True)
    (tui / "package.json").write_text('{"name":"@earendil-works/pi-tui","type":"module","main":"index.js"}')
    shutil.copy(TUI_STUB, tui / "index.js")
    input_file = tmp_path / "input.json"
    input_file.write_text(json.dumps(tool_input), encoding="utf-8")
    completed = subprocess.run(
        ["node", str(HARNESS), str(script), str(input_file), *harness_args],  # ruff: ignore[start-process-with-partial-path]
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(completed.stdout)  # type: ignore[no-any-return]


def _run_extension(tmp_path: Path, hook_stdout: str, tool_input: dict[str, Any]) -> dict[str, Any]:
    cases = f"*'\"hook_event_name\":\"tool_call\"'*) printf '%s' '{hook_stdout}';;"
    return _run_harness(tmp_path, cases, tool_input)


def _step(event: str, call_id: str, tool: str, parent: str | None = None, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"toolName": tool, "toolCallId": call_id, "input": {}}
    if parent:
        payload["parentToolCallId"] = parent
    if event == "tool_result":
        payload |= {"content": [{"type": "text", "text": "ok"}], "isError": False}
    return {"event": event, "payload": payload | overrides}


def _run_steps(
    tmp_path: Path, replies: dict[str, str], steps: list[dict[str, Any]], hold_until: Path | None = None
) -> dict[str, Any]:
    """Fires the steps in order. Each reply is keyed by hook event and tool name, e.g. `tool_result:inner`.

    With `hold_until`, every hook waits for that file to exist before it answers.
    """
    hold = f"while [ ! -e '{hold_until}' ]; do sleep 0.01; done; " if hold_until else ""
    cases = "".join(
        f'*\'"hook_event_name":"{event}","tool_name":"{tool}"\'*) {hold}printf \'%s\' \'{stdout}\';;'
        for (event, tool), stdout in ((key.split(":"), stdout) for key, stdout in replies.items())
    )
    steps_file = tmp_path / "steps.json"
    steps_file.write_text(json.dumps(steps), encoding="utf-8")
    return _run_harness(tmp_path, cases, {}, str(steps_file))


def test_the_updated_input_replaces_the_tool_input(tmp_path: Path) -> None:
    hook_stdout = json.dumps({"updated_input": {"task": "do it. hint"}, "message": "ctx"})
    result = _run_extension(tmp_path, hook_stdout, {"task": "do it", "definition": "worker"})
    assert result["input"] == {"task": "do it. hint"}
    assert result["content"][-1]["text"] == "ctx"


@pytest.mark.parametrize(
    ("env", "identity"),
    [
        ({"PI_CONTEXT_ROLE": "reader", "PI_CONTEXT_RUN_ID": "a1b2c3d4"}, '"agent_type":"reader","agent_id":"a1b2c3d4"'),
        (
            {
                "PI_CONTEXT_ROLE": "reader",
                "PI_CONTEXT_RUN_ID": "a1b2c3d4",
                "PI_HERDSMAN_AGENT_DEFINITION": "worker",
                "PI_HERDSMAN_RUN_ID": "run-9",
            },
            '"agent_type":"worker","agent_id":"run-9"',
        ),
    ],
    ids=["pi-context", "herdsman-wins"],
)
def test_the_child_identity_comes_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], identity: str
) -> None:
    for name in ("PI_CONTEXT_ROLE", "PI_CONTEXT_RUN_ID", "PI_HERDSMAN_AGENT_DEFINITION", "PI_HERDSMAN_RUN_ID"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    cases = f"*'{identity}'*) printf '%s' '{{\"updated_input\":{{\"seen\":true}}}}';;"
    assert _run_harness(tmp_path, cases, {})["input"] == {"seen": True}


def test_plain_text_context_leaves_the_tool_input_alone(tmp_path: Path) -> None:
    result = _run_extension(tmp_path, "REMINDER: plain", {"task": "do it"})
    assert result["input"] == {"task": "do it"}
    assert result["content"][-1]["text"] == "REMINDER: plain"
    assert result["structuredContent"] == {"ok": True}


def test_a_pi_context_writer_sends_its_worktree_as_the_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PI_CONTEXT_WORKTREE", "/work/worktree")
    cases = '*\'"cwd":"/work/worktree"\'*\'"hook_event_name":"tool_call"\'*) printf in-worktree;;'
    assert _run_harness(tmp_path, cases, {"task": "do it"})["content"][-1]["text"] == "in-worktree"


def test_a_hook_still_running_at_the_timeout_is_killed_and_the_call_allowed(tmp_path: Path) -> None:
    pid_file = tmp_path / "hung.pid"
    cases = f'*\'"hook_event_name":"tool_call"\'*) sleep {HUNG_HOOK_SECONDS} & echo $! > {pid_file}; wait; exit 2;;'
    started = time.monotonic()
    result = _run_harness(tmp_path, cases, {"task": "do it"})
    assert result["blocked"] is False
    assert time.monotonic() - started < HUNG_HOOK_SECONDS
    hung_child = subprocess.run(
        ["ps", "-o", "stat=", "-p", pid_file.read_text().strip()],  # ruff: ignore[start-process-with-partial-path]
        capture_output=True,
        text=True,
        check=False,
    )
    assert hung_child.stdout.strip() in {"", "Z"}


def test_a_hook_that_exits_without_reading_its_payload_allows_the_call(tmp_path: Path) -> None:
    result = _run_harness(tmp_path, "", {"task": "x" * 1024 * 1024}, read_stdin="")
    assert result["blocked"] is False


def test_a_compaction_is_relayed_as_a_compact_task_start(tmp_path: Path) -> None:
    assert _run_extension(tmp_path, "", {"task": "do it"})["queued"][-1] == "recap"


def test_a_session_start_user_message_is_shown_and_its_context_queued(tmp_path: Path) -> None:
    result = _run_extension(tmp_path, "", {"task": "do it"})
    assert result["notified"] == ["hello pi"]
    assert "ctx" in result["queued"]


FAILING_START = "*'\"source\":\"startup\"'*) echo 'Traceback' >&2; echo 'ImportError: boom' >&2; exit 1;;"


def _recover_script(tmp_path: Path, name: str) -> None:
    script = tmp_path / name
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)


def test_a_failed_session_start_names_the_recover_script_next_to_the_hook(tmp_path: Path) -> None:
    _recover_script(tmp_path, "fake-recover")

    result = _run_harness(tmp_path, FAILING_START, {"task": "do it"}, recover_scripts=("fake-recover",))

    note = "cline-hook failed at session start (exit 1: ImportError: boom). Run `fake-recover` to repair it."
    assert result["notified"] == [note]
    assert note in result["queued"]


def test_a_failed_session_start_ignores_recover_scripts_no_plugin_ships(tmp_path: Path) -> None:
    _recover_script(tmp_path, "other-recover")

    result = _run_harness(tmp_path, FAILING_START, {"task": "do it"}, recover_scripts=("fake-recover",))

    assert result["notified"] == [f"cline-hook failed at session start (exit 1: ImportError: boom). {REINSTALL}"]


def test_a_failed_session_start_names_a_windows_recover_script_without_its_extension(tmp_path: Path) -> None:
    _recover_script(tmp_path, "fake-recover.cmd")

    result = _run_harness(tmp_path, FAILING_START, {"task": "do it"}, recover_scripts=("fake-recover",))

    assert result["notified"][0].endswith("Run `fake-recover` to repair it.")


def test_a_session_start_hook_that_times_out_says_so(tmp_path: Path) -> None:
    cases = f'*\'"source":"startup"\'*) sleep {HUNG_HOOK_SECONDS};;'

    result = _run_harness(tmp_path, cases, {"task": "do it"})

    assert result["notified"] == [
        f"cline-hook failed at session start (timed out after {TEST_HOOK_TIMEOUT_MS / 1000}s). {REINSTALL}"
    ]


def test_a_failed_session_start_caps_the_stderr_line(tmp_path: Path) -> None:
    cases = f"*'\"source\":\"startup\"'*) printf '%0{MAX_FAILURE_CHARS * 2}d' 0 >&2; exit 1;;"

    result = _run_harness(tmp_path, cases, {"task": "do it"})

    failure = result["notified"][0].split("(", 1)[1].split(")", 1)[0]
    assert failure == f"exit 1: {'0' * MAX_FAILURE_CHARS}..."


def test_a_session_start_hook_that_blocks_shows_no_failure(tmp_path: Path) -> None:
    cases = '*\'"source":"startup"\'*) echo held >&2; exit 2;;'

    result = _run_harness(tmp_path, cases, {"task": "do it"})

    assert not any("failed at session start" in note for note in result["notified"])


def test_a_session_start_hook_that_cannot_run_says_to_reinstall(tmp_path: Path) -> None:
    result = _run_harness(tmp_path, "", {"task": "do it"}, executable=False)

    assert len(result["notified"]) == 1
    assert result["notified"][0].startswith("cline-hook failed at session start (spawn ")
    assert result["notified"][0].endswith(f"). {REINSTALL}")


def test_a_reminder_from_a_nested_call_is_delivered_on_the_outer_result(tmp_path: Path) -> None:
    steps = [
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c1/1", "inner", "c1"),
        _step("tool_result", "c1/1", "inner", "c1"),
        _step("tool_execution_end", "c1/1", "inner"),
        _step("tool_result", "c1", "script"),
    ]
    results = _run_steps(tmp_path, {"tool_result:inner": "REMINDER: build"}, steps)["results"]
    assert results[2] is None
    assert results[4]["content"][-1]["text"] == "REMINDER: build"


def test_identical_reminders_are_delivered_once_in_arrival_order(tmp_path: Path) -> None:
    steps = [_step("tool_call", "c1", "script")]
    for child in ("c1/1", "c1/2"):
        steps += [_step("tool_call", child, "inner", "c1"), _step("tool_result", child, "inner", "c1")]
    steps += [_step("tool_result", "c1", "script")]
    replies = {"tool_result:inner": "REMINDER: build", "tool_result:script": "REMINDER: script"}
    result = _run_steps(tmp_path, replies, steps)["results"][-1]
    assert result["content"][-1]["text"] == "REMINDER: build\n\nREMINDER: script"


def test_a_reminder_arriving_after_the_outer_result_is_queued_for_the_next_turn(tmp_path: Path) -> None:
    steps = [
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c1/1", "inner", "c1"),
        _step("tool_result", "c1", "script"),
        _step("tool_execution_end", "c1", "script"),
        _step("tool_result", "c1/1", "inner", "c1"),
        _step("tool_result", "c1/1", "inner", "c1"),
    ]
    assert _run_steps(tmp_path, {"tool_result:inner": "REMINDER: late"}, steps)["queued"] == ["REMINDER: late"]


def test_a_reminder_after_the_outer_call_ended_without_a_result_is_queued(tmp_path: Path) -> None:
    steps = [
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c1/1", "inner", "c1"),
        _step("tool_execution_end", "c1", "script"),
        _step("tool_result", "c1/1", "inner", "c1"),
    ]
    assert _run_steps(tmp_path, {"tool_result:inner": "REMINDER: late"}, steps)["queued"] == ["REMINDER: late"]


def test_a_reminder_arriving_after_the_session_changed_is_dropped(tmp_path: Path) -> None:
    steps = [
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c1/1", "inner", "c1"),
        _step("tool_result", "c1", "script"),
        {"event": "session_start", "payload": {"reason": "new"}},
        _step("tool_result", "c1/1", "inner", "c1"),
    ]
    assert _run_steps(tmp_path, {"tool_result:inner": "REMINDER: late"}, steps)["queued"] == []


def test_reminders_from_deeper_calls_reach_only_their_own_outer_result(tmp_path: Path) -> None:
    steps = [
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c2", "script"),
        _step("tool_call", "c1/1", "middle", "c1"),
        _step("tool_call", "c1/1/1", "deep", "c1/1"),
        _step("tool_result", "c1/1/1", "deep", "c1/1"),
        _step("tool_result", "c1/1", "middle", "c1"),
        _step("tool_result", "c2", "script"),
        _step("tool_result", "c1", "script"),
    ]
    replies = {"tool_result:deep": "REMINDER: deep", "tool_result:middle": "REMINDER: middle"}
    results = _run_steps(tmp_path, replies, steps)["results"]
    assert results[-1]["content"][-1]["text"] == "REMINDER: deep\n\nREMINDER: middle"
    assert results[-2] is None


def test_a_reminder_from_a_nested_hook_still_running_when_the_outer_call_ends_is_queued(tmp_path: Path) -> None:
    release = tmp_path / "release"
    steps = [
        _step("tool_execution_start", "c1", "script"),
        _step("tool_execution_start", "c1/1", "inner", "c1"),
        {**_step("tool_call", "c1/1", "inner", "c1"), "defer": True},
        _step("tool_result", "c1", "script"),
        _step("tool_execution_end", "c1", "script"),
        {"writeFile": str(release), "join": True},
    ]
    result = _run_steps(tmp_path, {"tool_call:inner": "REMINDER: pre"}, steps, hold_until=release)
    assert result["queued"] == ["REMINDER: pre"]


def test_a_reminder_from_a_nested_hook_still_running_when_the_session_changes_is_dropped(tmp_path: Path) -> None:
    release = tmp_path / "release"
    steps = [
        _step("tool_execution_start", "c1", "script"),
        _step("tool_execution_start", "c1/1", "inner", "c1"),
        {**_step("tool_call", "c1/1", "inner", "c1"), "defer": True},
        _step("tool_result", "c1", "script"),
        {"event": "session_start", "payload": {"reason": "new"}},
        {"writeFile": str(release), "join": True},
    ]
    result = _run_steps(tmp_path, {"tool_call:inner": "REMINDER: pre"}, steps, hold_until=release)
    assert result["queued"] == []


def _entry(entry_id: str, entry_type: str, *messages: dict[str, Any]) -> dict[str, Any]:
    return {"sourceEntry": {"id": entry_id, "type": entry_type}, "messages": list(messages)}


def _sent_payloads(tmp_path: Path, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    log = tmp_path / "payloads.jsonl"
    steps_file = tmp_path / "steps.json"
    steps_file.write_text(json.dumps(steps), encoding="utf-8")
    _run_harness(tmp_path, "", {}, str(steps_file), read_stdin=f"$(tee -a {log}; echo >> {log})")
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_a_tool_hook_anchors_to_its_call_and_sends_the_context_once_per_leaf(tmp_path: Path) -> None:
    assistant = {"role": "assistant", "content": [{"type": "text", "text": "hi"}, {"type": "toolCall", "id": "c1"}]}
    entries = [
        _entry("e0", "message"),
        _entry("e1", "message", {"role": "user", "content": "go"}),
        _entry("e2", "message", assistant),
        _entry("e3", "custom"),
    ]
    steps = [
        {"session": {"leafId": "e2", "entries": entries}},
        _step("tool_call", "c1", "read"),
        _step("tool_result", "c1", "read"),
        {"session": {"leafId": "e4", "entries": entries}},
        _step("tool_call", "c2", "read"),
    ]
    sent = [(payload["anchor_id"], payload.get("context_anchors")) for payload in _sent_payloads(tmp_path, steps)]
    assert sent == [("c1", ["e1", "e2", "c1", "e3"]), ("c1", None), ("c2", ["e1", "e2", "c1", "e3"])]


def test_a_hook_outside_a_tool_call_anchors_to_the_leaf(tmp_path: Path) -> None:
    steps: list[dict[str, Any]] = [
        {"session": {"leafId": "e1", "entries": [_entry("e1", "message")]}},
        {"event": "before_agent_start", "payload": {"messageType": "user", "prompt": "go"}},
    ]
    assert _sent_payloads(tmp_path, steps)[0]["anchor_id"] == "e1"


def test_a_nested_call_anchors_to_its_root_call(tmp_path: Path) -> None:
    assistant = {"role": "assistant", "content": [{"type": "toolCall", "id": "c1"}]}
    steps = [
        {"session": {"leafId": "e1", "entries": [_entry("e1", "message", assistant)]}},
        _step("tool_call", "c1", "script"),
        _step("tool_call", "c1/1", "inner", "c1"),
        _step("tool_result", "c1/1", "inner", "c1"),
    ]
    assert [payload["anchor_id"] for payload in _sent_payloads(tmp_path, steps)] == ["c1", "c1", "c1"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],  # ruff: ignore[start-process-with-partial-path]
        cwd=repo,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    (repo / "clean.txt").write_text("clean\n", encoding="utf-8")
    (repo / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    (repo / "dirty.txt").write_text("dirty, edited\n", encoding="utf-8")
    return repo.resolve()


def _tool_result(  # ruff: ignore[too-many-arguments]
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cwd: Path,
    command: str,
    *,
    tool: str = "bash",
    call_id: str = "c1",
    later_call: bool = False,
    worktree: Path | None = None,
    **harness_options: Any,
) -> dict[str, Any]:
    """Runs one `tool` call of `command` in `cwd` and returns the payload its tool_result hook got.

    With `later_call`, another bash call starts while the first runs.
    With `worktree`, it is the `PI_CONTEXT_WORKTREE` root.
    """
    monkeypatch.setenv("HARNESS_CWD", str(cwd))
    monkeypatch.delenv("PI_CONTEXT_WORKTREE", raising=False)
    if worktree:
        monkeypatch.setenv("PI_CONTEXT_WORKTREE", str(worktree))
    payloads = tmp_path / "payloads"
    payloads.mkdir()
    steps = [
        _step("tool_call", call_id, tool, input={"command": command}),
        {"shell": command},
        *([_step("tool_call", "later", "bash", input={"command": "ls"})] if later_call else []),
        _step("tool_result", call_id, tool, input={"command": command}),
    ]
    steps_file = tmp_path / "steps.json"
    steps_file.write_text(json.dumps(steps), encoding="utf-8")
    _run_harness(tmp_path, "", {}, str(steps_file), read_stdin=f"$(tee {payloads}/$$.json)", **harness_options)
    results = [json.loads(path.read_text(encoding="utf-8")) for path in payloads.iterdir()]
    (result,) = [payload for payload in results if payload["hook_event_name"] == "tool_result"]
    return result  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    ("command", "changed"),
    [
        ("echo more >> clean.txt", ["clean.txt"]),
        ("echo new > new.txt", ["new.txt"]),
        ("rm clean.txt", ["clean.txt"]),
        ("echo again >> dirty.txt", ["dirty.txt"]),
        ("git checkout -q -- dirty.txt", ["dirty.txt"]),
        ("git mv clean.txt renamed.txt", ["clean.txt", "renamed.txt"]),
        ("ls", []),
    ],
)
def test_a_shell_call_reports_the_paths_it_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path, command: str, changed: list[str]
) -> None:
    result = _tool_result(tmp_path, monkeypatch, repo, command)
    assert result["changed_paths"] == [str(repo / name) for name in changed]


def test_a_nested_shell_call_reports_its_changed_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    result = _tool_result(tmp_path, monkeypatch, repo, "echo new > new.txt", call_id="c1/1")
    assert result["changed_paths"] == [str(repo / "new.txt")]


def test_a_shell_call_outside_git_reports_no_changed_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    result = _tool_result(tmp_path, monkeypatch, outside, "echo new > new.txt")
    assert result["changed_paths"] == []


def test_a_read_only_tool_sends_no_changed_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    assert "changed_paths" not in _tool_result(tmp_path, monkeypatch, repo, "echo new > new.txt", tool="read")


def test_a_slow_git_skips_the_changed_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    slow_bin = tmp_path / "bin"
    slow_bin.mkdir()
    (slow_bin / "git").write_text(f'#!/bin/sh\nsleep 1\nexec {shutil.which("git")} "$@"\n', encoding="utf-8")
    (slow_bin / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{slow_bin}:{os.environ['PATH']}")
    result = _tool_result(tmp_path, monkeypatch, repo, "echo new > new.txt", git_timeout_ms=100)
    assert "changed_paths" not in result
    assert "timed out after 100 ms" in result["changed_paths_skipped"]


def test_a_repo_made_during_the_session_is_tracked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    result = _tool_result(tmp_path, monkeypatch, outside, "git init -q && echo new > new.txt")
    assert result["changed_paths"] == [str(outside.resolve() / "new.txt")]


def test_a_failed_git_status_after_the_call_skips_the_changed_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    failing_bin = tmp_path / "bin"
    failing_bin.mkdir()
    marker = tmp_path / "fail"
    (failing_bin / "git").write_text(
        f'#!/bin/sh\ncase "$*" in *status*) [ -e {marker} ] && exit 3;; esac\nexec {shutil.which("git")} "$@"\n',
        encoding="utf-8",
    )
    (failing_bin / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{failing_bin}:{os.environ['PATH']}")
    result = _tool_result(tmp_path, monkeypatch, repo, f"touch {marker}")
    assert "changed_paths" not in result
    assert "exited with code 3" in result["changed_paths_skipped"]


def test_a_failed_root_is_named_while_the_other_root_reports_its_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    _git(broken, "init", "-q")
    failing_bin = tmp_path / "bin"
    failing_bin.mkdir()
    (failing_bin / "git").write_text(
        f'#!/bin/sh\ncase "$*" in *status*) [ "$PWD" = {broken.resolve()} ] && exit 3;; esac\n'
        f'exec {shutil.which("git")} "$@"\n',
        encoding="utf-8",
    )
    (failing_bin / "git").chmod(0o755)
    monkeypatch.setenv("PATH", f"{failing_bin}:{os.environ['PATH']}")
    result = _tool_result(tmp_path, monkeypatch, repo, "echo new > new.txt", worktree=broken)
    assert result["changed_paths"] == [str(repo / "new.txt")]
    assert result["changed_paths_skipped"].startswith(f"{broken.resolve()}: ")
    assert "exited with code 3" in result["changed_paths_skipped"]


def test_a_branch_switch_reports_the_paths_it_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    _git(repo, "switch", "-qc", "other")
    (repo / "clean.txt").write_text("other\n", encoding="utf-8")
    (repo / "added.txt").write_text("added\n", encoding="utf-8")
    _git(repo, "add", "clean.txt", "added.txt")
    _git(repo, "commit", "-qm", "other")
    _git(repo, "switch", "-q", "-")
    result = _tool_result(tmp_path, monkeypatch, repo, "git switch -q other")
    assert result["changed_paths"] == [str(repo / "added.txt"), str(repo / "clean.txt")]


def test_a_commit_reports_the_paths_it_committed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    result = _tool_result(tmp_path, monkeypatch, repo, "git -c user.name=t -c user.email=t@t commit -qam edit")
    assert result["changed_paths"] == [str(repo / "dirty.txt")]


def test_a_shell_call_leaves_the_git_index_unwritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    index = repo / ".git" / "index"
    written = index.stat().st_mtime_ns
    _tool_result(tmp_path, monkeypatch, repo, "touch clean.txt")
    assert index.stat().st_mtime_ns == written


def test_a_pending_snapshot_past_its_bound_is_evicted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    result = _tool_result(
        tmp_path, monkeypatch, repo, "sleep 0.2; echo new > new.txt", later_call=True, pending_snapshot_max_ms="100"
    )
    assert "changed_paths" not in result


@pytest.mark.parametrize(
    ("expanded", "width", "output_pad", "rendered"),
    [
        (False, 80, 0, ["<muted>hook · Stop: tests failing</muted><muted> · </muted>[ctrl+o to expand]"]),
        (False, 40, 2, ["  <muted>hook · Stop: t...</muted><muted> · </muted>[ctrl+o to expand]"]),
        (False, 10, 0, ["<muted>hook · </muted>..."]),
        (True, 80, 0, None),
    ],
)
def test_a_hook_message_renders_as_one_muted_line_until_expanded(
    tmp_path: Path, expanded: bool, width: int, output_pad: int, rendered: list[str] | None
) -> None:
    content = "Stop: tests failing\nrun them again"
    steps = [{"render": {"content": content, "expanded": expanded, "width": width, "outputPad": output_pad}}]
    assert _run_steps(tmp_path, {}, steps)["results"] == [rendered]


def test_the_stop_hook_gets_the_closing_assistant_text(tmp_path: Path) -> None:
    messages = [
        {"role": "assistant", "content": [{"type": "text", "text": "Is it green?"}, {"type": "toolCall", "id": "c1"}]},
        {"role": "toolResult", "content": [{"type": "text", "text": "ok"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "Done. "}, {"type": "text", "text": "Ship it?"}]},
    ]
    steps = [{"event": "agent_end", "payload": {"type": "agent_end", "messages": messages}}]
    assert _sent_payloads(tmp_path, steps)[-1]["last_assistant_message"] == "Done. \nShip it?"
