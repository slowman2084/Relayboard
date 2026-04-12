from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import generate_hook_status


class HookStatusTests(unittest.TestCase):
    def test_build_hook_status_includes_active_processes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            data_dir = temp_root / "data"
            manifests_dir = data_dir / "manifests"
            manifests_dir.mkdir(parents=True, exist_ok=True)
            events_path = data_dir / "events.ndjson"
            events_path.write_text("", encoding="utf-8")

            live_tools = {
                "codex-cli": {
                    "display_name": "Codex CLI",
                    "config_path": temp_root / "codex-config.toml",
                    "hooks_path": temp_root / "codex-hooks.json",
                    "feature_flag": "codex_hooks",
                }
            }

            processes = [
                {"pid": "123", "command": "node /opt/homebrew/bin/codex"},
                {"pid": "124", "command": "node /opt/homebrew/bin/codex resume abc"},
            ]

            with mock.patch.object(generate_hook_status, "EVENTS_PATH", events_path):
                with mock.patch.object(generate_hook_status, "MANIFEST_DIR", manifests_dir):
                    with mock.patch.object(generate_hook_status, "LIVE_TOOLS", live_tools):
                        with mock.patch.object(generate_hook_status, "scan_processes", return_value=(processes, "ok")):
                            payload = generate_hook_status.build_hook_status()

            codex = payload["tools"][0]
            self.assertEqual(payload["summary"]["active_process_tools"], 1)
            self.assertEqual(payload["summary"]["process_scan_status"], "ok")
            self.assertEqual(codex["active_process_count"], 2)
            self.assertEqual(len(codex["active_processes"]), 2)

    def test_build_hook_status_includes_active_runtimes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            data_dir = temp_root / "data"
            manifests_dir = data_dir / "manifests"
            manifests_dir.mkdir(parents=True, exist_ok=True)
            events_path = data_dir / "events.ndjson"
            events_path.write_text("", encoding="utf-8")

            live_tools = {
                "codex-cli": {
                    "display_name": "Codex CLI",
                    "config_path": temp_root / "codex-config.toml",
                    "hooks_path": temp_root / "codex-hooks.json",
                    "feature_flag": "codex_hooks",
                }
            }

            runtime_state = {
                "updated_at": "2026-04-09T03:00:00Z",
                "sessions": {
                    "sess-1": {
                        "session_hint": "sess-1",
                        "tool": "codex-cli",
                        "task_title": "Wrapped task",
                    }
                },
            }

            with mock.patch.object(generate_hook_status, "EVENTS_PATH", events_path):
                with mock.patch.object(generate_hook_status, "MANIFEST_DIR", manifests_dir):
                    with mock.patch.object(generate_hook_status, "LIVE_TOOLS", live_tools):
                        with mock.patch.object(generate_hook_status, "scan_processes", return_value=([], "unavailable")):
                            with mock.patch.object(generate_hook_status, "load_runtime_state", return_value=runtime_state):
                                payload = generate_hook_status.build_hook_status()

            codex = payload["tools"][0]
            self.assertEqual(payload["summary"]["active_runtime_tools"], 1)
            self.assertEqual(codex["active_runtime_count"], 1)
            self.assertEqual(codex["active_runtimes"][0]["session_hint"], "sess-1")

    def test_build_hook_status_marks_codex_install_verified(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            data_dir = temp_root / "data"
            manifests_dir = data_dir / "manifests"
            manifests_dir.mkdir(parents=True, exist_ok=True)
            events_path = data_dir / "events.ndjson"
            status_path = data_dir / "hook_status.json"

            codex_config = temp_root / "codex-config.toml"
            codex_hooks = temp_root / "codex-hooks.json"
            codex_backup = temp_root / "codex-config.toml.bak"
            codex_config.write_text("[features]\ncodex_hooks = true\n", encoding="utf-8")
            codex_hooks.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "UserPromptSubmit": [
                                {"hooks": [{"type": "command", "command": "echo prompt"}]}
                            ],
                            "Stop": [
                                {"hooks": [{"type": "command", "command": "echo stop"}]}
                            ],
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            codex_backup.write_text("backup\n", encoding="utf-8")
            (manifests_dir / "codex-cli.user.json").write_text(
                json.dumps(
                    {
                        "tool": "codex-cli",
                        "config_path": str(codex_config),
                        "hooks_path": str(codex_hooks),
                        "config_backup_path": str(codex_backup),
                        "managed_hooks": {
                            "hooks": {
                                "UserPromptSubmit": [
                                    {"hooks": [{"type": "command", "command": "echo prompt"}]}
                                ],
                                "Stop": [
                                    {"hooks": [{"type": "command", "command": "echo stop"}]}
                                ],
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events_path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "event_id": "evt-1",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "smoke",
                                "task_title": "Run exactly one Bash command: echo codex-native-hook-smoke-3.",
                                "status": "doing",
                                "progress_text": "Prompt submitted.",
                                "timestamp": "2026-04-05T09:00:00Z",
                            }
                        ),
                        json.dumps(
                            {
                                "event_id": "evt-2",
                                "tool": "codex-cli",
                                "project_path": "/tmp/demo",
                                "session_hint": "smoke",
                                "task_title": "Run exactly one Bash command: echo codex-native-hook-smoke-3.",
                                "status": "done",
                                "progress_text": "Session ended.",
                                "timestamp": "2026-04-05T09:00:10Z",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            live_tools = {
                "codex-cli": {
                    "display_name": "Codex CLI",
                    "config_path": codex_config,
                    "hooks_path": codex_hooks,
                    "feature_flag": "codex_hooks",
                },
                "claude-code": {
                    "display_name": "Claude Code",
                    "config_path": temp_root / "claude-settings.json",
                    "hooks_path": temp_root / "claude-settings.json",
                    "feature_flag": None,
                },
            }

            with mock.patch.object(generate_hook_status, "DATA_DIR", data_dir):
                with mock.patch.object(generate_hook_status, "EVENTS_PATH", events_path):
                    with mock.patch.object(generate_hook_status, "MANIFEST_DIR", manifests_dir):
                        with mock.patch.object(generate_hook_status, "HOOK_STATUS_PATH", status_path):
                            with mock.patch.object(generate_hook_status, "LIVE_TOOLS", live_tools):
                                payload = generate_hook_status.build_hook_status()
                                generate_hook_status.write_hook_status(payload)

            codex = next(tool for tool in payload["tools"] if tool["tool"] == "codex-cli")
            claude = next(tool for tool in payload["tools"] if tool["tool"] == "claude-code")
            self.assertEqual(payload["summary"]["installed_tools"], 1)
            self.assertEqual(payload["summary"]["verified_tools"], 1)
            self.assertEqual(codex["installation_status"], "installed")
            self.assertEqual(codex["verification_status"], "verified")
            self.assertTrue(codex["feature_flag"]["enabled"])
            self.assertTrue(codex["backup_exists"])
            self.assertEqual(codex["current_hook_group_count"], 2)
            self.assertEqual(codex["latest_smoke"]["status"], "done")
            self.assertEqual(claude["installation_status"], "not_installed")
            self.assertTrue(status_path.exists())

    def test_build_hook_status_marks_claude_pending_without_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            data_dir = temp_root / "data"
            manifests_dir = data_dir / "manifests"
            manifests_dir.mkdir(parents=True, exist_ok=True)
            events_path = data_dir / "events.ndjson"

            claude_settings = temp_root / "claude-settings.json"
            claude_backup = temp_root / "claude-settings.json.bak"
            claude_settings.write_text(
                json.dumps(
                    {
                        "enabledPlugins": ["example"],
                        "hooks": {
                            "Stop": [
                                {"hooks": [{"type": "command", "command": "echo stop"}]}
                            ]
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            claude_backup.write_text("backup\n", encoding="utf-8")
            (manifests_dir / "claude-code.user.json").write_text(
                json.dumps(
                    {
                        "tool": "claude-code",
                        "config_path": str(claude_settings),
                        "hooks_path": str(claude_settings),
                        "config_backup_path": str(claude_backup),
                        "managed_hooks": {
                            "hooks": {
                                "Stop": [
                                    {"hooks": [{"type": "command", "command": "echo stop"}]}
                                ]
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events_path.write_text("", encoding="utf-8")

            live_tools = {
                "codex-cli": {
                    "display_name": "Codex CLI",
                    "config_path": temp_root / "codex-config.toml",
                    "hooks_path": temp_root / "codex-hooks.json",
                    "feature_flag": "codex_hooks",
                },
                "claude-code": {
                    "display_name": "Claude Code",
                    "config_path": claude_settings,
                    "hooks_path": claude_settings,
                    "feature_flag": None,
                },
            }

            with mock.patch.object(generate_hook_status, "EVENTS_PATH", events_path):
                with mock.patch.object(generate_hook_status, "MANIFEST_DIR", manifests_dir):
                    with mock.patch.object(generate_hook_status, "LIVE_TOOLS", live_tools):
                        payload = generate_hook_status.build_hook_status()

            claude = next(tool for tool in payload["tools"] if tool["tool"] == "claude-code")
            self.assertEqual(claude["installation_status"], "installed")
            self.assertEqual(claude["verification_status"], "pending")
            self.assertFalse(claude["feature_flag"]["applicable"])
            self.assertEqual(claude["current_hook_group_count"], 1)
            self.assertIsNone(claude["latest_smoke"])

    def test_build_hook_status_includes_codebuddy_ide(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            data_dir = temp_root / "data"
            manifests_dir = data_dir / "manifests"
            manifests_dir.mkdir(parents=True, exist_ok=True)
            events_path = data_dir / "events.ndjson"

            codebuddy_settings = temp_root / "codebuddy-settings.json"
            codebuddy_backup = temp_root / "codebuddy-settings.json.bak"
            codebuddy_settings.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {"hooks": [{"type": "command", "command": "echo pre"}]}
                            ],
                            "Stop": [
                                {"hooks": [{"type": "command", "command": "echo stop"}]}
                            ],
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            codebuddy_backup.write_text("backup\n", encoding="utf-8")
            (manifests_dir / "codebuddy-ide.user.json").write_text(
                json.dumps(
                    {
                        "tool": "codebuddy-ide",
                        "config_path": str(codebuddy_settings),
                        "hooks_path": str(codebuddy_settings),
                        "config_backup_path": str(codebuddy_backup),
                        "managed_hooks": {
                            "hooks": {
                                "PreToolUse": [
                                    {"hooks": [{"type": "command", "command": "echo pre"}]}
                                ],
                                "Stop": [
                                    {"hooks": [{"type": "command", "command": "echo stop"}]}
                                ],
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            events_path.write_text("", encoding="utf-8")

            live_tools = {
                "codebuddy-ide": {
                    "display_name": "CodeBuddy IDE",
                    "config_path": codebuddy_settings,
                    "hooks_path": codebuddy_settings,
                    "feature_flag": None,
                }
            }

            with mock.patch.object(generate_hook_status, "EVENTS_PATH", events_path):
                with mock.patch.object(generate_hook_status, "MANIFEST_DIR", manifests_dir):
                    with mock.patch.object(generate_hook_status, "LIVE_TOOLS", live_tools):
                        payload = generate_hook_status.build_hook_status()

            self.assertEqual(payload["summary"]["installed_tools"], 1)
            tool = payload["tools"][0]
            self.assertEqual(tool["tool"], "codebuddy-ide")
            self.assertEqual(tool["installation_status"], "installed")
            self.assertEqual(tool["verification_status"], "pending")
            self.assertTrue(tool["backup_exists"])


if __name__ == "__main__":
    unittest.main()
