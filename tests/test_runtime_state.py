from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.runtime_state import load_runtime_state
from scripts.runtime_state import remove_runtime_session
from scripts.runtime_state import upsert_runtime_session


class RuntimeStateTests(unittest.TestCase):
    def test_upsert_and_remove_runtime_session(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "live_runtime_state.json"
            upsert_runtime_session(
                "sess-1",
                {
                    "session_hint": "sess-1",
                    "tool": "codex-cli",
                    "task_title": "Demo",
                },
                path=path,
            )
            state = load_runtime_state(path)
            self.assertIn("sess-1", state["sessions"])

            remove_runtime_session("sess-1", path=path)
            state = load_runtime_state(path)
            self.assertNotIn("sess-1", state["sessions"])
