#!/usr/bin/env python3
"""Append a single normalized event to the local NDJSON log."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
EVENTS_PATH = DATA_DIR / "events.ndjson"


def append_event(payload: dict[str, str]) -> dict[str, str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    event = {
        "event_id": payload.get("event_id") or f"evt-{uuid.uuid4()}",
        "tool": payload["tool"],
        "project_path": payload["project_path"],
        "session_hint": payload.get("session_hint", ""),
        "task_title": payload["task_title"],
        "status": payload["status"],
        "progress_text": payload.get("progress_text", ""),
        "source_kind": payload.get("source_kind", "direct"),
        "timestamp": payload.get("timestamp")
        or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    with EVENTS_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--project-path", required=True)
    parser.add_argument("--task-title", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--progress-text", default="")
    parser.add_argument("--session-hint", default="")
    parser.add_argument("--source-kind", default="manual")
    parser.add_argument("--event-id")
    args = parser.parse_args()

    event = append_event(
        {
            "event_id": args.event_id,
            "tool": args.tool,
            "project_path": args.project_path,
            "session_hint": args.session_hint,
            "task_title": args.task_title,
            "status": args.status,
            "progress_text": args.progress_text,
            "source_kind": args.source_kind,
        }
    )
    print(json.dumps(event, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
