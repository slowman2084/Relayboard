from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import install_hooks


class InstallerTests(unittest.TestCase):
    def test_detect_reports_real_capability_state(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=False,
                capability_summary="Unverified hook surface.",
                manual_steps=["Step one", "Step two"],
            )
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                result = install_hooks.detect("codex-cli")
                self.assertEqual(result["tool"], "codex-cli")
                self.assertFalse(result["config_exists"])
                self.assertFalse(result["hook_surface_verified"])
                self.assertIn(str(config_path), result["config_paths"])

    def test_manual_guide_returns_safe_next_steps(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=False,
                capability_summary="Unverified hook surface.",
                manual_steps=["Use detect first", "Avoid blind patching"],
            )
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                result = install_hooks.manual_guide("codex-cli")
                self.assertEqual(result["tool"], "codex-cli")
                self.assertEqual(result["manual_steps"], ["Use detect first", "Avoid blind patching"])

    def test_emit_capabilities_returns_research_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=True,
                capability_summary="Documented hook surface.",
                manual_steps=["Use detect first"],
                supported_events=["SessionStart", "PreToolUse"],
                reliable_fields=["session_id", "cwd"],
                debug_log_paths=["/tmp/tool.log"],
            )
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                result = install_hooks.emit_capabilities("codex-cli")
                self.assertEqual(result["supported_events"], ["SessionStart", "PreToolUse"])
                self.assertEqual(result["reliable_fields"], ["session_id", "cwd"])
                self.assertEqual(result["debug_log_paths"], ["/tmp/tool.log"])

    def test_render_template_returns_event_command_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=True,
                capability_summary="Documented hook surface.",
                manual_steps=["Use detect first"],
                starter_events=["SessionStart", "Stop"],
            )
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                result = install_hooks.render_template("codex-cli")
                self.assertEqual(result["starter_events"], ["SessionStart", "Stop"])
                self.assertEqual(result["starter_hooks"][0]["event"], "SessionStart")
                self.assertIn("hook_event_async.py", result["hook_bridge_command"])

    def test_render_config_returns_project_scoped_example(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir) / "repo"
            hook_launcher_path = repo_root / "scripts" / "hook_event_async.py"
            project_config = repo_root / ".claude" / "settings.json"
            tool = install_hooks.ToolConfig(
                name="claude-code",
                config_path=Path(temp_dir) / ".claude" / "settings.json",
                hook_snippet="{}",
                hook_surface_verified=True,
                capability_summary="Documented hook surface.",
                manual_steps=["Use project settings."],
                config_paths=[
                    Path(temp_dir) / ".claude" / "settings.json",
                    project_config,
                ],
            )
            with mock.patch.object(install_hooks, "ROOT", repo_root):
                with mock.patch.object(install_hooks, "HOOK_LAUNCHER_PATH", hook_launcher_path):
                    with mock.patch.object(install_hooks, "get_supported_tools", return_value={"claude-code": tool}):
                        result = install_hooks.render_config("claude-code")

        self.assertEqual(result["target_path"], str(project_config))
        self.assertEqual(result["example_path"], str(project_config.with_name("settings.json.example")))
        self.assertIn("hook_event_async.py", result["contents"])
        self.assertIn('"hooks"', result["contents"])
        payload = json.loads(result["contents"])
        self.assertEqual(payload["hooks"]["Stop"][0]["hooks"][0]["type"], "command")
        self.assertNotIn("UserPromptSubmit", payload["hooks"])

    def test_write_example_writes_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir) / "repo"
            hook_launcher_path = repo_root / "scripts" / "hook_event_async.py"
            project_config = repo_root / ".cursor" / "hooks.json"
            tool = install_hooks.ToolConfig(
                name="cursor",
                config_path=Path(temp_dir) / ".cursor" / "hooks.json",
                hook_snippet="{}",
                hook_surface_verified=True,
                capability_summary="Documented hook surface.",
                manual_steps=["Use project hooks."],
                config_paths=[
                    Path(temp_dir) / ".cursor" / "hooks.json",
                    project_config,
                ],
            )
            with mock.patch.object(install_hooks, "ROOT", repo_root):
                with mock.patch.object(install_hooks, "HOOK_LAUNCHER_PATH", hook_launcher_path):
                    with mock.patch.object(install_hooks, "get_supported_tools", return_value={"cursor": tool}):
                        result = install_hooks.write_example("cursor")

            example_path = Path(result["example_path"])
            self.assertTrue(example_path.exists())
            contents = json.loads(example_path.read_text(encoding="utf-8"))
            self.assertEqual(contents["version"], 1)
            self.assertIn("beforeShellExecution", contents["hooks"])
            self.assertNotIn("beforeSubmitPrompt", contents["hooks"])

    def test_render_config_returns_codebuddy_cli_sdk_examples(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir) / "repo"
            hook_launcher_path = repo_root / "scripts" / "hook_event_async.py"
            tool = install_hooks.ToolConfig(
                name="codebuddy-cli",
                config_path=repo_root / ".codebuddy" / "agent-sdk.example.ts",
                hook_snippet="hooks.register(...)",
                hook_surface_verified=True,
                capability_summary="SDK hook surface.",
                manual_steps=["Use SDK registration."],
                config_paths=[
                    repo_root / ".codebuddy" / "agent-sdk.example.ts",
                    repo_root / ".codebuddy" / "agent-sdk.example.py",
                ],
            )
            with mock.patch.object(install_hooks, "ROOT", repo_root):
                with mock.patch.object(install_hooks, "HOOK_LAUNCHER_PATH", hook_launcher_path):
                    with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codebuddy-cli": tool}):
                        result = install_hooks.render_config("codebuddy-cli")

        self.assertEqual(result["target_path"], str(repo_root / ".codebuddy" / "agent-sdk.example.ts"))
        self.assertIn('hooks.register("PostToolUseFailure"', result["contents"])
        self.assertIn("hook_event_async.py", result["contents"])
        self.assertNotIn('hooks.register("UserPromptSubmit"', result["contents"])
        self.assertNotIn('emit_hook_event("UserPromptSubmit"', result["extra_files"][0]["contents"])
        self.assertEqual(result["extra_files"][0]["path"], str(repo_root / ".codebuddy" / "agent-sdk.example.py"))

    def test_write_example_writes_codebuddy_cli_sdk_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir) / "repo"
            hook_launcher_path = repo_root / "scripts" / "hook_event_async.py"
            tool = install_hooks.ToolConfig(
                name="codebuddy-cli",
                config_path=repo_root / ".codebuddy" / "agent-sdk.example.ts",
                hook_snippet="hooks.register(...)",
                hook_surface_verified=True,
                capability_summary="SDK hook surface.",
                manual_steps=["Use SDK registration."],
                config_paths=[
                    repo_root / ".codebuddy" / "agent-sdk.example.ts",
                    repo_root / ".codebuddy" / "agent-sdk.example.py",
                ],
            )
            with mock.patch.object(install_hooks, "ROOT", repo_root):
                with mock.patch.object(install_hooks, "HOOK_LAUNCHER_PATH", hook_launcher_path):
                    with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codebuddy-cli": tool}):
                        result = install_hooks.write_example("codebuddy-cli")

            self.assertEqual(len(result["written_files"]), 2)
            self.assertTrue((repo_root / ".codebuddy" / "agent-sdk.example.ts").exists())
            self.assertTrue((repo_root / ".codebuddy" / "agent-sdk.example.py").exists())

    def test_merge_hook_payload_preserves_existing_groups(self) -> None:
        existing = {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "custom",
                        "hooks": [{"type": "command", "command": "echo existing"}],
                    }
                ]
            }
        }
        desired = {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "Bash",
                        "hooks": [{"type": "command", "command": "echo managed"}],
                    }
                ]
            }
        }
        merged, additions = install_hooks.merge_hook_payload(existing, desired)
        self.assertEqual(additions, 1)
        self.assertEqual(len(merged["hooks"]["PreToolUse"]), 2)
        self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")

    def test_install_user_codex_merges_without_overwriting_existing_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            config_path = temp_root / "config.toml"
            hooks_path = temp_root / "hooks.json"
            config_path.write_text('[features]\ncodex_hooks = false\n', encoding="utf-8")
            hooks_path.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                }
                            ]
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            desired = {
                "contents": json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                }
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        }
                    }
                )
            }
            with mock.patch.object(install_hooks, "MANIFEST_DIR", temp_root / "manifests"):
                with mock.patch.object(install_hooks, "codex_config_path", return_value=config_path):
                    with mock.patch.object(install_hooks, "codex_hooks_path", return_value=hooks_path):
                        with mock.patch.object(install_hooks, "ensure_codex_feature_enabled", return_value=(False, "enabled")):
                            with mock.patch.object(install_hooks, "render_config", return_value=desired):
                                result = install_hooks.install_user("codex-cli")

            merged = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertEqual(result["added_group_count"], 2)
            self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(merged["hooks"]["PreToolUse"][1]["hooks"][0]["command"], "echo managed")
            self.assertTrue((temp_root / "manifests" / "codex-cli.user.json").exists())

    def test_uninstall_user_codex_removes_only_managed_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            hooks_path = temp_root / "hooks.json"
            hooks_path.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                },
                                {
                                    "matcher": "Bash",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                },
                            ]
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manifest_dir = temp_root / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            (manifest_dir / "codex-cli.user.json").write_text(
                json.dumps(
                    {
                        "tool": "codex-cli",
                        "hooks_path": str(hooks_path),
                        "feature_enabled_before": True,
                        "managed_hooks": {
                            "hooks": {
                                "PreToolUse": [
                                    {
                                        "matcher": "Bash",
                                        "hooks": [{"type": "command", "command": "echo managed"}],
                                    }
                                ]
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                result = install_hooks.uninstall_user("codex-cli")

            remaining = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertEqual(result["removed_group_count"], 1)
            self.assertEqual(remaining["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(len(remaining["hooks"]["PreToolUse"]), 1)

    def test_install_user_claude_merges_without_overwriting_existing_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            settings_path = temp_root / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "enabledPlugins": ["example-plugin"],
                        "env": {"FOO": "bar"},
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                }
                            ]
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            desired = {
                "contents": json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash|Write|Edit",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                }
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        }
                    }
                )
            }
            with mock.patch.object(install_hooks, "MANIFEST_DIR", temp_root / "manifests"):
                with mock.patch.object(install_hooks, "claude_settings_path", return_value=settings_path):
                    with mock.patch.object(install_hooks, "render_config", return_value=desired):
                        result = install_hooks.install_user("claude-code")

            merged = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(result["added_group_count"], 2)
            self.assertEqual(merged["enabledPlugins"], ["example-plugin"])
            self.assertEqual(merged["env"]["FOO"], "bar")
            self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(merged["hooks"]["PreToolUse"][1]["hooks"][0]["command"], "echo managed")
            self.assertTrue((temp_root / "manifests" / "claude-code.user.json").exists())

    def test_install_user_reconciles_old_managed_prompt_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            hooks_path = temp_root / "hooks.json"
            config_path = temp_root / "config.toml"
            hooks_path.write_text(
                json.dumps(
                    {
                        "hooks": {
                            "UserPromptSubmit": [
                                {
                                    "hooks": [{"type": "command", "command": "echo old-prompt"}],
                                }
                            ],
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                }
                            ],
                        }
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            config_path.write_text('[features]\ncodex_hooks = true\n', encoding="utf-8")
            manifest_dir = temp_root / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            (manifest_dir / "codex-cli.user.json").write_text(
                json.dumps(
                    {
                        "tool": "codex-cli",
                        "config_path": str(config_path),
                        "hooks_path": str(hooks_path),
                        "config_backup_path": str(config_path.with_suffix(".bak")),
                        "hooks_backup_path": str(hooks_path.with_suffix(".bak")),
                        "hooks_existed_before": True,
                        "feature_enabled_before": True,
                        "managed_hooks": {
                            "hooks": {
                                "UserPromptSubmit": [
                                    {
                                        "hooks": [{"type": "command", "command": "echo old-prompt"}],
                                    }
                                ]
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            desired = {
                "contents": json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                }
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        }
                    }
                )
            }
            with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                with mock.patch.object(install_hooks, "codex_config_path", return_value=config_path):
                    with mock.patch.object(install_hooks, "codex_hooks_path", return_value=hooks_path):
                        with mock.patch.object(install_hooks, "ensure_codex_feature_enabled", return_value=(True, "already-enabled")):
                            with mock.patch.object(install_hooks, "render_config", return_value=desired):
                                result = install_hooks.install_user("codex-cli")

            merged = json.loads(hooks_path.read_text(encoding="utf-8"))
            self.assertNotIn("UserPromptSubmit", merged["hooks"])
            self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(merged["hooks"]["PreToolUse"][1]["hooks"][0]["command"], "echo managed")
            self.assertEqual(result["removed_legacy_group_count"], 1)

    def test_uninstall_user_claude_removes_only_managed_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            settings_path = temp_root / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "enabledPlugins": ["example-plugin"],
                        "env": {"FOO": "bar"},
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                },
                                {
                                    "matcher": "Bash|Write|Edit",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                },
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manifest_dir = temp_root / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            (manifest_dir / "claude-code.user.json").write_text(
                json.dumps(
                    {
                        "tool": "claude-code",
                        "config_path": str(settings_path),
                        "managed_hooks": {
                            "hooks": {
                                "PreToolUse": [
                                    {
                                        "matcher": "Bash|Write|Edit",
                                        "hooks": [{"type": "command", "command": "echo managed"}],
                                    }
                                ],
                                "Stop": [
                                    {
                                        "hooks": [{"type": "command", "command": "echo stop"}],
                                    }
                                ],
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                result = install_hooks.uninstall_user("claude-code")

            remaining = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(result["removed_group_count"], 2)
            self.assertTrue(result["hooks_file_exists"])
            self.assertEqual(remaining["enabledPlugins"], ["example-plugin"])
            self.assertEqual(remaining["env"]["FOO"], "bar")
            self.assertEqual(remaining["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(len(remaining["hooks"]["PreToolUse"]), 1)
            self.assertNotIn("Stop", remaining["hooks"])

    def test_install_user_codebuddy_ide_merges_without_overwriting_existing_settings(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            settings_path = temp_root / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "enabledPlugins": ["codebuddy-plugin"],
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                }
                            ]
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            desired = {
                "contents": json.dumps(
                    {
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "Bash|Write|Edit",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                }
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        }
                    }
                )
            }
            with mock.patch.object(install_hooks, "MANIFEST_DIR", temp_root / "manifests"):
                with mock.patch.object(install_hooks, "codebuddy_settings_path", return_value=settings_path):
                    with mock.patch.object(install_hooks, "render_config", return_value=desired):
                        result = install_hooks.install_user("codebuddy-ide")

            merged = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(result["added_group_count"], 2)
            self.assertEqual(merged["enabledPlugins"], ["codebuddy-plugin"])
            self.assertEqual(merged["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(merged["hooks"]["PreToolUse"][1]["hooks"][0]["command"], "echo managed")
            self.assertTrue((temp_root / "manifests" / "codebuddy-ide.user.json").exists())

    def test_uninstall_user_codebuddy_ide_removes_only_managed_hooks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            settings_path = temp_root / "settings.json"
            settings_path.write_text(
                json.dumps(
                    {
                        "enabledPlugins": ["codebuddy-plugin"],
                        "hooks": {
                            "PreToolUse": [
                                {
                                    "matcher": "custom",
                                    "hooks": [{"type": "command", "command": "echo existing"}],
                                },
                                {
                                    "matcher": "Bash|Write|Edit",
                                    "hooks": [{"type": "command", "command": "echo managed"}],
                                },
                            ],
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ],
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            manifest_dir = temp_root / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            (manifest_dir / "codebuddy-ide.user.json").write_text(
                json.dumps(
                    {
                        "tool": "codebuddy-ide",
                        "config_path": str(settings_path),
                        "managed_hooks": {
                            "hooks": {
                                "PreToolUse": [
                                    {
                                        "matcher": "Bash|Write|Edit",
                                        "hooks": [{"type": "command", "command": "echo managed"}],
                                    }
                                ],
                                "Stop": [
                                    {
                                        "hooks": [{"type": "command", "command": "echo stop"}],
                                    }
                                ],
                            }
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                result = install_hooks.uninstall_user("codebuddy-ide")

            remaining = json.loads(settings_path.read_text(encoding="utf-8"))
            self.assertEqual(result["removed_group_count"], 2)
            self.assertEqual(remaining["enabledPlugins"], ["codebuddy-plugin"])
            self.assertEqual(remaining["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo existing")
            self.assertEqual(len(remaining["hooks"]["PreToolUse"]), 1)
            self.assertNotIn("Stop", remaining["hooks"])

    def test_install_user_codex_preserves_original_manifest_state_on_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            config_path = temp_root / "config.toml"
            hooks_path = temp_root / "hooks.json"
            config_path.write_text('[features]\ncodex_hooks = true\n', encoding="utf-8")
            hooks_path.write_text('{"hooks":{}}\n', encoding="utf-8")
            manifest_dir = temp_root / "manifests"
            manifest_dir.mkdir(parents=True, exist_ok=True)
            original_manifest = {
                "tool": "codex-cli",
                "scope": "user",
                "config_backup_path": str(temp_root / "config.toml.orig.bak"),
                "hooks_backup_path": None,
                "hooks_existed_before": False,
                "feature_enabled_before": False,
                "managed_hooks": {"hooks": {}},
            }
            (manifest_dir / "codex-cli.user.json").write_text(
                json.dumps(original_manifest) + "\n",
                encoding="utf-8",
            )
            desired = {
                "contents": json.dumps(
                    {
                        "hooks": {
                            "Stop": [
                                {
                                    "hooks": [{"type": "command", "command": "echo stop"}],
                                }
                            ]
                        }
                    }
                )
            }

            with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                with mock.patch.object(install_hooks, "codex_config_path", return_value=config_path):
                    with mock.patch.object(install_hooks, "codex_hooks_path", return_value=hooks_path):
                        with mock.patch.object(install_hooks, "ensure_codex_feature_enabled", return_value=(True, "already-enabled")):
                            with mock.patch.object(install_hooks, "render_config", return_value=desired):
                                install_hooks.install_user("codex-cli")

            updated_manifest = json.loads((manifest_dir / "codex-cli.user.json").read_text(encoding="utf-8"))
            self.assertFalse(updated_manifest["hooks_existed_before"])
            self.assertFalse(updated_manifest["feature_enabled_before"])
            self.assertEqual(updated_manifest["config_backup_path"], str(temp_root / "config.toml.orig.bak"))

    def test_reinstall_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=True,
                capability_summary="Verified in test fixture.",
                manual_steps=["unused in install test"],
            )
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                with mock.patch.object(install_hooks, "MANIFEST_DIR", Path(temp_dir) / "manifests"):
                    install_hooks.install("codex-cli")
                    first = config_path.read_text(encoding="utf-8")
                    install_hooks.install("codex-cli")
                    second = config_path.read_text(encoding="utf-8")
                    self.assertEqual(first, second)

    def test_uninstall_restores_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "tool.conf"
            config_path.write_text("original=true\n", encoding="utf-8")
            tool = install_hooks.ToolConfig(
                name="codex-cli",
                config_path=config_path,
                hook_snippet="hook = true",
                hook_surface_verified=True,
                capability_summary="Verified in test fixture.",
                manual_steps=["unused in uninstall test"],
            )
            manifest_dir = Path(temp_dir) / "manifests"
            with mock.patch.object(install_hooks, "get_supported_tools", return_value={"codex-cli": tool}):
                with mock.patch.object(install_hooks, "MANIFEST_DIR", manifest_dir):
                    manifest_path = install_hooks.install("codex-cli")
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    backup_path = Path(manifest["backup_path"])
                    self.assertTrue(backup_path.exists())
                    install_hooks.uninstall("codex-cli")
                    self.assertEqual(config_path.read_text(encoding="utf-8"), "original=true\n")


if __name__ == "__main__":
    unittest.main()
