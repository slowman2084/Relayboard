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
from scripts.decision_store import DecisionOption
from scripts.decision_store import DecisionRequest
from scripts.decision_store import DecisionResponse
from scripts.human_todo import HumanTodo
from scripts.reset_demo_state import BASELINE_EVENTS
from scripts.reset_demo_state import reset_demo_state


class SnapshotTests(unittest.TestCase):
    def test_human_todo_task_enters_ready_lane(self) -> None:
        now = datetime(2026, 4, 9, 12, 0, tzinfo=UTC)
        human_task = HumanTodo(
            line_number=3,
            title="整理白板任务模型",
            raw_status="doing",
            project_path="/tmp/demo",
            group_label="我的工作",
            timestamp=now - timedelta(hours=1),
            source_path="/tmp/工作日志.todo",
            progress_text="人工任务 · 我的工作 · 进展 35%",
            progress_percent=35,
        )

        snapshot = reduce_events([], now=now, human_todos=[human_task])

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 0)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 1)
        task = snapshot["workflow_lanes"]["ready"][0]
        self.assertEqual(task["tool"], "human")
        self.assertEqual(task["owner_type"], "human")
        self.assertEqual(task["source_kind"], "human_todo_file")

    def test_human_and_ai_tasks_link_by_project(self) -> None:
        now = datetime(2026, 4, 9, 12, 0, tzinfo=UTC)
        events = [
            mock.Mock(
                task_key="ai::demo",
                event_id="evt-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                task_title="优化白板快照",
                canonical_status="TODO",
                raw_status="ready",
                progress_text="Ready to continue.",
                timestamp=now - timedelta(minutes=20),
            )
        ]
        human_task = HumanTodo(
            line_number=8,
            title="确认白板产品方向",
            raw_status="ready",
            project_path="/tmp/demo",
            group_label="我的工作",
            timestamp=now - timedelta(minutes=10),
            source_path="/tmp/工作日志.todo",
            progress_text="人工任务 · 我的工作",
            progress_percent=None,
        )

        snapshot = reduce_events(events, now=now, human_todos=[human_task])
        ready_tasks = snapshot["workflow_lanes"]["ready"]
        by_tool = {task["tool"]: task for task in ready_tasks}

        self.assertEqual(by_tool["human"]["collaboration_kind"], "shared")
        self.assertEqual(by_tool["human"]["linked_ai_count"], 1)
        self.assertEqual(by_tool["codex-cli"]["collaboration_kind"], "shared")
        self.assertEqual(by_tool["codex-cli"]["linked_human_count"], 1)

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
            snapshot = reduce_events(events)
            self.assertEqual(len(snapshot["tasks"]["needs_attention"]), 1)
            self.assertEqual(snapshot["tasks"]["needs_attention"][0]["attention_reason"], "blocked")

    def test_stale_doing_task_stays_in_running_lane(self) -> None:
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
            snapshot = reduce_events(events)
            task = snapshot["workflow_lanes"]["running"][0]
            self.assertEqual(task["display_lane"], "RUNNING")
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

    def test_stopped_task_within_thirty_days_stays_in_ready_lane(self) -> None:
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
                        "timestamp": (now - timedelta(days=10)).isoformat().replace("+00:00", "Z"),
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

    def test_weak_resume_prompt_after_done_does_not_reopen_task(self) -> None:
        now = datetime(2026, 4, 7, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "event_id": "evt-1",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "resume-weak",
                                "task_title": "整理设计简报",
                                "status": "done",
                                "progress_text": "Session ended.",
                                "timestamp": (now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
                            }
                        ),
                        json.dumps(
                            {
                                "event_id": "evt-2",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "resume-weak",
                                "task_title": "整理设计简报",
                                "status": "doing",
                                "progress_text": "Prompt submitted: 继续",
                                "timestamp": (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 0)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["ready"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["ready"][0]["canonical_status"], "DONE")

    def test_real_activity_after_weak_resume_prompt_reopens_task(self) -> None:
        now = datetime(2026, 4, 7, 12, 0, tzinfo=UTC)
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "events.ndjson"
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "event_id": "evt-1",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "resume-real",
                                "task_title": "整理设计简报",
                                "status": "done",
                                "progress_text": "Session ended.",
                                "timestamp": (now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
                            }
                        ),
                        json.dumps(
                            {
                                "event_id": "evt-2",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "resume-real",
                                "task_title": "整理设计简报",
                                "status": "doing",
                                "progress_text": "Prompt submitted: 继续",
                                "timestamp": (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
                            }
                        ),
                        json.dumps(
                            {
                                "event_id": "evt-3",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "resume-real",
                                "task_title": "整理设计简报",
                                "status": "doing",
                                "progress_text": "Running rg --files.",
                                "timestamp": (now - timedelta(minutes=50)).isoformat().replace("+00:00", "Z"),
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            events, _ = load_events(path)
            snapshot = reduce_events(events, now=now)

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["running"][0]["progress_text"], "Running rg --files.")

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

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 1)
        self.assertEqual(snapshot["summary"]["workflow_counts"]["done"], 0)

    def test_recent_stopped_task_without_completion_signal_maps_to_ready_lane(self) -> None:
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
            task = snapshot["workflow_lanes"]["ready"][0]
            self.assertEqual(task["display_lane"], "READY")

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

    def test_empty_event_log_reports_no_tools_connected(self) -> None:
        snapshot = reduce_events([])
        self.assertEqual(snapshot["system_state"], "no_tools_connected")

    def test_only_explicit_errors_count_as_attention(self) -> None:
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
            snapshot = reduce_events(events)
            reasons = [task["attention_reason"] for task in snapshot["tasks"]["needs_attention"]]
            self.assertEqual(reasons, ["blocked"])
            self.assertEqual(snapshot["summary"]["attention_breakdown"], {"blocked": 1})
            self.assertEqual(len(snapshot["workflow_lanes"]["running"]), 1)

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

    def test_pending_decision_attaches_to_existing_task_and_moves_it_to_verify(self) -> None:
        now = datetime(2026, 4, 6, 12, 0, tzinfo=UTC)
        events = [
            mock.Mock(
                event_id="evt-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="story-1",
                task_title="Choose chapter direction",
                raw_status="done",
                canonical_status="DONE",
                progress_text="Session ended.",
                timestamp=datetime(2026, 4, 6, 11, 40, tzinfo=UTC),
                task_key="codex-cli::/tmp/demo::story-1",
            )
        ]
        requests = [
            DecisionRequest(
                request_id="req-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="story-1",
                task_title="Choose chapter direction",
                question="Which direction should chapter 4 take?",
                options=[
                    DecisionOption("a", "Keep the current arc", "", "", True),
                    DecisionOption("b", "Switch to the rival POV", "", "", False),
                ],
                recommended_option_id="a",
                blocking_mode="soft",
                timestamp=datetime(2026, 4, 6, 11, 50, tzinfo=UTC),
            )
        ]

        snapshot = reduce_events(events, now=now, decision_requests=requests)

        self.assertEqual(snapshot["summary"]["decision_counts"]["pending"], 1)
        task = snapshot["workflow_lanes"]["verify"][0]
        self.assertEqual(task["decision_state"], "pending")
        self.assertEqual(task["pending_decision"]["request_id"], "req-1")
        self.assertEqual(task["display_lane"], "VERIFY")

    def test_unmatched_pending_decision_creates_synthetic_verify_task(self) -> None:
        now = datetime(2026, 4, 6, 12, 0, tzinfo=UTC)
        requests = [
            DecisionRequest(
                request_id="req-2",
                tool="claude-code",
                project_path="/tmp/demo",
                session_hint="",
                task_title="Pick the next experiment",
                question="Which experiment should we run next?",
                options=[
                    DecisionOption("a", "Fast prototype", "", "", False),
                    DecisionOption("b", "Careful audit", "", "", True),
                ],
                recommended_option_id="b",
                blocking_mode="soft",
                timestamp=datetime(2026, 4, 6, 11, 55, tzinfo=UTC),
            )
        ]

        snapshot = reduce_events([], now=now, decision_requests=requests)

        self.assertEqual(snapshot["system_state"], "ready")
        self.assertEqual(snapshot["summary"]["workflow_counts"]["verify"], 1)
        task = snapshot["workflow_lanes"]["verify"][0]
        self.assertEqual(task["source_kind"], "decision_request")
        self.assertEqual(task["decision_state"], "pending")
        self.assertEqual(task["progress_text"], "Which experiment should we run next?")

    def test_resolved_decision_moves_task_to_ready_when_no_fresher_runtime_event_exists(self) -> None:
        now = datetime(2026, 4, 6, 12, 0, tzinfo=UTC)
        events = [
            mock.Mock(
                event_id="evt-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-1",
                task_title="Resume migration plan",
                raw_status="done",
                canonical_status="DONE",
                progress_text="Session ended.",
                timestamp=datetime(2026, 4, 6, 11, 20, tzinfo=UTC),
                task_key="codex-cli::/tmp/demo::resume-1",
            )
        ]
        requests = [
            DecisionRequest(
                request_id="req-3",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-1",
                task_title="Resume migration plan",
                question="Which migration strategy should we continue with?",
                options=[
                    DecisionOption("safe", "Safe incremental", "", "", True),
                    DecisionOption("fast", "Fast rewrite", "", "", False),
                ],
                recommended_option_id="safe",
                blocking_mode="soft",
                timestamp=datetime(2026, 4, 6, 11, 30, tzinfo=UTC),
            )
        ]
        responses = [
            DecisionResponse(
                request_id="req-3",
                task_key="codex-cli::/tmp/demo::resume-1",
                selected_option_id="safe",
                selected_title="Safe incremental",
                timestamp=datetime(2026, 4, 6, 11, 35, tzinfo=UTC),
                source="relayboard-ui",
            )
        ]

        snapshot = reduce_events(
            events,
            now=now,
            decision_requests=requests,
            decision_responses=responses,
        )

        self.assertEqual(snapshot["summary"]["decision_counts"]["pending"], 0)
        task = snapshot["workflow_lanes"]["ready"][0]
        self.assertEqual(task["decision_state"], "resolved")
        self.assertEqual(task["resolved_decision"]["selected_title"], "Safe incremental")

    def test_fresher_runtime_event_beats_resolved_decision(self) -> None:
        now = datetime(2026, 4, 6, 12, 0, tzinfo=UTC)
        events = [
            mock.Mock(
                event_id="evt-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-2",
                task_title="Continue the refactor",
                raw_status="doing",
                canonical_status="DOING",
                progress_text="Running tests now.",
                timestamp=datetime(2026, 4, 6, 11, 50, tzinfo=UTC),
                task_key="codex-cli::/tmp/demo::resume-2",
            )
        ]
        requests = [
            DecisionRequest(
                request_id="req-4",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-2",
                task_title="Continue the refactor",
                question="Which branch of the refactor should continue?",
                options=[
                    DecisionOption("a", "Keep refactoring", "", "", True),
                    DecisionOption("b", "Stop and document", "", "", False),
                ],
                recommended_option_id="a",
                blocking_mode="soft",
                timestamp=datetime(2026, 4, 6, 11, 30, tzinfo=UTC),
            )
        ]
        responses = [
            DecisionResponse(
                request_id="req-4",
                task_key="codex-cli::/tmp/demo::resume-2",
                selected_option_id="a",
                selected_title="Keep refactoring",
                timestamp=datetime(2026, 4, 6, 11, 40, tzinfo=UTC),
                source="relayboard-ui",
            )
        ]

        snapshot = reduce_events(
            events,
            now=now,
            decision_requests=requests,
            decision_responses=responses,
        )

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 1)
        self.assertEqual(snapshot["summary"]["decision_counts"]["resolved_today"], 0)
        self.assertEqual(snapshot["workflow_lanes"]["running"][0]["decision_state"], "none")

    def test_fresher_runtime_event_beats_pending_decision(self) -> None:
        now = datetime(2026, 4, 6, 12, 0, tzinfo=UTC)
        events = [
            mock.Mock(
                event_id="evt-1",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-3",
                task_title="Continue the chapter polish",
                raw_status="doing",
                canonical_status="DOING",
                progress_text="Actively revising the opener.",
                timestamp=datetime(2026, 4, 6, 11, 50, tzinfo=UTC),
                task_key="codex-cli::/tmp/demo::resume-3",
            )
        ]
        requests = [
            DecisionRequest(
                request_id="req-5",
                tool="codex-cli",
                project_path="/tmp/demo",
                session_hint="resume-3",
                task_title="Continue the chapter polish",
                question="Which branch should continue?",
                options=[
                    DecisionOption("a", "Keep polishing", "", "", True),
                    DecisionOption("b", "Stop and ask review", "", "", False),
                ],
                recommended_option_id="a",
                blocking_mode="soft",
                timestamp=datetime(2026, 4, 6, 11, 30, tzinfo=UTC),
            )
        ]

        snapshot = reduce_events(
            events,
            now=now,
            decision_requests=requests,
        )

        self.assertEqual(snapshot["summary"]["workflow_counts"]["running"], 1)
        self.assertEqual(snapshot["summary"]["decision_counts"]["pending"], 0)
        self.assertEqual(snapshot["workflow_lanes"]["running"][0]["decision_state"], "none")

    def test_reset_demo_state_clears_decision_logs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            events_path = Path(temp_dir) / "events.ndjson"
            snapshot_path = Path(temp_dir) / "snapshot.json"
            requests_path = Path(temp_dir) / "decision_requests.ndjson"
            responses_path = Path(temp_dir) / "decision_responses.ndjson"
            requests_path.write_text('{"hello":"world"}\n', encoding="utf-8")
            responses_path.write_text('{"hello":"world"}\n', encoding="utf-8")
            with mock.patch("scripts.reset_demo_state.EVENTS_PATH", events_path):
                with mock.patch("scripts.reset_demo_state.SNAPSHOT_PATH", snapshot_path):
                    with mock.patch("scripts.reset_demo_state.DECISION_REQUESTS_PATH", requests_path):
                        with mock.patch("scripts.reset_demo_state.DECISION_RESPONSES_PATH", responses_path):
                            reset_demo_state()

            self.assertFalse(requests_path.exists())
            self.assertFalse(responses_path.exists())


if __name__ == "__main__":
    unittest.main()
