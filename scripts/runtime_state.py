#!/usr/bin/env python3
"""Track wrapper-launched live runtimes in a local JSON file."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def resolve_runtime_state_path() -> Path:
    data_dir = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
    return data_dir / "live_runtime_state.json"


def _atomic_write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        temp_path = Path(handle.name)
    os.replace(temp_path, path)


def load_runtime_state(path: Path | None = None) -> dict[str, Any]:
    path = path or resolve_runtime_state_path()
    if not path.exists():
        return {"updated_at": None, "sessions": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"updated_at": None, "sessions": {}}
    if not isinstance(payload, dict):
        return {"updated_at": None, "sessions": {}}
    sessions = payload.get("sessions")
    return {
        "updated_at": payload.get("updated_at"),
        "sessions": sessions if isinstance(sessions, dict) else {},
    }


def upsert_runtime_session(
    session_hint: str,
    payload: dict[str, Any],
    *,
    path: Path | None = None,
) -> dict[str, Any]:
    path = path or resolve_runtime_state_path()
    state = load_runtime_state(path)
    state["sessions"][session_hint] = payload
    state["updated_at"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    _atomic_write_json(state, path)
    return state


def remove_runtime_session(session_hint: str, *, path: Path | None = None) -> dict[str, Any]:
    path = path or resolve_runtime_state_path()
    state = load_runtime_state(path)
    state["sessions"].pop(session_hint, None)
    state["updated_at"] = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    _atomic_write_json(state, path)
    return state
