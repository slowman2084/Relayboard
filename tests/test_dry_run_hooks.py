from __future__ import annotations

import unittest

from scripts import dry_run_hooks


class DryRunHookTests(unittest.TestCase):
    def test_codex_hook_fixture_sequence_covers_full_turn(self) -> None:
        fixtures = dry_run_hooks.hook_fixture_sequence("codex-cli", "/tmp/demo")
        self.assertEqual(
            [payload["hook_event_name"] for payload in fixtures],
            ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"],
        )

    def test_codex_dry_run_produces_done_task(self) -> None:
        summary = dry_run_hooks.run_dry_run("codex-cli", "/tmp/demo")
        self.assertEqual(summary["system_state"], "ready")
        self.assertEqual(summary["workflow_counts"]["verify"], 1)
        self.assertEqual(summary["top_task"]["canonical_status"], "DONE")
        self.assertEqual(summary["state_entry_count"], 0)

    def test_codebuddy_cli_dry_run_covers_failure_then_session_end(self) -> None:
        summary = dry_run_hooks.run_dry_run("codebuddy-cli", "/tmp/demo")
        self.assertEqual(summary["system_state"], "ready")
        self.assertEqual(
            summary["fixture_events"],
            ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUseFailure", "SessionEnd"],
        )
        self.assertEqual(summary["emitted_statuses"], ["doing", "doing", "failed", "done"])
        self.assertTrue(summary["example_available"])
        self.assertEqual(summary["top_task"]["tool"], "codebuddy-cli")


if __name__ == "__main__":
    unittest.main()
