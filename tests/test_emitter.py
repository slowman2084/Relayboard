from __future__ import annotations

import json
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

from scripts import emit_event
from scripts import hook_event_async
from scripts import hook_event_bridge
from scripts import print_shell_setup
from scripts import run_with_event


class EmitterTests(unittest.TestCase):
    def test_append_event_writes_single_ndjson_line(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            events_path = Path(temp_dir) / "events.ndjson"
            with mock.patch.object(emit_event, "DATA_DIR", Path(temp_dir)):
                with mock.patch.object(emit_event, "EVENTS_PATH", events_path):
                    event = emit_event.append_event(
                        {
                            "event_id": "evt-test",
                            "tool": "codex-cli",
                            "project_path": "/tmp/demo",
                            "session_hint": "demo",
                            "task_title": "Emit event",
                            "status": "doing",
                            "progress_text": "Testing append behavior.",
                            "timestamp": "2026-04-04T10:00:00Z",
                        }
                    )
                    lines = events_path.read_text(encoding="utf-8").splitlines()
                    self.assertEqual(len(lines), 1)
                    self.assertEqual(json.loads(lines[0])["event_id"], "evt-test")
                    self.assertEqual(event["tool"], "codex-cli")

    def test_run_with_event_emits_doing_then_done(self) -> None:
        emitted_events: list[dict[str, str]] = []
        runtime_calls: list[tuple[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        class FakeProcess:
            pid = 4321

            def wait(self) -> int:
                return 0

        with mock.patch.object(run_with_event, "append_event", side_effect=fake_append):
            with mock.patch.object(run_with_event, "upsert_runtime_session", side_effect=lambda *args, **kwargs: runtime_calls.append(("upsert", args[0]))):
                with mock.patch.object(run_with_event, "remove_runtime_session", side_effect=lambda *args, **kwargs: runtime_calls.append(("remove", args[0]))):
                    with mock.patch("subprocess.Popen", return_value=FakeProcess()):
                        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)):
                            with mock.patch(
                                "sys.argv",
                                [
                                    "run_with_event.py",
                                    "--tool",
                                    "codex-cli",
                                    "--task-title",
                                    "Wrapped task",
                                    "--project-path",
                                    "/tmp/demo",
                                    "--session-hint",
                                    "wrap-demo",
                                    "--",
                                    "echo",
                                    "hello",
                                ],
                            ):
                                exit_code = run_with_event.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual([event["status"] for event in emitted_events], ["doing", "done"])
        self.assertTrue(all(event["session_hint"] == "wrap-demo" for event in emitted_events))
        self.assertEqual(runtime_calls, [("upsert", "wrap-demo"), ("remove", "wrap-demo")])

    def test_run_with_event_emits_failed_on_nonzero_exit(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        class FakeProcess:
            pid = 4321

            def wait(self) -> int:
                return 7

        with mock.patch.object(run_with_event, "append_event", side_effect=fake_append):
            with mock.patch.object(run_with_event, "upsert_runtime_session"):
                with mock.patch.object(run_with_event, "remove_runtime_session"):
                    with mock.patch("subprocess.Popen", return_value=FakeProcess()):
                        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)):
                            with mock.patch(
                                "sys.argv",
                                [
                                    "run_with_event.py",
                                    "--tool",
                                    "codex-cli",
                                    "--task-title",
                                    "Wrapped task",
                                    "--project-path",
                                    "/tmp/demo",
                                    "--session-hint",
                                    "wrap-demo",
                                    "--failure-text",
                                    "Command failed hard.",
                                    "--",
                                    "false",
                                ],
                            ):
                                exit_code = run_with_event.main()

        self.assertEqual(exit_code, 7)
        self.assertEqual([event["status"] for event in emitted_events], ["doing", "failed"])
        self.assertEqual(emitted_events[-1]["progress_text"], "Command failed hard.")

    def test_run_with_event_refreshes_snapshot_by_default(self) -> None:
        class FakeProcess:
            pid = 4321

            def wait(self) -> int:
                return 0

        with mock.patch.object(run_with_event, "append_event"):
            with mock.patch.object(run_with_event, "upsert_runtime_session"):
                with mock.patch.object(run_with_event, "remove_runtime_session"):
                    with mock.patch("subprocess.Popen", return_value=FakeProcess()):
                        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as run:
                            with mock.patch(
                                "sys.argv",
                                [
                                    "run_with_event.py",
                                    "--tool",
                                    "codex-cli",
                                    "--task-title",
                                    "Wrapped task",
                                    "--project-path",
                                    "/tmp/demo",
                                    "--",
                                    "echo",
                                    "hello",
                                ],
                            ):
                                run_with_event.main()

        self.assertEqual(run.call_count, 1)

    def test_run_with_event_can_skip_snapshot_refresh(self) -> None:
        class FakeProcess:
            pid = 4321

            def wait(self) -> int:
                return 0

        with mock.patch.object(run_with_event, "append_event"):
            with mock.patch.object(run_with_event, "upsert_runtime_session"):
                with mock.patch.object(run_with_event, "remove_runtime_session"):
                    with mock.patch("subprocess.Popen", return_value=FakeProcess()):
                        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as run:
                            with mock.patch(
                                "sys.argv",
                                [
                                    "run_with_event.py",
                                    "--tool",
                                    "codex-cli",
                                    "--task-title",
                                    "Wrapped task",
                                    "--skip-snapshot-refresh",
                                    "--",
                                    "echo",
                                    "hello",
                                ],
                            ):
                                run_with_event.main()

        self.assertEqual(run.call_count, 0)

    def test_snapshot_refresh_failure_does_not_override_wrapped_exit_code(self) -> None:
        class FakeProcess:
            pid = 4321

            def wait(self) -> int:
                return 0

        with mock.patch.object(run_with_event, "append_event"):
            with mock.patch.object(run_with_event, "upsert_runtime_session"):
                with mock.patch.object(run_with_event, "remove_runtime_session"):
                    with mock.patch("subprocess.Popen", return_value=FakeProcess()):
                        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=9)):
                            with mock.patch(
                                "sys.argv",
                                [
                                    "run_with_event.py",
                                    "--tool",
                                    "codex-cli",
                                    "--task-title",
                                    "Wrapped task",
                                    "--",
                                    "echo",
                                    "hello",
                                ],
                            ):
                                exit_code = run_with_event.main()

        self.assertEqual(exit_code, 0)

    def test_run_with_event_requires_wrapped_command(self) -> None:
        with mock.patch(
            "sys.argv",
            [
                "run_with_event.py",
                "--tool",
                "codex-cli",
                "--task-title",
                "Wrapped task",
            ],
        ):
            with self.assertRaises(SystemExit) as context:
                run_with_event.main()
        self.assertIn("No wrapped command provided", str(context.exception))

    def test_print_shell_setup_outputs_source_line(self) -> None:
        with mock.patch("sys.argv", ["print_shell_setup.py", "--shell", "zsh"]):
            with mock.patch("builtins.print") as print_mock:
                exit_code = print_shell_setup.main()
        self.assertEqual(exit_code, 0)
        printed = "\n".join(call.args[0] for call in print_mock.call_args_list if call.args)
        self.assertIn('source "', printed)
        self.assertIn("agents-whiteboard.zsh", printed)

    def test_hook_event_async_spawns_bridge_with_forwarded_payload(self) -> None:
        spawned: dict[str, object] = {}

        class FakeProcess:
            def __init__(self) -> None:
                self.stdin = mock.Mock()

            def communicate(self, payload: str, timeout: float | None = None) -> tuple[str, str]:
                spawned["payload"] = payload
                spawned["timeout"] = timeout
                return ("", "")

        def fake_popen(command: list[str], **kwargs: object) -> FakeProcess:
            spawned["command"] = command
            spawned["kwargs"] = kwargs
            return FakeProcess()

        stdin = mock.Mock()
        stdin.isatty.return_value = False
        stdin.read.return_value = '{"hook_event_name":"PreToolUse"}'

        with mock.patch.object(hook_event_async.subprocess, "Popen", side_effect=fake_popen):
            with mock.patch.object(hook_event_async.sys, "stdin", stdin):
                with mock.patch(
                    "sys.argv",
                    [
                        "hook_event_async.py",
                        "--tool",
                        "codex-cli",
                        "--event-name",
                        "PreToolUse",
                        "--project-path",
                        "/tmp/demo",
                    ],
                ):
                    exit_code = hook_event_async.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            spawned["command"],
            [
                hook_event_async.sys.executable,
                str(hook_event_async.HOOK_BRIDGE_PATH),
                "--tool",
                "codex-cli",
                "--project-path",
                "/tmp/demo",
                "--event-name",
                "PreToolUse",
            ],
        )
        self.assertEqual(spawned["payload"], '{"hook_event_name":"PreToolUse"}')
        self.assertEqual(spawned["timeout"], 0.2)

    def test_hook_event_async_tolerates_detached_bridge_timeout(self) -> None:
        class FakeProcess:
            def __init__(self) -> None:
                self.stdin = mock.Mock()

            def communicate(self, payload: str, timeout: float | None = None) -> tuple[str, str]:
                raise hook_event_async.subprocess.TimeoutExpired("bridge", timeout)

        stdin = mock.Mock()
        stdin.isatty.return_value = False
        stdin.read.return_value = "{}"

        with mock.patch.object(hook_event_async.subprocess, "Popen", return_value=FakeProcess()):
            with mock.patch.object(hook_event_async.sys, "stdin", stdin):
                with mock.patch("sys.argv", ["hook_event_async.py", "--tool", "claude-code"]):
                    exit_code = hook_event_async.main()

        self.assertEqual(exit_code, 0)

    def test_hook_bridge_emits_prompt_submission_event(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        payload = {
            "session_id": "sess-1",
            "cwd": "/tmp/demo",
            "hook_event_name": "UserPromptSubmit",
            "prompt": "Refactor the hook adapter for better lifecycle capture",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "hook_sessions.json"
            with mock.patch.object(hook_event_bridge, "STATE_PATH", state_path):
                with mock.patch.object(hook_event_bridge, "append_event", side_effect=fake_append):
                    with mock.patch.object(hook_event_bridge, "refresh_snapshot", return_value=0):
                        with mock.patch("sys.argv", ["hook_event_bridge.py", "--tool", "codex-cli"]):
                            with mock.patch("sys.stdin", StringIO(json.dumps(payload))):
                                exit_code = hook_event_bridge.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(emitted_events), 1)
        self.assertEqual(emitted_events[0]["status"], "doing")
        self.assertEqual(emitted_events[0]["session_hint"], "sess-1")
        self.assertIn("Refactor the hook adapter", emitted_events[0]["task_title"])

    def test_hook_bridge_emits_done_and_clears_state_on_stop(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        payload = {
            "session_id": "sess-1",
            "cwd": "/tmp/demo",
            "hook_event_name": "Stop",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "hook_sessions.json"
            state_path.write_text(
                json.dumps({"sess-1": {"task_title": "Existing task", "project_path": "/tmp/demo"}}),
                encoding="utf-8",
            )
            with mock.patch.object(hook_event_bridge, "STATE_PATH", state_path):
                with mock.patch.object(hook_event_bridge, "append_event", side_effect=fake_append):
                    with mock.patch.object(hook_event_bridge, "refresh_snapshot", return_value=0):
                        with mock.patch("sys.argv", ["hook_event_bridge.py", "--tool", "claude-code"]):
                            with mock.patch("sys.stdin", StringIO(json.dumps(payload))):
                                exit_code = hook_event_bridge.main()

            remaining_state = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertEqual(exit_code, 0)
        self.assertEqual(emitted_events[0]["status"], "done")
        self.assertEqual(emitted_events[0]["task_title"], "Existing task")
        self.assertEqual(remaining_state, {})

    def test_hook_bridge_uses_transcript_title_for_weak_continue_prompt(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        payload = {
            "session_id": "sess-continue",
            "cwd": "/tmp/demo",
            "hook_event_name": "UserPromptSubmit",
            "prompt": "继续",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "hook_sessions.json"
            with mock.patch.object(hook_event_bridge, "STATE_PATH", state_path):
                with mock.patch.object(
                    hook_event_bridge,
                    "codex_transcript_task_title",
                    return_value="第三章开头改成先打命门，再展开论证",
                ):
                    with mock.patch.object(hook_event_bridge, "append_event", side_effect=fake_append):
                        with mock.patch.object(hook_event_bridge, "refresh_snapshot", return_value=0):
                            with mock.patch("sys.argv", ["hook_event_bridge.py", "--tool", "codex-cli"]):
                                with mock.patch("sys.stdin", StringIO(json.dumps(payload))):
                                    exit_code = hook_event_bridge.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(len(emitted_events), 1)
        self.assertEqual(emitted_events[0]["status"], "doing")
        self.assertIn("第三章开头", emitted_events[0]["task_title"])

    def test_hook_bridge_marks_failed_tool_response(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        payload = {
            "session_id": "sess-2",
            "cwd": "/tmp/demo",
            "hook_event_name": "PostToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "pytest"},
            "tool_response": {"exit_code": 1},
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "hook_sessions.json"
            state_path.write_text(
                json.dumps({"sess-2": {"task_title": "Run tests", "project_path": "/tmp/demo"}}),
                encoding="utf-8",
            )
            with mock.patch.object(hook_event_bridge, "STATE_PATH", state_path):
                with mock.patch.object(hook_event_bridge, "append_event", side_effect=fake_append):
                    with mock.patch.object(hook_event_bridge, "refresh_snapshot", return_value=0):
                        with mock.patch("sys.argv", ["hook_event_bridge.py", "--tool", "codex-cli"]):
                            with mock.patch("sys.stdin", StringIO(json.dumps(payload))):
                                exit_code = hook_event_bridge.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(emitted_events[0]["status"], "failed")
        self.assertIn("failed", emitted_events[0]["progress_text"].lower())

    def test_hook_bridge_marks_codebuddy_post_tool_use_failure_even_without_stop(self) -> None:
        emitted_events: list[dict[str, str]] = []

        def fake_append(payload: dict[str, str]) -> dict[str, str]:
            emitted_events.append(payload)
            return payload

        payload = {
            "session_id": "sess-codebuddy-cli",
            "cwd": "/tmp/demo",
            "hook_event_name": "PostToolUseFailure",
            "tool_name": "Bash",
            "tool_input": {"command": "pytest"},
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "hook_sessions.json"
            state_path.write_text(
                json.dumps({"sess-codebuddy-cli": {"task_title": "Run tests", "project_path": "/tmp/demo"}}),
                encoding="utf-8",
            )
            with mock.patch.object(hook_event_bridge, "STATE_PATH", state_path):
                with mock.patch.object(hook_event_bridge, "append_event", side_effect=fake_append):
                    with mock.patch.object(hook_event_bridge, "refresh_snapshot", return_value=0):
                        with mock.patch("sys.argv", ["hook_event_bridge.py", "--tool", "codebuddy-cli"]):
                            with mock.patch("sys.stdin", StringIO(json.dumps(payload))):
                                exit_code = hook_event_bridge.main()

        self.assertEqual(exit_code, 0)
        self.assertEqual(emitted_events[0]["status"], "failed")
        self.assertIn("failed", emitted_events[0]["progress_text"].lower())

    def test_codex_transcript_task_title_reads_recent_strong_message(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sessions_dir = Path(temp_dir) / "sessions" / "2026" / "04" / "05"
            sessions_dir.mkdir(parents=True)
            transcript = sessions_dir / "rollout-2026-04-05T12-34-58-sess-transcript.jsonl"
            transcript.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "event_msg",
                                "payload": {"type": "user_message", "message": "继续"},
                            },
                            ensure_ascii=False,
                        ),
                        json.dumps(
                            {
                                "type": "event_msg",
                                "payload": {
                                    "type": "agent_message",
                                    "message": "我已经继续改了第三章开头，重点是把第一屏从解释压缩是什么改成先刺破错觉。",
                                },
                            },
                            ensure_ascii=False,
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(hook_event_bridge, "CODEX_SESSIONS_DIR", Path(temp_dir) / "sessions"):
                title = hook_event_bridge.codex_transcript_task_title("sess-transcript")

        self.assertIsNotNone(title)
        self.assertIn("第三章开头", title or "")


if __name__ == "__main__":
    unittest.main()
