from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.decision_store import append_decision_request
from scripts.decision_store import append_decision_response
from scripts.decision_store import latest_responses_by_request_id
from scripts.decision_store import load_decision_requests
from scripts.decision_store import load_decision_responses


class DecisionStoreTests(unittest.TestCase):
    def test_append_and_load_decision_request(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "decision_requests.ndjson"
            append_decision_request(
                {
                    "request_id": "req-1",
                    "tool": "codex-cli",
                    "project_path": "/tmp/demo",
                    "task_title": "Choose route",
                    "question": "Which route should continue?",
                    "options": [
                        {"id": "a", "title": "Safe", "recommended": True},
                        {"id": "b", "title": "Fast"},
                    ],
                    "recommended_option_id": "a",
                    "timestamp": "2026-04-06T12:00:00Z",
                },
                path=path,
            )
            requests, errors = load_decision_requests(path)

        self.assertEqual(errors, [])
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].request_id, "req-1")
        self.assertEqual(requests[0].task_key, "codex-cli::/tmp/demo::choose-route")

    def test_latest_responses_by_request_id_prefers_newest_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "decision_responses.ndjson"
            append_decision_response(
                {
                    "request_id": "req-1",
                    "task_key": "task-1",
                    "selected_option_id": "a",
                    "selected_title": "Safe",
                    "timestamp": "2026-04-06T12:00:00Z",
                },
                path=path,
            )
            append_decision_response(
                {
                    "request_id": "req-1",
                    "task_key": "task-1",
                    "selected_option_id": "b",
                    "selected_title": "Fast",
                    "timestamp": "2026-04-06T12:05:00Z",
                },
                path=path,
            )
            responses, errors = load_decision_responses(path)

        self.assertEqual(errors, [])
        latest = latest_responses_by_request_id(responses)
        self.assertEqual(latest["req-1"].selected_option_id, "b")
        self.assertEqual(latest["req-1"].selected_title, "Fast")


if __name__ == "__main__":
    unittest.main()
