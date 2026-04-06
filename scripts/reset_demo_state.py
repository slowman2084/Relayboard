#!/usr/bin/env python3
"""Reset local demo data to the curated baseline state."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.generate_snapshot import atomic_write_json, load_events, reduce_events

EVENTS_PATH = ROOT / "data" / "events.ndjson"
SNAPSHOT_PATH = ROOT / "data" / "snapshot.json"
DERIVED_EVENTS_PATH = ROOT / "data" / "derived_events.ndjson"
SOURCE_CURSORS_PATH = ROOT / "data" / "source_cursors.json"
SOURCE_STATUS_PATH = ROOT / "data" / "source_status.json"

BASELINE_EVENTS = [
    {
        "event_id": "evt-1",
        "tool": "codex-cli",
        "project_path": str(ROOT),
        "session_hint": "feature-x",
        "task_title": "Map supported AI tools and hook capabilities",
        "status": "doing",
        "progress_text": "Collecting config paths and hook surfaces for Codex CLI, CodeBuddy, Cursor, and Claude Code.",
        "timestamp": "2026-04-04T11:00:00Z",
    },
    {
        "event_id": "evt-2",
        "tool": "cursor",
        "project_path": str(ROOT),
        "session_hint": "feature-y",
        "task_title": "Draft snapshot generator state model",
        "status": "todo",
        "progress_text": "Waiting on canonical status mapping before implementation starts.",
        "timestamp": "2026-04-04T11:03:00Z",
    },
    {
        "event_id": "evt-3",
        "tool": "claude-code",
        "project_path": str(ROOT),
        "session_hint": "feature-z",
        "task_title": "Design the local supervision board information hierarchy",
        "status": "done",
        "progress_text": "Locked the three-zone layout and quiet-by-default interaction rules.",
        "timestamp": "2026-04-04T11:06:00Z",
    },
    {
        "event_id": "evt-4",
        "tool": "codebuddy",
        "project_path": str(ROOT),
        "session_hint": "feature-q",
        "task_title": "Investigate stalled installer rollback path",
        "status": "blocked",
        "progress_text": "Backup restore behavior is unclear for tools with multiple config files.",
        "timestamp": "2026-04-04T10:35:00Z",
    },
]


def reset_demo_state() -> dict[str, int]:
    now = datetime.now(UTC)
    runtime_events = [
        {
            **BASELINE_EVENTS[0],
            "timestamp": (now - timedelta(minutes=12)).isoformat().replace("+00:00", "Z"),
        },
        {
            **BASELINE_EVENTS[1],
            "timestamp": (now - timedelta(hours=6)).isoformat().replace("+00:00", "Z"),
        },
        {
            **BASELINE_EVENTS[2],
            "timestamp": (now - timedelta(days=1)).isoformat().replace("+00:00", "Z"),
        },
        {
            **BASELINE_EVENTS[3],
            "timestamp": (now - timedelta(minutes=8)).isoformat().replace("+00:00", "Z"),
        },
    ]
    EVENTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVENTS_PATH.write_text(
        "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in runtime_events),
        encoding="utf-8",
    )
    for path in (DERIVED_EVENTS_PATH, SOURCE_CURSORS_PATH, SOURCE_STATUS_PATH):
        if path.exists():
            path.unlink()
    events, _ = load_events(EVENTS_PATH)
    snapshot = reduce_events(events)
    atomic_write_json(snapshot, SNAPSHOT_PATH)
    return snapshot["summary"]


def main() -> int:
    summary = reset_demo_state()
    print(
        "Reset demo state. "
        f"Attention: {summary['needs_attention']}, "
        f"In progress: {summary['in_progress']}, "
        f"Done: {summary['recently_done']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
