from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import threading
import time
from typing import TYPE_CHECKING

import pytest

from cline_hooks.core.state import ANCHOR_TTL_SECONDS, STATE_TTL_SECONDS, PluginStateStore, counter, set_hook_context
from cline_hooks.state import agents, memory, skills, workspace
from cline_hooks.state.finished import mark_finished

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


@dataclass
class _SampleState:
    count: int = counter()
    label: str = ""


def _setter(count: int, label: str = "") -> Callable[[_SampleState], None]:
    def apply(state: _SampleState) -> None:
        state.count = count
        state.label = label

    return apply


class TestPluginStateStore:
    def test_get_returns_default_when_no_state_file(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        assert store.get("task-1") == _SampleState()

    def test_update_then_get_round_trips(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(3, "x"))
        assert store.get("task-1") == _SampleState(count=3, label="x")

    def test_entries_isolated_per_task(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(3))
        assert store.get("task-2") == _SampleState()

    def test_reset_clears_entry(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(3))
        store.reset("task-1")
        assert store.get("task-1") == _SampleState()

    def test_reset_nonexistent_is_noop(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.reset("nonexistent")

    def test_reset_does_not_affect_other_tasks(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(1))
        store.update("task-2", _setter(2))
        store.reset("task-1")
        assert store.get("task-2") == _SampleState(count=2)

    def test_reset_clears_per_agent_entries_for_the_task(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(1))
        store.update("task-1:agent-a", _setter(2))
        store.update("task-2", _setter(3))
        store.reset("task-1")
        assert store.get("task-1") == _SampleState()
        assert store.get("task-1:agent-a") == _SampleState()
        assert store.get("task-2") == _SampleState(count=3)

    def test_drain_returns_task_then_children_and_removes_them(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        store = PluginStateStore("sample.json", _SampleState, path)
        store.update("task-1:agent-a", _setter(2))
        store.update("task-1", _setter(1))
        store.update("task-1:agent-b", _setter(3))
        assert store.drain("task-1") == [_SampleState(count=1), _SampleState(count=2), _SampleState(count=3)]
        assert json.loads(path.read_text())["entries"] == {}

    def test_drain_finished_only_drains_own_entry_and_finished_children(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        store = PluginStateStore("sample.json", _SampleState, path)
        store.update("task-1", _setter(1))
        store.update("task-1:agent-a", _setter(2))
        store.update("task-1:agent-b", _setter(3))
        mark_finished("task-1:agent-a")
        assert store.drain("task-1", finished_only=True) == [_SampleState(count=1), _SampleState(count=2)]
        assert json.loads(path.read_text())["entries"] == {"task-1:agent-b": {"count": 3, "label": ""}}

    def test_drain_absent_key_returns_empty_and_creates_no_file(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        store = PluginStateStore("sample.json", _SampleState, path)
        assert store.drain("task-1") == []
        assert not path.exists()

    def test_drain_leaves_unrelated_keys(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(1))
        store.update("task-10", _setter(2))
        store.update("other", _setter(3))
        store.drain("task-1")
        assert store.get("task-10") == _SampleState(count=2)
        assert store.get("other") == _SampleState(count=3)

    def test_corrupt_state_file_returns_default(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        path.write_text("not json")
        store = PluginStateStore("sample.json", _SampleState, path)
        assert store.get("task-1") == _SampleState()

    def test_malformed_entry_falls_back_to_default(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        path.write_text('{"task-1": "not-a-dict"}')
        store = PluginStateStore("sample.json", _SampleState, path)
        assert store.get("task-1") == _SampleState()

    def test_unknown_entry_field_falls_back_to_default(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        path.write_text('{"task-1": {"unknown_field": 1}}')
        store = PluginStateStore("sample.json", _SampleState, path)
        assert store.get("task-1") == _SampleState()

    def test_update_writes_via_tmp_file_then_replace(self, tmp_path: Path) -> None:
        path = tmp_path / "sample.json"
        store = PluginStateStore("sample.json", _SampleState, path)
        store.update("task-1", _setter(1))
        assert path.exists()
        assert not path.with_suffix(".json.tmp").exists()

    def test_default_path_uses_filename_under_data_dir(self) -> None:
        store = PluginStateStore("sample.json", _SampleState)
        assert store._path.name == "sample.json"

    def test_update_concurrent_threads_do_not_lose_updates(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        thread_count = 32
        barrier = threading.Barrier(thread_count)

        def increment() -> None:
            def mutate(state: _SampleState) -> int:
                state.count += 1
                return state.count

            barrier.wait()
            store.update("task-1", mutate)

        threads = [threading.Thread(target=increment) for _ in range(thread_count)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert store.get("task-1").count == thread_count


@dataclass
class _BandState:
    band: int | None = None


def _band_setter(band: int) -> Callable[[_BandState], None]:
    def apply(state: _BandState) -> None:
        state.band = band

    return apply


@dataclass
class _ListState:
    items: list[str] = field(default_factory=list)


def _appender(item: str) -> Callable[[_ListState], None]:
    return lambda state: state.items.append(item)


def _bump(state: _SampleState) -> None:
    state.count += 1


class TestContextAnchors:
    def test_a_record_drops_once_its_anchor_leaves_the_context(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        set_hook_context("task-1", "a1", ["a1"])
        store.update("task-1", _setter(3))
        set_hook_context("task-1", "a2", ["a2"])
        assert store.get("task-1") == _SampleState()

    def test_a_record_is_kept_when_no_anchors_are_sent(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        set_hook_context("task-1", "a1", None)
        store.update("task-1", _setter(3))
        set_hook_context("task-1", "a2", None)
        assert store.get("task-1") == _SampleState(count=3)

    def test_the_last_anchors_sent_still_apply_to_a_call_that_sends_none(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        set_hook_context("task-1", "a1", ["a1"])
        store.update("task-1", _setter(3))
        set_hook_context("task-1", "a1", None)
        assert store.get("task-1") == _SampleState(count=3)
        set_hook_context("task-1", "a2", ["a2"])
        set_hook_context("task-1", "a2", None)
        assert store.get("task-1") == _SampleState()

    def test_counters_count_only_live_anchors(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        for anchors in (["a1"], ["a1", "a2"], ["a1", "a2", "a3"]):
            set_hook_context("task-1", anchors[-1], anchors)
            store.update("task-1", _bump)
        set_hook_context("task-1", "b1", ["a1", "a2", "b1"])
        assert store.get("task-1") == _SampleState(count=2)
        store.update("task-1", _bump)
        assert store.get("task-1") == _SampleState(count=3)

    def test_a_record_written_without_an_anchor_is_kept(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        store.update("task-1", _setter(3))
        set_hook_context("task-1", "a1", ["a1"])
        assert store.get("task-1") == _SampleState(count=3)

    def test_another_agents_record_is_not_checked_against_this_context(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        set_hook_context("task-1:agent-a", "a1", ["a1"])
        store.update("task-1:agent-a", _setter(3))
        set_hook_context("task-1", "b1", ["b1"])
        assert store.get("task-1:agent-a") == _SampleState(count=3)

    def test_last_anchors_that_lack_the_calls_anchor_are_not_applied(self, tmp_path: Path) -> None:
        store = PluginStateStore("sample.json", _SampleState, tmp_path / "sample.json")
        set_hook_context("task-1", "a1", ["a0", "a1"])
        store.update("task-1", _bump)
        set_hook_context("task-1", "a0", ["a0"])
        set_hook_context("task-1", "a2", None)
        store.update("task-1", _bump)
        set_hook_context("task-1", "a3", ["a0", "a1", "a2", "a3"])
        assert store.get("task-1") == _SampleState(count=2)

    def test_each_write_under_a_new_anchor_stores_only_its_change(self, tmp_path: Path) -> None:
        path = tmp_path / "list.json"
        store = PluginStateStore("list.json", _ListState, path)
        anchors: list[str] = []
        for n in range(20):
            anchors.append(f"a{n}")
            set_hook_context("task-1", anchors[-1], anchors)
            store.update("task-1", _appender(f"item-{n}"))
        assert path.read_text().count('"item-0"') == 1
        set_hook_context("task-1", "b0", [*anchors[:10], "b0"])
        assert store.get("task-1") == _ListState([f"item-{n}" for n in range(10)])

    def test_a_plain_int_keeps_its_value_once_an_earlier_write_leaves_the_context(self, tmp_path: Path) -> None:
        store = PluginStateStore("band.json", _BandState, tmp_path / "band.json")
        for anchors, band in ((["a1"], 1), (["a1", "a2"], 2), (["a1", "a2", "a3"], 3)):
            set_hook_context("task-1", anchors[-1], anchors)
            store.update("task-1", _band_setter(band))
        set_hook_context("task-1", "b1", ["a1", "a3", "b1"])
        assert store.get("task-1") == _BandState(band=3)

    @pytest.mark.parametrize(
        ("record", "recorded"),
        [
            (lambda: skills.record_skill("task-1", "tdd"), lambda: skills.is_skill_called("task-1", "tdd")),
            (lambda: agents.record_agent_use("task-1", "Agent"), lambda: agents.has_agent_use("task-1")),
        ],
        ids=["skills", "agents"],
    )
    def test_a_tracker_forgets_a_record_once_its_anchor_leaves_the_context(
        self, record: Callable[[], None], recorded: Callable[[], bool]
    ) -> None:
        set_hook_context("task-1", "a1", ["a1"])
        record()
        assert recorded()
        set_hook_context("task-1", "a2", ["a2"])
        assert not recorded()

    def test_a_memory_write_record_survives_a_rewind_past_it(self) -> None:
        set_hook_context("task-1", "a1", ["a1"])
        memory.record_memory_write("task-1", "add_observations")
        set_hook_context("task-1", "a2", ["a2"])
        assert memory.has_memory_writes("task-1")

    def test_an_unanchored_store_keeps_state_after_a_rewind_past_it(self, tmp_path: Path) -> None:
        store = PluginStateStore("list.json", _ListState, tmp_path / "list.json", anchored=False)
        set_hook_context("task-1", "a1", ["a1"])
        store.update("task-1", _appender("kept"))
        set_hook_context("task-1", "a2", ["a2"])
        assert store.get("task-1") == _ListState(["kept"])

    def test_a_workspace_change_is_noted_again_after_a_rewind_past_it(self) -> None:
        set_hook_context("task-1", "a1", ["a1"])
        workspace.should_note_workspace_change("task-1", ["/a"])
        set_hook_context("task-1", "a2", ["a1", "a2"])
        assert workspace.should_note_workspace_change("task-1", ["/b"])
        set_hook_context("task-1", "a3", ["a1", "a3"])
        assert workspace.should_note_workspace_change("task-1", ["/b"])

    def test_writing_anchors_prunes_other_sessions_anchor_files_past_the_ttl(self, tmp_path: Path) -> None:
        anchors_dir = tmp_path / "context-anchors"
        set_hook_context("task-1", "a1", ["a1"])
        current = next(anchors_dir.glob("*.json"))
        stale_time = time.time() - ANCHOR_TTL_SECONDS - 60
        stale = [anchors_dir / "stale.json", anchors_dir / "stale.json.lock"]
        for path in [*stale, anchors_dir / "fresh.json"]:
            path.write_text("[]")
        for path in stale:
            os.utime(path, (stale_time, stale_time))
        (anchors_dir / "gone.json").symlink_to(tmp_path / "missing.json")
        (anchors_dir / "locked.json").mkdir()
        os.utime(anchors_dir / "locked.json", (stale_time, stale_time))

        set_hook_context("task-1", "a2", ["a1", "a2"])

        assert sorted(path.name for path in anchors_dir.iterdir()) == sorted([
            current.name,
            f"{current.name}.lock",
            "fresh.json",
            "gone.json",
            "locked.json",
        ])


@dataclass
class _FlagState:
    armed: bool = False


class TestConsumeAndClaim:
    def test_consume_fires_once_per_arming(self, tmp_path: Path) -> None:
        store = PluginStateStore("s.json", _FlagState, path=tmp_path / "s.json")
        assert store.consume("t", "armed") is False
        store.update("t", lambda state: setattr(state, "armed", True))
        assert store.consume("t", "armed") is True
        assert store.consume("t", "armed") is False

    def test_claim_succeeds_once_per_task(self, tmp_path: Path) -> None:
        store = PluginStateStore("s.json", _FlagState, path=tmp_path / "s.json")
        assert store.claim("t", "armed") is True
        assert store.claim("t", "armed") is False
        assert store.claim("other", "armed") is True


class TestSchemaVersionAndPruning:
    def test_unversioned_file_is_migrated(self, tmp_path: Path) -> None:
        path = tmp_path / "s.json"
        path.write_text(json.dumps({"task-1": {"count": 4, "label": ""}}))
        store = PluginStateStore("s.json", _SampleState, path)
        assert store.get("task-1") == _SampleState(count=4)
        store.update("task-2", _setter(1))
        assert store.get("task-1") == _SampleState(count=4)

    def test_newer_version_is_treated_as_empty(self, tmp_path: Path) -> None:
        path = tmp_path / "s.json"
        path.write_text(json.dumps({"version": 999, "entries": {"task-1": {"count": 4}}}))
        store = PluginStateStore("s.json", _SampleState, path)
        assert store.get("task-1") == _SampleState()
        store.update("task-2", _setter(1))
        assert store.get("task-2") == _SampleState(count=1)
        assert json.loads(path.read_text())["version"] != 999

    def test_stale_entries_are_pruned_on_write(self, tmp_path: Path) -> None:
        path = tmp_path / "s.json"
        store = PluginStateStore("s.json", _SampleState, path)
        store.update("old", _setter(1))
        store.update("recent", _setter(2))
        stored = json.loads(path.read_text())
        stored["touched"]["old"] -= STATE_TTL_SECONDS + 1
        path.write_text(json.dumps(stored))
        store.update("recent", _setter(3))
        assert store.get("old") == _SampleState()
        assert store.get("recent") == _SampleState(count=3)

    def test_unexpired_entries_survive_a_write(self, tmp_path: Path) -> None:
        path = tmp_path / "s.json"
        store = PluginStateStore("s.json", _SampleState, path)
        store.update("old", _setter(1))
        stored = json.loads(path.read_text())
        stored["touched"]["old"] -= STATE_TTL_SECONDS - 60
        path.write_text(json.dumps(stored))
        store.update("recent", _setter(2))
        assert store.get("old") == _SampleState(count=1)
