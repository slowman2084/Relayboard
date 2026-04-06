#!/usr/bin/env python3
"""Publish a compact live-hook status file for the whiteboard UI."""

from __future__ import annotations

import json
import os
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
EVENTS_PATH = DATA_DIR / "events.ndjson"
MANIFEST_DIR = DATA_DIR / "manifests"
HOOK_STATUS_PATH = DATA_DIR / "hook_status.json"

LIVE_TOOLS = {
    "codex-cli": {
        "display_name": "Codex CLI",
        "config_path": Path.home() / ".codex" / "config.toml",
        "hooks_path": Path.home() / ".codex" / "hooks.json",
        "feature_flag": "codex_hooks",
    },
    "claude-code": {
        "display_name": "Claude Code",
        "config_path": Path.home() / ".claude" / "settings.json",
        "hooks_path": Path.home() / ".claude" / "settings.json",
        "feature_flag": None,
    },
    "codebuddy-ide": {
        "display_name": "CodeBuddy IDE",
        "config_path": Path.home() / ".codebuddy" / "settings.json",
        "hooks_path": Path.home() / ".codebuddy" / "settings.json",
        "feature_flag": None,
    },
}

SMOKE_KEYWORDS = ("hook-smoke", "native-hook-smoke")
FINAL_STATUSES = {"done", "failed", "blocked", "error"}


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def render_json_text(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def atomic_write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        handle.write(render_json_text(payload))
        temp_path = Path(handle.name)
    os.replace(temp_path, path)


def read_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    payload = json.loads(raw)
    return payload if isinstance(payload, dict) else {}


def load_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    events: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            events.append(payload)
    return events


def codex_feature_enabled(path: Path) -> bool:
    if not path.exists():
        return False
    payload = tomllib.loads(path.read_text(encoding="utf-8"))
    return bool(payload.get("features", {}).get("codex_hooks"))


def hook_summary(path: Path) -> tuple[int, list[str]]:
    payload = read_json_file(path)
    hooks = payload.get("hooks", {})
    if not isinstance(hooks, dict):
        return 0, []

    event_names: list[str] = []
    group_count = 0
    for event_name, groups in hooks.items():
        if not isinstance(groups, list):
            continue
        event_names.append(event_name)
        group_count += sum(1 for group in groups if isinstance(group, dict))
    return group_count, sorted(event_names)


def summarize_event(event: dict[str, Any] | None) -> dict[str, Any] | None:
    if not event:
        return None
    return {
        "status": event.get("status"),
        "timestamp": event.get("timestamp"),
        "task_title": event.get("task_title"),
        "progress_text": event.get("progress_text"),
    }


def latest_event_for(tool_name: str, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    for event in reversed(events):
        if event.get("tool") == tool_name:
            return event
    return None


def latest_smoke_for(tool_name: str, events: list[dict[str, Any]]) -> dict[str, Any] | None:
    latest_any = None
    for event in reversed(events):
        if event.get("tool") != tool_name:
            continue
        title = str(event.get("task_title", "")).lower()
        if not any(keyword in title for keyword in SMOKE_KEYWORDS):
            continue
        if latest_any is None:
            latest_any = event
        if str(event.get("status", "")).lower() in FINAL_STATUSES:
            return event
    return latest_any


def managed_event_names(manifest: dict[str, Any]) -> list[str]:
    hooks = manifest.get("managed_hooks", {}).get("hooks", {})
    if not isinstance(hooks, dict):
        return []
    return sorted(hooks.keys())


def verification_status(manifest_exists: bool, latest_smoke: dict[str, Any] | None) -> str:
    if not manifest_exists:
        return "not_installed"
    if not latest_smoke:
        return "pending"
    final_status = str(latest_smoke.get("status", "")).lower()
    if final_status == "done":
        return "verified"
    if final_status in {"failed", "blocked", "error"}:
        return "failed"
    return "pending"


def installation_status(manifest_exists: bool, group_count: int, config_exists: bool) -> str:
    if manifest_exists and group_count > 0 and config_exists:
        return "installed"
    if manifest_exists:
        return "manifest_only"
    return "not_installed"


def build_tool_status(tool_name: str, events: list[dict[str, Any]]) -> dict[str, Any]:
    tool = LIVE_TOOLS[tool_name]
    manifest_path = MANIFEST_DIR / f"{tool_name}.user.json"
    manifest = read_json_file(manifest_path)
    manifest_exists = manifest_path.exists()

    config_path = Path(str(manifest.get("config_path") or tool["config_path"]))
    hooks_path = Path(str(manifest.get("hooks_path") or tool["hooks_path"]))
    backup_path = (
        Path(str(manifest["config_backup_path"]))
        if manifest.get("config_backup_path")
        else None
    )
    group_count, configured_event_names = hook_summary(hooks_path)
    latest_event = latest_event_for(tool_name, events)
    latest_smoke = latest_smoke_for(tool_name, events)

    feature_flag_name = tool["feature_flag"]
    feature_flag = {
        "name": feature_flag_name,
        "applicable": feature_flag_name is not None,
        "enabled": codex_feature_enabled(config_path) if feature_flag_name else None,
    }

    return {
        "tool": tool_name,
        "display_name": tool["display_name"],
        "scope": "user",
        "manifest_path": str(manifest_path),
        "manifest_exists": manifest_exists,
        "installation_status": installation_status(manifest_exists, group_count, config_path.exists()),
        "verification_status": verification_status(manifest_exists, latest_smoke),
        "config_path": str(config_path),
        "config_exists": config_path.exists(),
        "hooks_path": str(hooks_path),
        "hooks_exists": hooks_path.exists(),
        "backup_path": str(backup_path) if backup_path else None,
        "backup_exists": backup_path.exists() if backup_path else False,
        "managed_event_names": managed_event_names(manifest),
        "managed_group_count": sum(
            1
            for groups in manifest.get("managed_hooks", {}).get("hooks", {}).values()
            if isinstance(groups, list)
            for group in groups
            if isinstance(group, dict)
        ),
        "current_hook_group_count": group_count,
        "configured_event_names": configured_event_names,
        "feature_flag": feature_flag,
        "hooks_existed_before": manifest.get("hooks_existed_before"),
        "feature_enabled_before": manifest.get("feature_enabled_before"),
        "latest_event": summarize_event(latest_event),
        "latest_smoke": summarize_event(latest_smoke),
    }


def build_hook_status() -> dict[str, Any]:
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    events = load_events(EVENTS_PATH)
    tools = [build_tool_status(tool_name, events) for tool_name in LIVE_TOOLS]

    return {
        "generated_at": now,
        "summary": {
            "installed_tools": sum(1 for tool in tools if tool["installation_status"] == "installed"),
            "verified_tools": sum(1 for tool in tools if tool["verification_status"] == "verified"),
            "tracked_tools": len(tools),
        },
        "tools": tools,
    }


def write_hook_status(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or build_hook_status()
    atomic_write_json(payload, HOOK_STATUS_PATH)
    return payload


def main() -> int:
    write_hook_status()
    print(f"Wrote hook status to {HOOK_STATUS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
