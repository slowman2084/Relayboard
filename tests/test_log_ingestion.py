from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.collect_log_events import append_derived_events
from scripts.collect_log_events import collect_log_events
from scripts.collect_log_events import derived_events_path
from scripts.generate_snapshot import load_event_paths
from scripts.generate_snapshot import reduce_events


class LogIngestionTests(unittest.TestCase):
    def build_env(self, root: Path) -> dict[str, str]:
        return {
            "AGENTS_WHITEBOARD_DATA_DIR": str(root / "data"),
            "CODEX_HOME": str(root / "codex-home"),
            "CLAUDE_HOME": str(root / "claude-home"),
            "CODEBUDDY_HOME": str(root / "codebuddy-home"),
            "CURSOR_LOGS_DIR": str(root / "cursor-logs"),
        }

    def read_derived_events(self) -> list[dict[str, object]]:
        path = derived_events_path()
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_codex_jsonl_transcript_emits_doing_then_done(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            session_path = (
                root
                / "codex-home"
                / "sessions"
                / "2026"
                / "04"
                / "06"
                / "rollout-2026-04-06T12-24-19-019d6108-c9d6-7b63-aa80-554b93d81f33.jsonl"
            )
            session_path.parent.mkdir(parents=True)
            session_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:24:19.183Z",
                                "type": "session_meta",
                                "payload": {
                                    "id": "019d6108-c9d6-7b63-aa80-554b93d81f33",
                                    "cwd": "/tmp/demo",
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:25:56.257Z",
                                "type": "turn_context",
                                "payload": {"cwd": "/tmp/demo"},
                            }
                        ),
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:26:00.000Z",
                                "type": "event_msg",
                                "payload": {
                                    "type": "user_message",
                                    "message": "Refactor the hook adapter for better lifecycle capture",
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:29:00.000Z",
                                "type": "event_msg",
                                "payload": {
                                    "type": "task_complete",
                                    "last_agent_message": "Finished the refactor and it is ready for review.",
                                },
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                summary = collect_log_events()
                events = self.read_derived_events()

        self.assertEqual(summary["events_written"], 2)
        self.assertEqual([event["status"] for event in events], ["doing", "done"])
        self.assertTrue(all(event["tool"] == "codex-cli" for event in events))
        self.assertEqual(events[0]["task_title"], "Refactor the hook adapter for better lifecycle capture")

    def test_codex_skill_prefixed_prompt_uses_meaningful_title(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            session_path = (
                root
                / "codex-home"
                / "sessions"
                / "2026"
                / "04"
                / "06"
                / "rollout-2026-04-06T12-24-19-skill-title.jsonl"
            )
            session_path.parent.mkdir(parents=True)
            session_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:24:19.183Z",
                                "type": "session_meta",
                                "payload": {
                                    "id": "skill-title",
                                    "cwd": "/tmp/demo",
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "timestamp": "2026-04-06T04:26:00.000Z",
                                "type": "event_msg",
                                "payload": {
                                    "type": "user_message",
                                    "message": "[$office-hours](/tmp/skill.md) 我想制作一个微信小程序和 iOS App 的设计方案",
                                },
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                collect_log_events()
                events = self.read_derived_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["task_title"], "我想制作一个微信小程序和 iOS App 的设计方案")

    def test_claude_project_log_emits_failed_event_from_api_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            session_path = root / "claude-home" / "projects" / "demo" / "session.jsonl"
            session_path.parent.mkdir(parents=True)
            session_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "user",
                                "sessionId": "sess-claude",
                                "cwd": "/tmp/claude",
                                "timestamp": "2026-04-06T04:00:00.000Z",
                                "message": {"role": "user", "content": "Please review the deployment checklist"},
                            }
                        ),
                        json.dumps(
                            {
                                "type": "system",
                                "subtype": "api_error",
                                "sessionId": "sess-claude",
                                "cwd": "/tmp/claude",
                                "timestamp": "2026-04-06T04:00:01.000Z",
                                "error": {"error": {"message": "Model access denied"}},
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                collect_log_events()
                events = self.read_derived_events()

        self.assertEqual([event["status"] for event in events], ["doing", "failed"])
        self.assertEqual(events[-1]["task_title"], "Please review the deployment checklist")
        self.assertIn("Model access denied", str(events[-1]["progress_text"]))

    def test_codebuddy_project_log_emits_tool_progress_and_done(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            session_path = root / "codebuddy-home" / "projects" / "demo" / "session.jsonl"
            session_path.parent.mkdir(parents=True)
            session_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "id": "msg-user",
                                "timestamp": 1774354362917,
                                "type": "message",
                                "role": "user",
                                "content": [{"type": "input_text", "text": "Analyze the hourly log spikes"}],
                                "providerData": {"agent": "cli"},
                                "sessionId": "sess-codebuddy",
                                "cwd": "/tmp/codebuddy",
                            }
                        ),
                        json.dumps(
                            {
                                "id": "call-1",
                                "timestamp": 1774354369052,
                                "type": "function_call",
                                "name": "SearchLog",
                                "providerData": {"agent": "cli"},
                                "sessionId": "sess-codebuddy",
                                "cwd": "/tmp/codebuddy",
                            }
                        ),
                        json.dumps(
                            {
                                "id": "msg-assistant",
                                "timestamp": 1774354442039,
                                "type": "message",
                                "role": "assistant",
                                "status": "completed",
                                "content": [{"type": "output_text", "text": "I found the anomalous spike window."}],
                                "providerData": {"agent": "cli"},
                                "sessionId": "sess-codebuddy",
                                "cwd": "/tmp/codebuddy",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                collect_log_events()
                events = self.read_derived_events()

        self.assertEqual([event["status"] for event in events], ["doing", "doing", "done"])
        self.assertEqual(events[1]["tool"], "codebuddy-cli")
        self.assertEqual(events[1]["progress_text"], "Running SearchLog.")
        self.assertEqual(events[-1]["task_title"], "Analyze the hourly log spikes")

    def test_cursor_hooks_log_emits_failed_configuration_event(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            log_path = (
                root
                / "cursor-logs"
                / "20260405T170019"
                / "window7"
                / "output_20260405T170031"
                / "cursor.hooks.workspaceId-8340c42a6ff420ee47350f89931ac1c1.log"
            )
            log_path.parent.mkdir(parents=True)
            log_path.write_text(
                "\n".join(
                    [
                        "[2026-04-05T09:00:32.383Z] Project config path (demo): /tmp/demo/.cursor/hooks.json",
                        "[2026-04-05T09:04:56.467Z] ERROR: Failed to parse project hooks configuration",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                collect_log_events()
                events = self.read_derived_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["tool"], "cursor")
        self.assertEqual(events[0]["status"], "failed")
        self.assertEqual(events[0]["project_path"], "/tmp/demo")
        self.assertEqual(events[0]["task_title"], "Cursor hooks configuration")

    def test_log_collection_uses_cursors_to_avoid_duplicate_growth(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            session_path = root / "codebuddy-home" / "projects" / "demo" / "session.jsonl"
            session_path.parent.mkdir(parents=True)
            session_path.write_text(
                json.dumps(
                    {
                        "id": "msg-user",
                        "timestamp": 1774354362917,
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": "Check the rollout health"}],
                        "providerData": {"agent": "cli"},
                        "sessionId": "sess-codebuddy",
                        "cwd": "/tmp/codebuddy",
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.dict(os.environ, env, clear=False):
                first = collect_log_events()
                first_events = self.read_derived_events()
                second = collect_log_events()
                second_events = self.read_derived_events()

        self.assertEqual(first["events_written"], 1)
        self.assertEqual(second["events_written"], 0)
        self.assertEqual(len(first_events), len(second_events))

    def test_append_derived_events_skips_existing_event_ids(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            env = self.build_env(root)
            event = {
                "event_id": "drv-1",
                "tool": "codex-cli",
                "project_path": "/tmp/demo",
                "session_hint": "sess-1",
                "task_title": "Recovered task",
                "status": "doing",
                "progress_text": "Prompt submitted: recovered",
                "source_kind": "codex-session-jsonl",
                "timestamp": "2026-04-06T05:00:00Z",
            }
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertEqual(append_derived_events([event]), 1)
                self.assertEqual(append_derived_events([event]), 0)
                events = self.read_derived_events()

        self.assertEqual(len(events), 1)

    def test_load_event_paths_merges_direct_and_derived_without_missing_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            direct = root / "events.ndjson"
            derived = root / "derived_events.ndjson"
            derived.write_text(
                json.dumps(
                    {
                        "event_id": "drv-1",
                        "tool": "codex-cli",
                        "project_path": "/tmp/demo",
                        "session_hint": "sess-derived",
                        "task_title": "Recovered task from transcript",
                        "status": "doing",
                        "progress_text": "Prompt submitted: recovered",
                        "source_kind": "codebuddy-project-jsonl",
                        "timestamp": "2026-04-06T05:00:00Z",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events, errors = load_event_paths([direct, derived])
            snapshot = reduce_events(events)

        self.assertEqual(errors, [])
        self.assertEqual(snapshot["summary"]["total"], 1)
        self.assertEqual(snapshot["workflow_lanes"]["ready"][0]["task_title"], "Recovered task from transcript")


if __name__ == "__main__":
    unittest.main()
