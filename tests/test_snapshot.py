from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.generate_snapshot import (
    atomic_write_json,
    load_lane_overrides,
    load_events,
    reduce_events,
)
from scripts.reset_demo_state import BASELINE_EVENTS
from scripts.reset_demo_state import reset_demo_state


class SnapshotTests(unittest.TestCase):
    def test_duplicate_event_replay_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            payload = {
                "event_id": "evt-1",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "task-1",
                "task_title": "Do the thing",
                "status": "doing",
                "progress_text": "Still running.",
                "timestamp": "2026-04-04T10:00:00Z",
            }
            path.write_text(
                json.dumps(payload) + "\n" + json.dumps(payload) + "\n",
                encoding="utf-8",
            )
            events, errors = load_events(path)
            snapshot = reduce_events(events)
            self.assertEqual(errors, [])
            self.assertEqual(snapshot["summary"]["total"], 1)

    def test_atomic_write_json_replaces_file_with_valid_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "snapshot.json"
            atomic_write_json({"hello": "world"}, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"hello": "world"})

    def test_blocked_task_moves_into_attention_lane(self) -> None:
        now = datetime(2026, 4, 4, 10, 20, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "claude-code",
                        "project_path": "/tmp/demo",
                        "session_hint": "blocked-1",
                        "task_title": "Broken rollback path",
                        "status": "blocked",
                        "progress_text": "Needs manual repair.",
                        "timestamp": "2026-04-04T10:00:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)
            self.assertEqual(len(snapshot["tasks"]["needs_attention"]), 1)
            self.assertEqual(snapshot["tasks"]["needs_attention"][0]["attention_reason"], "blocked")

    def test_stale_doing_task_from_live_source_moves_to_verify_lane(self) -> None:
        now = datetime(2026, 4, 4, 11, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "claude-code",
                        "project_path": "/tmp/demo",
                        "session_hint": "stale-1",
                        "task_title": "Long running task",
                        "status": "doing",
                        "progress_text": "Still running.",
                        "timestamp": "2026-04-04T10:00:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)
            task = snapshot["workflow_lanes"]["verify"][0]
            self.assertEqual(task["display_lane"], "VERIFY")
            self.assertEqual(task["risk_badges"], [])

    def test_old_done_task_does_not_get_stale_risk_badge(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "claude-code",
                        "project_path": "/tmp/demo",
                        "session_hint": "done-1",
                        "task_title": "Completed task",
                        "status": "done",
                        "progress_text": "Finished cleanly.",
                        "timestamp": "2026-03-01T10:00:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events)
            task = snapshot["tasks"]["recently_done"][0]
            self.assertEqual(task["risk_badges"], [])
            self.assertEqual(task["workflow_stage"], "DONE")
            self.assertEqual(task["display_lane"], "DONE")

    def test_stopped_task_within_one_week_stays_in_ready_lane(self) -> None:
        now = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "resume-30d",
                        "task_title": "继续把第三章改顺。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": (now - timedelta(days=3)).isoformat().replace("+00:00", "Z"),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 1)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 0)
        self.assertEqual(snapshot["workflow_lanes"]["ready"][0]["done_reason"], None)

    def test_ready_like_task_older_than_one_week_is_hidden_from_main_board(self) -> None:
        now = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "hidden-ready",
                        "task_title": "继续补完发布说明。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": (now - timedelta(days=10)).isoformat().replace("+00:00", "Z"),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 0)
        self.assertEqual(snapshot["summary"]["total"], 0)

    def test_stopped_task_after_thirty_days_moves_to_done_lane(self) -> None:
        now = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "ended-30d",
                        "task_title": "第三章已经收尾。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": (now - timedelta(days=31)).isoformat().replace("+00:00", "Z"),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["done"][0]["done_reason"], "inactive")

    def test_manual_done_override_moves_task_into_done_lane(self) -> None:
        now = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            event_time = now - timedelta(days=2)
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "manual-done",
                        "task_title": "继续整理设计文档。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": event_time.isoformat().replace("+00:00", "Z"),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            overrides = {
                "codex-cli::/tmp/demo::manual-done": {
                    "display_lane": "DONE",
                    "updated_at": now.isoformat().replace("+00:00", "Z"),
                    "source": "manual",
                }
            }
            snapshot = reduce_events(events, now=now, lane_overrides=overrides)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 1)
        task = snapshot["workflow_lanes"]["done"][0]
        self.assertEqual(task["done_reason"], "manual")
        self.assertEqual(task["manual_lane_override"], "DONE")

    def test_new_event_beats_older_manual_override(self) -> None:
        now = datetime(2026, 4, 5, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            event_time = now - timedelta(hours=1)
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "override-stale",
                        "task_title": "继续改第三章。",
                        "status": "doing",
                        "progress_text": "Still running.",
                        "timestamp": event_time.isoformat().replace("+00:00", "Z"),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            overrides = {
                "codex-cli::/tmp/demo::override-stale": {
                    "display_lane": "DONE",
                    "updated_at": (now - timedelta(days=1)).isoformat().replace("+00:00", "Z"),
                    "source": "manual",
                }
            }
            snapshot = reduce_events(events, now=now, lane_overrides=overrides)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["verify"], 1)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 0)

    def test_recent_stopped_task_without_completion_signal_maps_to_verify_lane(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "resume-1",
                        "task_title": "我已经继续改了第三章开头，重点是把第一屏改成先刺破错觉。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": now,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events)
            task = snapshot["workflow_lanes"]["verify"][0]
            self.assertEqual(task["display_lane"], "VERIFY")

    def test_done_task_waiting_for_human_maps_to_verify_lane(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "handoff-1",
                        "task_title": "如果你愿意，我下一步可以继续把第四章也按这条线改掉。",
                        "status": "done",
                        "progress_text": "Session ended.",
                        "timestamp": now,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events)
            task = snapshot["workflow_lanes"]["verify"][0]
            self.assertEqual(task["display_lane"], "VERIFY")

    def test_review_like_task_maps_into_verify_lane(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "review-1",
                        "task_title": "Run QA review pass",
                        "status": "review",
                        "progress_text": "Waiting for verification before calling it done.",
                        "timestamp": now,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events)
            task = snapshot["tasks"]["in_progress"][0]
            self.assertEqual(task["workflow_stage"], "VERIFY")
            self.assertEqual(task["display_lane"], "VERIFY")
            self.assertEqual(len(snapshot["workflow_lanes"]["verify"]), 1)

    def test_tool_specific_alias_maps_to_verify_lane(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "cursor",
                        "project_path": "/tmp/demo",
                        "session_hint": "review-1",
                        "task_title": "Cursor review handoff",
                        "status": "awaiting_review",
                        "progress_text": "Needs a final review pass.",
                        "timestamp": now,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events)
            task = snapshot["tasks"]["in_progress"][0]
            self.assertEqual(task["normalized_raw_status"], "review")
            self.assertEqual(task["workflow_stage"], "VERIFY")
            self.assertEqual(snapshot["summary"]["workflow_counts"]["verify"], 1)

    def test_load_events_enriches_weak_codex_title_from_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "sess-continue",
                        "task_title": "继续",
                        "status": "doing",
                        "progress_text": "Prompt submitted: 继续",
                        "timestamp": now,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with mock.patch(
                "scripts.generate_snapshot.codex_transcript_task_title",
                return_value="第三章开头改成先打命门，再展开论证",
            ):
                events, _ = load_events(path)

            self.assertEqual(events[0].task_title, "第三章开头改成先打命门，再展开论证")

    def test_same_session_hint_collapses_title_changes_into_one_task(self) -> None:
        now = datetime.now(UTC)
        events = [
            {
                "event_id": "evt-1",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "sess-1",
                "task_title": "继续",
                "status": "doing",
                "progress_text": "Prompt submitted: 继续",
                "timestamp": now.isoformat().replace("+00:00", "Z"),
            },
            {
                "event_id": "evt-2",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "sess-1",
                "task_title": "第三章开头改成先打命门，再展开论证",
                "status": "doing",
                "progress_text": "Completed outline edit.",
                "timestamp": (now + timedelta(seconds=1)).isoformat().replace("+00:00", "Z"),
            },
        ]

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                "\n".join(json.dumps(item, ensure_ascii=False) for item in events) + "\n",
                encoding="utf-8",
            )
            loaded_events, _ = load_events(path)
            snapshot = reduce_events(loaded_events)

        self.assertEqual(snapshot["summary"]["total"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["running"][0]["task_title"], "第三章开头改成先打命门，再展开论证")

    def test_log_only_handoff_today_stays_in_ready_lane(self) -> None:
        now = datetime(2026, 4, 6, 8, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "claude-code",
                        "project_path": "/tmp/demo",
                        "session_hint": "log-handoff",
                        "task_title": "如果你愿意，我下一步可以继续把剩余检查项补完。",
                        "status": "done",
                        "progress_text": "Ready when you are.",
                        "source_kind": "claude-project-jsonl",
                        "timestamp": "2026-04-06T07:30:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["verify"], 0)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["ready"][0]["source_kind"], "claude-project-jsonl")

    def test_low_signal_derived_task_is_hidden(self) -> None:
        now = datetime(2026, 4, 6, 8, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "noise-1",
                        "task_title": "$design-shotgun",
                        "status": "doing",
                        "progress_text": "Prompt submitted: 1",
                        "source_kind": "codex-session-jsonl",
                        "timestamp": "2026-04-06T07:30:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["total"], 0)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 0)

    def test_derived_task_title_is_rescued_from_meaningful_progress(self) -> None:
        now = datetime(2026, 4, 6, 8, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "skill-1",
                        "task_title": "$office-hours",
                        "status": "doing",
                        "progress_text": "Prompt submitted: 我想制作一个微信小程序和 iOS App 的设计方案",
                        "source_kind": "codex-session-jsonl",
                        "timestamp": "2026-04-06T07:30:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 1)
        self.assertEqual(
            snapshot["workflow_lanes"]["ready"][0]["task_title"],
            "我想制作一个微信小程序和 iOS App 的设计方案",
        )

    def test_meaningful_progress_survives_weak_continue_prompt(self) -> None:
        now = datetime(2026, 4, 6, 8, 0, tzinfo=UTC)
        events = [
            {
                "event_id": "evt-1",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "carry-summary",
                "task_title": "Polish the settings page",
                "status": "done",
                "progress_text": "Implemented the settings page polish and prepared it for review.",
                "source_kind": "codex-session-jsonl",
                "timestamp": "2026-04-06T07:20:00Z",
            },
            {
                "event_id": "evt-2",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "carry-summary",
                "task_title": "Polish the settings page",
                "status": "doing",
                "progress_text": "Prompt submitted: 继续",
                "source_kind": "codex-session-jsonl",
                "timestamp": "2026-04-06T07:30:00Z",
            },
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                "\n".join(json.dumps(item, ensure_ascii=False) for item in events) + "\n",
                encoding="utf-8",
            )
            loaded_events, _ = load_events(path)
            snapshot = reduce_events(loaded_events, now=now)

        task = snapshot["workflow_lanes"]["ready"][0]
        self.assertEqual(task["progress_text"], "Implemented the settings page polish and prepared it for review.")

    def test_explicitly_completed_live_task_moves_to_done_lane(self) -> None:
        now = datetime(2026, 4, 6, 8, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                json.dumps(
                    {
                        "event_id": "evt-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "done-live",
                        "task_title": "发布说明已完成",
                        "status": "done",
                        "progress_text": "Finished and published.",
                        "source_kind": "hook",
                        "timestamp": "2026-04-06T07:45:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 1)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["verify"], 0)
        self.assertEqual(snapshot["workflow_lanes"]["done"][0]["display_lane"], "DONE")

    def test_empty_event_log_reports_no_tools_connected(self) -> None:
        snapshot = reduce_events([])
        self.assertEqual(snapshot["system_state"], "no_tools_connected")

    def test_only_explicit_errors_count_as_attention(self) -> None:
        now = datetime(2026, 4, 4, 10, 20, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "event_id": "evt-1",
                                "tool": "claude-code",
                                "project_path": "/tmp/demo",
                                "session_hint": "stale-1",
                                "task_title": "Long running task",
                                "status": "doing",
                                "progress_text": "Still running.",
                                "timestamp": "2026-04-04T10:00:00Z",
                            }
                        ),
                        json.dumps(
                            {
                                "event_id": "evt-2",
                                "tool": "claude-code",
                                "project_path": "/tmp/demo",
                                "session_hint": "blocked-1",
                                "task_title": "Blocked task",
                                "status": "blocked",
                                "progress_text": "Needs help.",
                                "timestamp": "2026-04-04T10:10:00Z",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)
            reasons = [task["attention_reason"] for task in snapshot["tasks"]["needs_attention"]]
            self.assertEqual(reasons, ["blocked"])
            self.assertEqual(snapshot["summary"]["attention_breakdown"], {"blocked": 1})
            self.assertEqual(len(snapshot["workflow_lanes"]["running"]), 0)
            self.assertEqual(len(snapshot["workflow_lanes"]["verify"]), 1)

    def test_reset_demo_state_restores_curated_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            events_path = Path(temp_dir) / "events.ndjson"
            snapshot_path = Path(temp_dir) / "snapshot.json"
            with mock.patch("scripts.reset_demo_state.EVENTS_PATH", events_path):
                with mock.patch("scripts.reset_demo_state.SNAPSHOT_PATH", snapshot_path):
                    summary = reset_demo_state()

            self.assertEqual(summary["needs_attention"], 1)
            self.assertEqual(summary["in_progress"], 3)
            self.assertEqual(summary["recently_done"], 0)
            lines = events_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), len(BASELINE_EVENTS))

    def test_load_lane_overrides_ignores_invalid_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "task_lane_overrides.json"
            path.write_text('{"bad": "shape"}', encoding="utf-8")
            self.assertEqual(load_lane_overrides(path), {})


if __name__ == "__main__":
    unittest.main()
