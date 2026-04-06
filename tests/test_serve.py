from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.serve import read_task_lane_overrides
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


if __name__ == "__main__":
    unittest.main()
