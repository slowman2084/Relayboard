from __future__ import annotations

import json
import unittest
from io import StringIO
from unittest import mock

from scripts import codebuddy_soft_block


class CodeBuddySoftBlockTests(unittest.TestCase):
    def test_request_writes_decision_request_and_refreshes_snapshot(self) -> None:
        with mock.patch("scripts.decision_adapter_cli.append_decision_request") as append_request:
            append_request.return_value = {
                "request_id": "req-1",
                "task_title": "Choose route",
                "question": "Which route should continue?",
                "options": [{"id": "option-1", "title": "Safe", "recommended": True}],
                "recommended_option_id": "option-1",
            }
            with mock.patch("scripts.decision_adapter_cli.refresh_snapshot", return_value=0):
                with mock.patch(
                    "sys.argv",
                    [
                        "codebuddy_soft_block.py",
                        "request",
                        "--project-path",
                        "/tmp/demo",
                        "--task-title",
                        "Choose route",
                        "--question",
                        "Which route should continue?",
                        "--option",
                        "Safe",
                        "--option",
                        "Fast",
                    ],
                ):
                    stdout = StringIO()
                    with mock.patch("sys.stdout", stdout):
                        exit_code = codebuddy_soft_block.main()

        self.assertEqual(exit_code, 0)
        append_request.assert_called_once()
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["request_id"], "req-1")
        self.assertEqual(payload["relayboard_status"], "waiting_for_human_choice")

    def test_read_returns_exit_2_when_response_missing(self) -> None:
        with mock.patch("scripts.decision_adapter_cli.latest_request_and_response", return_value=(None, None)):
            with mock.patch("sys.argv", ["codebuddy_soft_block.py", "read", "--request-id", "req-1"]):
                exit_code = codebuddy_soft_block.main()
        self.assertEqual(exit_code, 2)

    def test_resume_text_prints_compact_continue_instruction(self) -> None:
        request = mock.Mock(question="Which route should continue?")
        response = mock.Mock(selected_title="Safe incremental", selected_option_id="option-1")
        with mock.patch(
            "scripts.decision_adapter_cli.latest_request_and_response",
            return_value=(request, response),
        ):
            with mock.patch("sys.argv", ["codebuddy_soft_block.py", "resume-text", "--request-id", "req-1"]):
                stdout = StringIO()
                with mock.patch("sys.stdout", stdout):
                    exit_code = codebuddy_soft_block.main()

        self.assertEqual(exit_code, 0)
        self.assertIn("Safe incremental", stdout.getvalue())
        self.assertIn("previous CodeBuddy task", stdout.getvalue())

    def test_status_reports_pending_when_only_request_exists(self) -> None:
        request = mock.Mock()
        with mock.patch(
            "scripts.decision_adapter_cli.latest_request_and_response",
            return_value=(request, None),
        ):
            with mock.patch("sys.argv", ["codebuddy_soft_block.py", "status", "--request-id", "req-2"]):
                stdout = StringIO()
                with mock.patch("sys.stdout", stdout):
                    exit_code = codebuddy_soft_block.main()

        self.assertEqual(exit_code, 0)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["state"], "pending")


if __name__ == "__main__":
    unittest.main()
