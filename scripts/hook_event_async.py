#!/usr/bin/env python3
"""Fire-and-forget wrapper that forwards native hook payloads to the bridge."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK_BRIDGE_PATH = ROOT / "scripts" / "hook_event_bridge.py"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--event-name")
    parser.add_argument("--project-path", default=".")
    parser.add_argument("--skip-snapshot-refresh", action="store_true")
    return parser


def build_bridge_command(args: argparse.Namespace) -> list[str]:
    command = [
        sys.executable,
        str(HOOK_BRIDGE_PATH),
        "--tool",
        args.tool,
        "--project-path",
        args.project_path,
    ]
    if args.event_name:
        command.extend(["--event-name", args.event_name])
    if args.skip_snapshot_refresh:
        command.append("--skip-snapshot-refresh")
    return command


def spawn_bridge(command: list[str], payload_text: str) -> None:
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
        start_new_session=True,
        close_fds=True,
    )
    try:
        process.communicate(payload_text, timeout=0.2)
    except subprocess.TimeoutExpired:
        try:
            if process.stdin:
                process.stdin.close()
        except OSError:
            pass


def main() -> int:
    args = build_parser().parse_args()
    payload_text = ""
    if not sys.stdin.isatty():
        payload_text = sys.stdin.read()
    spawn_bridge(build_bridge_command(args), payload_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
