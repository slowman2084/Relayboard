from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.serve import read_task_lane_overrides
from scripts.serve import refresh_hook_status_if_stale
from scripts.serve import refresh_snapshot_if_stale
from scripts.serve import resolve_data_dir
from scripts.serve import resolve_decision_responses_path
from scripts.serve import resolve_task_lane_overrides_path
from scripts.serve import save_decision_response
from scripts.serve import save_task_lane_override


class ServeTests(unittest.TestCase):
    def test_save_task_lane_override_writes_done_override(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "task_lane_overrides.json"
            overrides = save_task_lane_override(
                "task-1",
                "DONE",
                updated_at="2026-04-05T12:00:00Z",
                path=path,
            )
            self.assertEqual(overrides["task-1"]["display_lane"], "DONE")
            self.assertEqual(read_task_lane_overrides(path)["task-1"]["updated_at"], "2026-04-05T12:00:00Z")

    def test_save_task_lane_override_can_clear_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "task_lane_overrides.json"
            save_task_lane_override("task-1", "DONE", updated_at="2026-04-05T12:00:00Z", path=path)
            overrides = save_task_lane_override("task-1", None, path=path)
            self.assertEqual(overrides, {})
            self.assertEqual(read_task_lane_overrides(path), {})

    def test_save_decision_response_appends_entry(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "decision_responses.ndjson"
            entry = save_decision_response(
                "req-1",
                "task-1",
                "option-a",
                selected_title="Option A",
                updated_at="2026-04-06T12:00:00Z",
                path=path,
            )
            self.assertEqual(entry["request_id"], "req-1")
            lines = path.read_text(encoding="utf-8").splitlines()
            payload = json.loads(lines[0])
            self.assertEqual(payload["selected_option_id"], "option-a")
            self.assertEqual(payload["selected_title"], "Option A")

    def test_refresh_snapshot_can_be_mocked_for_decision_response_flow(self) -> None:
        with mock.patch("scripts.serve.refresh_snapshot", return_value=0) as refresh:
            self.assertEqual(refresh(), 0)
            refresh.assert_called_once()

    def test_refresh_snapshot_if_stale_skips_recent_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            snapshot_path = Path(temp_dir) / "snapshot.json"
            snapshot_path.write_text("{}", encoding="utf-8")
            with (
                mock.patch.dict(os.environ, {"AGENTS_WHITEBOARD_DATA_DIR": temp_dir}, clear=False),
                mock.patch("scripts.serve.refresh_snapshot", return_value=0) as refresh,
            ):
                self.assertTrue(refresh_snapshot_if_stale(max_age_seconds=60))
                refresh.assert_not_called()

    def test_refresh_snapshot_if_stale_regenerates_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                mock.patch.dict(os.environ, {"AGENTS_WHITEBOARD_DATA_DIR": temp_dir}, clear=False),
                mock.patch("scripts.serve.refresh_snapshot", return_value=0) as refresh,
            ):
                self.assertTrue(refresh_snapshot_if_stale(max_age_seconds=60))
                refresh.assert_called_once()

    def test_refresh_hook_status_if_stale_regenerates_missing_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                mock.patch.dict(os.environ, {"AGENTS_WHITEBOARD_DATA_DIR": temp_dir}, clear=False),
                mock.patch("scripts.serve.refresh_hook_status", return_value=0) as refresh,
            ):
                self.assertTrue(refresh_hook_status_if_stale(max_age_seconds=60))
                refresh.assert_called_once()

    def test_default_paths_follow_agents_whiteboard_data_dir(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"AGENTS_WHITEBOARD_DATA_DIR": temp_dir}, clear=False):
                self.assertEqual(resolve_data_dir(), Path(temp_dir))
                self.assertEqual(
                    resolve_task_lane_overrides_path(),
                    Path(temp_dir) / "task_lane_overrides.json",
                )
                self.assertEqual(
                    resolve_decision_responses_path(),
                    Path(temp_dir) / "decision_responses.ndjson",
                )


if __name__ == "__main__":
    unittest.main()
