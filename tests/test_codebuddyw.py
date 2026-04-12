from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.decision_store import append_decision_request
from scripts.decision_store import append_decision_response

ROOT = Path(__file__).resolve().parent.parent
CODEBUDDYW_PATH = ROOT / "scripts" / "bin" / "codebuddyw"


class CodeBuddywLauncherTests(unittest.TestCase):
    def _write_fake_codebuddy(self, root: Path) -> Path:
        fake_codebuddy = root / "codebuddy"
        fake_codebuddy.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "printf '%s\\n' \"$@\" > \"$CODEBUDDY_ARGS_FILE\"\n",
            encoding="utf-8",
        )
        fake_codebuddy.chmod(0o755)
        return fake_codebuddy

    def _seed_decision(self, data_dir: Path, request_id: str) -> None:
        append_decision_request(
            {
                "request_id": request_id,
                "tool": "codebuddy-cli",
                "project_path": "/tmp/demo-project",
                "task_title": "Choose next path",
                "question": "Which path should continue?",
                "options": [
                    {"id": "option-1", "title": "Safe incremental", "recommended": False},
                    {"id": "option-2", "title": "Fast rewrite", "recommended": True},
                ],
                "recommended_option_id": "option-2",
                "blocking_mode": "soft",
            },
            path=data_dir / "decision_requests.ndjson",
        )
        append_decision_response(
            {
                "request_id": request_id,
                "task_key": "codebuddy-cli::/tmp/demo-project::choose-next-path",
                "selected_option_id": "option-2",
                "selected_title": "Fast rewrite",
                "source": "relayboard-ui",
            },
            path=data_dir / "decision_responses.ndjson",
        )

    def test_resume_request_id_appends_resume_prompt_when_no_prompt_present(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, tempfile.TemporaryDirectory() as data_dir:
            temp_root = Path(temp_dir)
            data_root = Path(data_dir)
            self._write_fake_codebuddy(temp_root)
            self._seed_decision(data_root, "req-1")
            args_file = temp_root / "codebuddy-args.txt"
            env = os.environ.copy()
            env["PATH"] = f"{temp_root}:{env['PATH']}"
            env["AGENTS_WHITEBOARD_DATA_DIR"] = str(data_root)
            env["CODEBUDDY_ARGS_FILE"] = str(args_file)
            env["RELAYBOARD_REQUEST_ID"] = "req-1"

            result = subprocess.run(
                [str(CODEBUDDYW_PATH), "--model", "gpt-5.4"],
                cwd=ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                args_file.read_text(encoding="utf-8").splitlines(),
                [
                    "--model",
                    "gpt-5.4",
                    'Continue the previous CodeBuddy task. The human selected "Fast rewrite" for "Which path should continue?".',
                ],
            )

    def test_explicit_prompt_prevents_resume_prompt_injection(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, tempfile.TemporaryDirectory() as data_dir:
            temp_root = Path(temp_dir)
            data_root = Path(data_dir)
            self._write_fake_codebuddy(temp_root)
            self._seed_decision(data_root, "req-2")
            args_file = temp_root / "codebuddy-args.txt"
            env = os.environ.copy()
            env["PATH"] = f"{temp_root}:{env['PATH']}"
            env["AGENTS_WHITEBOARD_DATA_DIR"] = str(data_root)
            env["CODEBUDDY_ARGS_FILE"] = str(args_file)
            env["RELAYBOARD_REQUEST_ID"] = "req-2"

            result = subprocess.run(
                [str(CODEBUDDYW_PATH), "Write the next step."],
                cwd=ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                args_file.read_text(encoding="utf-8").splitlines(),
                ["Write the next step."],
            )

    def test_resume_request_flag_is_stripped_before_invoking_codebuddy(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir, tempfile.TemporaryDirectory() as data_dir:
            temp_root = Path(temp_dir)
            data_root = Path(data_dir)
            self._write_fake_codebuddy(temp_root)
            self._seed_decision(data_root, "req-3")
            args_file = temp_root / "codebuddy-args.txt"
            env = os.environ.copy()
            env["PATH"] = f"{temp_root}:{env['PATH']}"
            env["AGENTS_WHITEBOARD_DATA_DIR"] = str(data_root)
            env["CODEBUDDY_ARGS_FILE"] = str(args_file)

            result = subprocess.run(
                [str(CODEBUDDYW_PATH), "--resume-request-id", "req-3", "--model", "gpt-5.4"],
                cwd=ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                args_file.read_text(encoding="utf-8").splitlines(),
                [
                    "--model",
                    "gpt-5.4",
                    'Continue the previous CodeBuddy task. The human selected "Fast rewrite" for "Which path should continue?".',
                ],
            )


if __name__ == "__main__":
    unittest.main()
