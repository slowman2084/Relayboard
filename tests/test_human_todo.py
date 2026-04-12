from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.human_todo import load_human_todos


class HumanTodoTests(unittest.TestCase):
    def test_load_human_todos_parses_sections_and_projects(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            todo_path = Path(temp_dir) / "工作日志.todo"
            todo_path.write_text(
                "\n".join(
                    [
                        "** 我的工作 **",
                        "Projects:",
                        "  项目白板:",
                        "    ☐ 整理任务模型，关联项目：项目/agents_whiteboard，进展：10%",
                        "Todos:",
                        "  ✔ 写完说明文案 @done(26-04-08 10:00)",
                    ]
                ),
                encoding="utf-8",
            )

            todos, errors = load_human_todos(todo_path)

        self.assertEqual(errors, [])
        self.assertEqual(len(todos), 2)
        self.assertEqual(todos[0].raw_status, "done")
        self.assertEqual(todos[0].group_label, "我的工作")
        self.assertTrue(todos[0].project_path.startswith("Human/"))
        self.assertEqual(todos[1].raw_status, "doing")
        self.assertEqual(todos[1].progress_percent, 10)
        self.assertTrue(todos[1].project_path.endswith("/项目/agents_whiteboard"))
        self.assertIn("进展 10%", todos[1].progress_text)
