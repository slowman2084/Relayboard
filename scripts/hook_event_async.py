#!/usr/bin/env python3
"""Launch hook normalization in the background so host AI execution is not blocked."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
SPOOL_DIR = DATA_DIR / "hook_spool"
HOOK_BRIDGE_PATH = ROOT / "scripts" / "hook_event_bridge.py"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--event-name")
    parser.add_argument("--project-path", default=str(Path.cwd()))
    parser.add_argument("--skip-snapshot-refresh", action="store_true")
    return parser


def capture_payload() -> Path | None:
    if sys.stdin.isatty():
        return None

    raw = sys.stdin.read()
    if not raw.strip():
        return None

    SPOOL_DIR.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=SPOOL_DIR) as handle:
        handle.write(raw)
        return Path(handle.name)


def background_command(
    *,
    tool: str,
    event_name: str | None,
    project_path: str,
    payload_path: Path | None,
    skip_snapshot_refresh: bool,
) -> list[str]:
    command = [
        sys.executable,
        str(HOOK_BRIDGE_PATH),
        "--tool",
        tool,
        "--project-path",
        project_path,
    ]
    if event_name:
        command.extend(["--event-name", event_name])
    if payload_path is not None:
        command.extend(["--payload-file", str(payload_path)])
    if skip_snapshot_refresh:
        command.append("--skip-snapshot-refresh")
    return command


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    payload_path = capture_payload()
    command = background_command(
        tool=args.tool,
        event_name=args.event_name,
        project_path=args.project_path,
        payload_path=payload_path,
        skip_snapshot_refresh=args.skip_snapshot_refresh,
    )

    try:
        subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=ROOT,
            start_new_session=True,
            close_fds=True,
        )
    except OSError:
        if payload_path is not None:
            payload_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
