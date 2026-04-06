#!/usr/bin/env python3
"""Run a safe native-hook dry-run against a temporary data directory."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import install_hooks

HOOK_BRIDGE_PATH = ROOT / "scripts" / "hook_event_bridge.py"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--project-path", default=str(ROOT))
    parser.add_argument("--keep-temp", action="store_true")
    parser.add_argument("--print-events", action="store_true")
    return parser


def hook_fixture_sequence(tool: str, project_path: str) -> list[dict[str, Any]]:
    if tool == "codex-cli":
        session_id = "dryrun-codex-session"
        return [
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "SessionStart",
                "source": "startup",
                "model": "gpt-5.4",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Verify the native hook dry-run pipeline.",
                "last_assistant_message": "",
                "model": "gpt-5.4",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "model": "gpt-5.4",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "tool_response": {"exit_code": 0, "status": "completed"},
                "model": "gpt-5.4",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "Stop",
                "model": "gpt-5.4",
            },
        ]

    if tool in {"claude-code", "codebuddy-ide"}:
        session_id = f"dryrun-{tool}-session"
        return [
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "SessionStart",
                "permission_mode": "default",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Verify the native hook dry-run pipeline.",
                "permission_mode": "default",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "permission_mode": "default",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "tool_response": {"exit_code": 0, "success": True},
                "permission_mode": "default",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "Stop",
                "permission_mode": "default",
            },
        ]

    if tool == "codebuddy-cli":
        session_id = "dryrun-codebuddy-cli-session"
        return [
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "SessionStart",
                "source": "sdk",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "UserPromptSubmit",
                "prompt": "Draft release notes for the current sprint.",
                "source": "sdk",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "source": "sdk",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "PostToolUseFailure",
                "tool_name": "Bash",
                "tool_input": {"command": "echo native-hook-dry-run"},
                "tool_response": {"exit_code": 7, "error": "dry-run failure"},
                "source": "sdk",
            },
            {
                "session_id": session_id,
                "cwd": project_path,
                "hook_event_name": "SessionEnd",
                "source": "sdk",
            },
        ]

    if tool == "cursor":
        conversation_id = "dryrun-cursor-conversation"
        generation_id = "dryrun-cursor-generation"
        return [
            {
                "conversation_id": conversation_id,
                "generation_id": generation_id,
                "workspace_roots": [project_path],
                "hook_event_name": "sessionStart",
            },
            {
                "conversation_id": conversation_id,
                "generation_id": generation_id,
                "workspace_roots": [project_path],
                "hook_event_name": "beforeSubmitPrompt",
                "prompt": "Verify the native hook dry-run pipeline.",
            },
            {
                "conversation_id": conversation_id,
                "generation_id": generation_id,
                "workspace_roots": [project_path],
                "hook_event_name": "beforeShellExecution",
                "command": "echo native-hook-dry-run",
                "cwd": project_path,
            },
            {
                "conversation_id": conversation_id,
                "generation_id": generation_id,
                "workspace_roots": [project_path],
                "hook_event_name": "afterShellExecution",
                "command": "echo native-hook-dry-run",
                "cwd": project_path,
                "exitCode": 0,
            },
            {
                "conversation_id": conversation_id,
                "generation_id": generation_id,
                "workspace_roots": [project_path],
                "hook_event_name": "stop",
            },
        ]

    raise SystemExit(f"Unsupported tool for dry-run: {tool}")


def load_ndjson(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def latest_task(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    for lane_name in ("attention", "ready", "running", "verify", "done"):
        lane = snapshot.get("workflow_lanes", {}).get(lane_name, [])
        if lane:
            return lane[0]
    return None


def run_hook_event(
    *,
    tool: str,
    payload: dict[str, Any],
    project_path: str,
    env: dict[str, str],
) -> dict[str, Any] | None:
    result = subprocess.run(
        [
            sys.executable,
            str(HOOK_BRIDGE_PATH),
            "--tool",
            tool,
            "--project-path",
            project_path,
            "--print-result",
            "--skip-snapshot-refresh",
        ],
        input=json.dumps(payload, ensure_ascii=False),
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
        env=env,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Dry-run hook subprocess failed for {tool}: {result.stderr.strip() or result.stdout.strip() or result.returncode}"
        )
    stdout = result.stdout.strip()
    if not stdout:
        return None
    return json.loads(stdout)


def run_dry_run(tool: str, project_path: str, *, keep_temp: bool = False) -> dict[str, Any]:
    temp_root = Path(tempfile.mkdtemp(prefix=f"agents-whiteboard-{tool}-"))
    data_dir = temp_root / "data"
    env = os.environ.copy()
    env["AGENTS_WHITEBOARD_DATA_DIR"] = str(data_dir)

    rendered = None
    try:
        rendered = install_hooks.render_config(tool)
    except SystemExit:
        rendered = None

    fixture_payloads = hook_fixture_sequence(tool, project_path)
    emitted_events: list[dict[str, Any]] = []
    for payload in fixture_payloads:
        event = run_hook_event(tool=tool, payload=payload, project_path=project_path, env=env)
        if event is not None:
            emitted_events.append(event)

    snapshot_result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_snapshot.py")],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
        env=env,
    )
    if snapshot_result.returncode != 0:
        raise SystemExit(
            f"Dry-run snapshot generation failed for {tool}: "
            f"{snapshot_result.stderr.strip() or snapshot_result.stdout.strip() or snapshot_result.returncode}"
        )

    events_path = data_dir / "events.ndjson"
    snapshot_path = data_dir / "snapshot.json"
    state_path = data_dir / "hook_sessions.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8")) if snapshot_path.exists() else {}
    event_log = load_ndjson(events_path)
    top_task = latest_task(snapshot)
    state_entries = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    summary: dict[str, Any] = {
        "tool": tool,
        "project_path": project_path,
        "data_dir": str(data_dir),
        "fixture_events": [payload["hook_event_name"] for payload in fixture_payloads],
        "emitted_event_count": len(event_log),
        "emitted_statuses": [event["status"] for event in event_log],
        "workflow_counts": snapshot.get("summary", {}).get("workflow_counts", {}),
        "system_state": snapshot.get("system_state"),
        "top_task": top_task,
        "state_file_exists": state_path.exists(),
        "state_entry_count": len(state_entries) if isinstance(state_entries, dict) else None,
        "example_target_path": rendered.get("target_path") if rendered else None,
        "example_available": rendered is not None,
    }
    if keep_temp:
        summary["kept_temp_dir"] = str(temp_root)
    else:
        shutil.rmtree(temp_root, ignore_errors=True)
    return summary


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    summary = run_dry_run(args.tool, args.project_path, keep_temp=args.keep_temp)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.print_events and summary.get("kept_temp_dir"):
        events_path = Path(summary["kept_temp_dir"]) / "data" / "events.ndjson"
        print(events_path.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
