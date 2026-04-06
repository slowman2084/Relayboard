#!/usr/bin/env python3
"""Run a local command and emit task lifecycle events around it."""

from __future__ import annotations

import argparse
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.emit_event import append_event


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--task-title", required=True)
    parser.add_argument("--project-path", default=str(Path.cwd()))
    parser.add_argument("--session-hint")
    parser.add_argument("--start-text", default="Started wrapped command.")
    parser.add_argument("--success-text", default="Wrapped command completed successfully.")
    parser.add_argument("--failure-text", default="Wrapped command failed.")
    parser.add_argument(
        "--skip-snapshot-refresh",
        action="store_true",
        help="Do not regenerate snapshot.json after the wrapped command completes.",
    )
    parser.add_argument("command", nargs=argparse.REMAINDER)
    return parser


def emit_status(
    *,
    tool: str,
    project_path: str,
    session_hint: str,
    task_title: str,
    status: str,
    progress_text: str,
    source_kind: str,
) -> None:
    append_event(
        {
            "tool": tool,
            "project_path": project_path,
            "session_hint": session_hint,
            "task_title": task_title,
            "status": status,
            "progress_text": progress_text,
            "source_kind": source_kind,
        }
    )


def refresh_snapshot() -> int:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_snapshot.py")],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.returncode


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise SystemExit("No wrapped command provided. Use -- <command ...>.")

    session_hint = args.session_hint or f"wrap-{uuid.uuid4().hex[:8]}"
    emit_status(
        tool=args.tool,
        project_path=args.project_path,
        session_hint=session_hint,
        task_title=args.task_title,
        status="doing",
        progress_text=args.start_text,
        source_kind="wrapper",
    )

    result = subprocess.run(command, check=False)

    emit_status(
        tool=args.tool,
        project_path=args.project_path,
        session_hint=session_hint,
        task_title=args.task_title,
        status="done" if result.returncode == 0 else "failed",
        progress_text=args.success_text if result.returncode == 0 else args.failure_text,
        source_kind="wrapper",
    )

    if not args.skip_snapshot_refresh:
        refresh_code = refresh_snapshot()
        if refresh_code != 0:
            print(
                f"Warning: snapshot refresh failed with exit code {refresh_code}. "
                "Events were still recorded.",
                file=sys.stderr,
            )
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
