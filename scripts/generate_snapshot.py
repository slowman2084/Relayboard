#!/usr/bin/env python3
"""Reduce append-only NDJSON events into an atomically published snapshot."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from zoneinfo import ZoneInfo
from zoneinfo import ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.collect_log_events import collect_log_events
from scripts.hook_event_bridge import codex_transcript_task_title
from scripts.hook_event_bridge import is_weak_task_title
from scripts.hook_event_bridge import summarize
from scripts.hook_event_bridge import transcript_title_candidate
from scripts.hook_event_bridge import trim_title_candidate

DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
EVENTS_PATH = DATA_DIR / "events.ndjson"
DERIVED_EVENTS_PATH = DATA_DIR / "derived_events.ndjson"
SNAPSHOT_PATH = DATA_DIR / "snapshot.json"
TASK_LANE_OVERRIDES_PATH = DATA_DIR / "task_lane_overrides.json"

CANONICAL_STATUS = {
    "todo": "TODO",
    "queued": "TODO",
    "planned": "TODO",
    "ready": "TODO",
    "backlog": "TODO",
    "doing": "DOING",
    "running": "DOING",
    "in_progress": "DOING",
    "working": "DOING",
    "review": "DOING",
    "qa": "DOING",
    "testing": "DOING",
    "verify": "DOING",
    "verifying": "DOING",
    "validate": "DOING",
    "validated": "DOING",
    "smoke": "DOING",
    "done": "DONE",
    "completed": "DONE",
    "blocked": "ATTENTION",
    "error": "ATTENTION",
    "failed": "ATTENTION",
}

TOOL_STATUS_ALIASES = {
    "codex-cli": {
        "reviewing": "review",
        "smoke_test": "smoke",
    },
    "claude-code": {
        "reviewing": "review",
        "smoke_test": "smoke",
    },
    "cursor": {
        "awaiting_review": "review",
    },
    "codebuddy": {
        "validation": "validate",
    },
}

READY_WINDOW = timedelta(days=7)
ENDED_AFTER = timedelta(days=30)
STALE_AFTER = timedelta(minutes=20)
ATTENTION_WINDOW = timedelta(minutes=30)
LOCAL_TIMEZONE_NAME = (
    os.environ.get("AGENTS_WHITEBOARD_TIMEZONE") or os.environ.get("TZ") or "Asia/Shanghai"
)
ATTENTION_REASON_PRIORITY = {
    "blocked": 0,
}
LIVE_RUNNING_SOURCE_KINDS = {"hook", "wrapper", "direct"}

RUNNING_RAW_STATUSES = {"doing", "running", "in_progress", "working"}
READY_RAW_STATUSES = {"todo", "queued", "planned", "ready", "backlog"}
VERIFY_RAW_STATUSES = {
    "review",
    "qa",
    "testing",
    "test",
    "verify",
    "verifying",
    "validate",
    "validated",
    "approve",
    "approval",
    "smoke",
}
ATTENTION_RAW_STATUSES = {"blocked", "error", "failed"}
HANDOFF_KEYWORDS = (
    "if you'd like",
    "if you want",
    "if you prefer",
    "let me know",
    "please confirm",
    "please choose",
    "choose one",
    "choose between",
    "next step",
    "review this",
    "take a look",
    "verify",
    "validation",
    "approval",
    "如果你愿意",
    "如果你想",
    "如果需要",
    "告诉我",
    "请确认",
    "请你确认",
    "请选择",
    "你可以选",
    "二选一",
    "下一步我可以",
    "待你确认",
    "待你处理",
    "验收",
    "验证",
    "确认",
    "如果よければ",
    "必要なら",
    "確認してください",
    "選んでください",
    "次にできます",
    "レビュー",
    "確認待ち",
)
EXPLICIT_COMPLETION_KEYWORDS = (
    "finished",
    "completed",
    "done",
    "shipped",
    "published",
    "delivered",
    "已写完",
    "写完",
    "已经写完",
    "已完成",
    "完成了",
    "改完",
    "已经改完",
    "已交付",
    "已发布",
    "写好了",
    "追平",
    "書き終え",
    "完了",
    "仕上げ",
    "公開",
)
LOW_SIGNAL_PROGRESS_EXACT = {
    "",
    "prompt submitted.",
    "prompt submitted",
    "assistant response recorded.",
    "assistant response recorded",
    "task completed from codex transcript.",
    "task completed from codex transcript",
    "ready when you are.",
    "ready when you are",
    "a",
    "b",
    "c",
    "ok",
    "okay",
    "好的",
    "可以",
}


@dataclass
class Event:
    event_id: str
    tool: str
    project_path: str
    session_hint: str
    task_title: str
    raw_status: str
    progress_text: str
    source_kind: str
    timestamp: datetime

    @property
    def canonical_status(self) -> str:
        return CANONICAL_STATUS.get(self.raw_status.lower(), "TODO")

    @property
    def normalized_raw_status(self) -> str:
        return self.raw_status.lower()

    @property
    def task_key(self) -> str:
        normalized_title = "".join(
            ch.lower() if ch.isalnum() else "-" for ch in self.task_title.strip()
        )
        normalized_title = "-".join(filter(None, normalized_title.split("-")))
        identity = self.session_hint or normalized_title or self.event_id
        return "::".join([self.tool, self.project_path, identity])


def load_lane_overrides(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(payload, dict):
        return {}
    overrides: dict[str, dict[str, str]] = {}
    for task_key, raw_override in payload.items():
        if not isinstance(task_key, str) or not isinstance(raw_override, dict):
            continue
        display_lane = raw_override.get("display_lane")
        updated_at = raw_override.get("updated_at")
        if not isinstance(display_lane, str) or not isinstance(updated_at, str):
            continue
        overrides[task_key] = {
            "display_lane": display_lane,
            "updated_at": updated_at,
            "source": str(raw_override.get("source", "manual")),
        }
    return overrides


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def ingest_event_payload(
    payload: dict[str, Any],
    *,
    seen_event_ids: set[str],
    title_cache: dict[str, str | None],
) -> Event | None:
    event = Event(
        event_id=payload["event_id"],
        tool=payload["tool"],
        project_path=payload["project_path"],
        session_hint=payload.get("session_hint", ""),
        task_title=payload["task_title"],
        raw_status=payload["status"],
        progress_text=payload.get("progress_text", ""),
        source_kind=str(payload.get("source_kind", "direct")),
        timestamp=parse_timestamp(payload["timestamp"]),
    )

    if event.tool.lower() == "codex-cli" and is_weak_task_title(event.task_title):
        session_hint = event.session_hint
        if session_hint not in title_cache:
            title_cache[session_hint] = codex_transcript_task_title(session_hint)
        enriched_title = title_cache.get(session_hint)
        if enriched_title:
            event.task_title = enriched_title

    if event.event_id in seen_event_ids:
        return None
    seen_event_ids.add(event.event_id)
    return event


def load_event_paths(paths: list[Path]) -> tuple[list[Event], list[str]]:
    events: list[Event] = []
    seen_event_ids: set[str] = set()
    errors: list[str] = []
    title_cache: dict[str, str | None] = {}

    for path in paths:
        if not path.exists():
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
                event = ingest_event_payload(
                    payload,
                    seen_event_ids=seen_event_ids,
                    title_cache=title_cache,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{path}:{lineno}: {exc}")
                continue
            if event is None:
                continue
            events.append(event)

    events.sort(key=lambda event: event.timestamp)
    return events, errors


def load_events(path: Path) -> tuple[list[Event], list[str]]:
    if not path.exists():
        return [], [f"Missing events log: {path}"]
    return load_event_paths([path])


def age_bucket(now: datetime, event_time: datetime) -> tuple[str, str]:
    age = now - event_time
    minutes = int(age.total_seconds() // 60)
    if minutes < 5:
        return "fresh", f"{minutes}m ago"
    if age >= STALE_AFTER:
        return "stale", f"{minutes}m ago"
    return "aging", f"{minutes}m ago"


def priority_for(status: str, raw_status: str, freshness: str) -> int:
    normalized_raw_status = raw_status.lower()
    if normalized_raw_status in {"blocked", "error", "failed"}:
        return 0
    if status == "ATTENTION":
        return 1
    if status == "DOING":
        return 2 if freshness == "stale" else 3
    if status == "TODO":
        return 4
    if status == "DONE":
        return 5
    return 9


def normalize_raw_status(tool: str, raw_status: str) -> str:
    normalized = raw_status.lower()
    aliases = TOOL_STATUS_ALIASES.get(tool.lower(), {})
    return aliases.get(normalized, normalized)


def infer_workflow_stage(
    tool: str,
    raw_status: str,
    canonical_status: str,
    task_title: str,
    progress_text: str,
) -> str:
    normalized_raw_status = normalize_raw_status(tool, raw_status)
    if normalized_raw_status in WORKFLOW_STAGE_BY_RAW_STATUS:
        return WORKFLOW_STAGE_BY_RAW_STATUS[normalized_raw_status]

    haystack = f"{task_title} {progress_text} {raw_status}".lower()
    if any(keyword in haystack for keyword in VERIFY_KEYWORDS):
        return "VERIFY"

    return DEFAULT_WORKFLOW_STAGE.get(canonical_status, "READY")


def display_lane_for(canonical_status: str, workflow_stage: str) -> str:
    if canonical_status == "ATTENTION":
        return "ATTENTION"
    return workflow_stage


def attention_reason_for(status: str, raw_status: str, freshness: str) -> str | None:
    normalized_raw_status = raw_status.lower()
    if normalized_raw_status in {"blocked", "error", "failed"}:
        return "blocked"
    if status == "ATTENTION" and freshness == "stale":
        return "stale"
    return None


def attention_reason_priority(reason: str | None) -> int:
    if reason is None:
        return 99
    return ATTENTION_REASON_PRIORITY.get(reason, 98)


def attention_reason_counts(tasks: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"blocked": 0}
    for task in tasks:
        reason = task.get("attention_reason")
        if reason in counts:
            counts[reason] += 1
    return counts


def text_haystack(*parts: str | None) -> str:
    return " ".join(part for part in parts if part).lower()


def normalize_text(value: str | None) -> str:
    return " ".join(str(value or "").split()).strip()


def local_timezone() -> Any:
    try:
        return ZoneInfo(LOCAL_TIMEZONE_NAME)
    except ZoneInfoNotFoundError:
        return UTC


def parse_optional_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    return parse_timestamp(value)


def local_day(value: datetime, tzinfo: Any) -> date:
    return value.astimezone(tzinfo).date()


def is_same_local_day(left: datetime, right: datetime, tzinfo: Any) -> bool:
    return local_day(left, tzinfo) == local_day(right, tzinfo)


def looks_like_waiting_for_user(task: dict[str, Any]) -> bool:
    haystack = text_haystack(task.get("task_title"), task.get("progress_text"))
    return any(keyword in haystack for keyword in HANDOFF_KEYWORDS)


def looks_like_explicit_completion(task: dict[str, Any]) -> bool:
    haystack = text_haystack(task.get("task_title"), task.get("progress_text"))
    return any(keyword in haystack for keyword in EXPLICIT_COMPLETION_KEYWORDS)


def progress_payload_text(progress_text: str | None) -> str:
    text = normalize_text(progress_text)
    if not text:
        return ""
    lower_text = text.lower()
    if lower_text.startswith("prompt submitted:"):
        return text.split(":", 1)[1].strip()
    return text


def candidate_title_from_progress_text(progress_text: str | None) -> str | None:
    payload = progress_payload_text(progress_text)
    if not payload:
        return None
    candidate = transcript_title_candidate(payload)
    if candidate:
        return candidate
    trimmed = trim_title_candidate(payload)
    if not trimmed or is_weak_task_title(trimmed):
        return None
    return summarize(trimmed)


def is_low_signal_progress_text(progress_text: str | None, *, task_title: str | None = None) -> bool:
    normalized = normalize_text(progress_text).lower()
    if normalized in LOW_SIGNAL_PROGRESS_EXACT:
        return True
    payload = progress_payload_text(progress_text)
    trimmed_payload = trim_title_candidate(payload) if payload else ""
    if not trimmed_payload:
        return True
    normalized_payload = normalize_text(trimmed_payload).lower()
    if task_title and normalized_payload == normalize_text(trim_title_candidate(task_title)).lower():
        return True
    if normalized.startswith("prompt submitted:") and is_weak_task_title(trimmed_payload):
        return True
    if re.fullmatch(r"[0-9]+", normalized_payload):
        return True
    if is_weak_task_title(trimmed_payload) and re.fullmatch(r"[a-z]", normalized_payload):
        return True
    return False


def is_live_source_kind(source_kind: str | None) -> bool:
    return str(source_kind or "direct") in LIVE_RUNNING_SOURCE_KINDS


def is_live_running_source(task: dict[str, Any]) -> bool:
    return is_live_source_kind(task.get("source_kind", "direct"))


def task_has_live_event_today(task: dict[str, Any]) -> bool:
    return bool(task.get("has_live_event_today"))


def task_is_recent(task: dict[str, Any], now: datetime) -> bool:
    return now - parse_timestamp(task["timestamp"]) <= READY_WINDOW


def task_is_currently_running(task: dict[str, Any], now: datetime) -> bool:
    latest_live_running_at = parse_optional_timestamp(task.get("latest_live_running_timestamp"))
    if latest_live_running_at is None:
        return False
    if now - latest_live_running_at >= STALE_AFTER:
        return False
    latest_stop_at = parse_optional_timestamp(task.get("latest_stop_timestamp"))
    return latest_stop_at is None or latest_stop_at < latest_live_running_at


def task_should_wait_for_user(task: dict[str, Any]) -> bool:
    raw_status = task["normalized_raw_status"]
    if raw_status in VERIFY_RAW_STATUSES:
        return True
    if looks_like_waiting_for_user(task):
        return True
    return not looks_like_explicit_completion(task)


def preferred_task_title(
    existing_title: str | None,
    next_title: str | None,
    *,
    fallback_progress_text: str | None = None,
) -> str:
    existing = existing_title or ""
    incoming = next_title or ""
    fallback = candidate_title_from_progress_text(fallback_progress_text) or ""
    if incoming and not is_weak_task_title(incoming):
        return incoming
    if existing and not is_weak_task_title(existing):
        return existing
    if fallback and not is_weak_task_title(fallback):
        return fallback
    return incoming or existing or fallback


def preferred_progress_text(
    existing_progress: str | None,
    next_progress: str | None,
    *,
    task_title: str,
) -> str:
    existing = existing_progress or ""
    incoming = next_progress or ""
    if not incoming:
        return existing
    if existing and is_low_signal_progress_text(incoming, task_title=task_title):
        if not is_low_signal_progress_text(existing, task_title=task_title):
            return existing
    return incoming


def task_is_low_signal_derived(task: dict[str, Any]) -> bool:
    if is_live_source_kind(task.get("source_kind")) or task_has_live_event_today(task):
        return False
    if not is_weak_task_title(task.get("task_title")):
        return False
    return is_low_signal_progress_text(task.get("progress_text"), task_title=task.get("task_title"))


def active_manual_lane_override(
    task: dict[str, Any], lane_overrides: dict[str, dict[str, str]]
) -> dict[str, str] | None:
    override = lane_overrides.get(task["task_key"])
    if not override:
        return None
    try:
        override_updated_at = parse_timestamp(override["updated_at"])
    except Exception:  # noqa: BLE001
        return None
    task_updated_at = parse_timestamp(task["timestamp"])
    if override_updated_at < task_updated_at:
        return None
    if override.get("display_lane") not in {"DONE"}:
        return None
    return override


def workflow_stage_for(
    task: dict[str, Any],
    now: datetime,
    *,
    local_tz: Any,
    lane_overrides: dict[str, dict[str, str]] | None = None,
) -> tuple[str, str | None, dict[str, str] | None]:
    raw_status = task["normalized_raw_status"]
    manual_override = active_manual_lane_override(task, lane_overrides or {})
    if manual_override:
        return "DONE", "manual", manual_override
    last_updated_at = parse_timestamp(task["timestamp"])
    if now - last_updated_at >= ENDED_AFTER:
        return "DONE", "inactive", None
    if raw_status in ATTENTION_RAW_STATUSES:
        if now - last_updated_at <= ATTENTION_WINDOW:
            return "ATTENTION", None, None
    if task_is_currently_running(task, now):
        return "RUNNING", None, None

    has_live_event_today = task_has_live_event_today(task)
    recent_enough = task_is_recent(task, now)
    if task_is_low_signal_derived(task):
        return "HIDDEN", "low_signal", None

    if has_live_event_today:
        if task_should_wait_for_user(task):
            return "VERIFY", None, None
        return "DONE", None, None

    if recent_enough:
        if raw_status in READY_RAW_STATUSES | RUNNING_RAW_STATUSES | VERIFY_RAW_STATUSES:
            return "READY", None, None
        if task["canonical_status"] in {"TODO", "DOING"}:
            return "READY", None, None
        if raw_status in ATTENTION_RAW_STATUSES:
            return "READY", "aged_attention", None
        if not looks_like_explicit_completion(task):
            return "READY", None, None
        return "DONE", None, None

    if looks_like_explicit_completion(task):
        return "DONE", None, None
    if parse_timestamp(task["started_at"]) <= last_updated_at and not is_same_local_day(
        last_updated_at,
        now,
        local_tz,
    ):
        return "HIDDEN", "aged_out", None
    return "HIDDEN", "aged_out", None


def sort_priority_for(task: dict[str, Any]) -> int:
    lane = task["display_lane"]
    if lane == "ATTENTION":
        return 0
    if lane == "RUNNING":
        return 1
    if lane == "VERIFY":
        return 2
    if lane == "READY":
        return 3
    if lane == "HIDDEN":
        return 8
    return 4


def reduce_events(
    events: list[Event],
    *,
    now: datetime | None = None,
    local_tz: Any | None = None,
    lane_overrides: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    if now is None:
        now = datetime.now(UTC)
    if local_tz is None:
        local_tz = local_timezone()
    if lane_overrides is None:
        lane_overrides = load_lane_overrides(TASK_LANE_OVERRIDES_PATH)
    tasks: dict[str, dict[str, Any]] = {}

    for event in events:
        freshness, age_label = age_bucket(now, event.timestamp)
        existing = tasks.get(event.task_key)
        started_at = existing["started_at"] if existing else event.timestamp.isoformat().replace("+00:00", "Z")
        normalized_raw_status = normalize_raw_status(event.tool, event.raw_status)
        is_live_event = is_live_source_kind(event.source_kind)
        task_title = preferred_task_title(
            existing.get("task_title") if existing else "",
            event.task_title,
            fallback_progress_text=event.progress_text,
        )
        progress_text = preferred_progress_text(
            existing.get("progress_text") if existing else "",
            event.progress_text,
            task_title=task_title,
        )
        tasks[event.task_key] = {
            "task_key": event.task_key,
            "event_id": event.event_id,
            "tool": event.tool,
            "project_path": event.project_path,
            "source_kind": event.source_kind,
            "task_title": task_title,
            "canonical_status": event.canonical_status,
            "raw_status": event.raw_status,
            "normalized_raw_status": normalized_raw_status,
            "progress_text": progress_text,
            "started_at": started_at,
            "timestamp": event.timestamp.isoformat().replace("+00:00", "Z"),
            "last_update_age": age_label,
            "freshness": freshness,
            "has_live_event_today": (
                existing["has_live_event_today"] if existing else False
            )
            or (is_live_event and is_same_local_day(event.timestamp, now, local_tz)),
            "latest_live_timestamp": (
                event.timestamp.isoformat().replace("+00:00", "Z")
                if is_live_event
                else existing.get("latest_live_timestamp") if existing else None
            ),
            "latest_live_raw_status": (
                normalized_raw_status
                if is_live_event
                else existing.get("latest_live_raw_status") if existing else None
            ),
            "latest_live_running_timestamp": (
                event.timestamp.isoformat().replace("+00:00", "Z")
                if is_live_event and normalized_raw_status in RUNNING_RAW_STATUSES
                else existing.get("latest_live_running_timestamp") if existing else None
            ),
            "latest_stop_timestamp": (
                event.timestamp.isoformat().replace("+00:00", "Z")
                if normalized_raw_status not in RUNNING_RAW_STATUSES
                else existing.get("latest_stop_timestamp") if existing else None
            ),
        }

    for task in tasks.values():
        workflow_stage, done_reason, manual_override = workflow_stage_for(
            task,
            now,
            local_tz=local_tz,
            lane_overrides=lane_overrides,
        )
        display_lane = workflow_stage
        risk_badges: list[str] = []
        if task["normalized_raw_status"] in ATTENTION_RAW_STATUSES:
            risk_badges.append("blocked")
        attention_reason = (
            "blocked"
            if display_lane == "ATTENTION" and task["normalized_raw_status"] in ATTENTION_RAW_STATUSES
            else None
        )

        task["workflow_stage"] = workflow_stage
        task["display_lane"] = display_lane
        task["done_reason"] = done_reason
        task["manual_lane_override"] = manual_override["display_lane"] if manual_override else None
        task["attention_reason"] = attention_reason
        task["risk_badges"] = risk_badges
        task["sort_priority"] = sort_priority_for(task)

    grouped = {
        "needs_attention": [task for task in tasks.values() if task["display_lane"] == "ATTENTION"],
        "in_progress": [task for task in tasks.values() if task["display_lane"] in {"READY", "RUNNING", "VERIFY"}],
        "recently_done": [task for task in tasks.values() if task["display_lane"] == "DONE"],
    }
    workflow_lanes = {
        "attention": [task for task in tasks.values() if task["display_lane"] == "ATTENTION"],
        "ready": [task for task in tasks.values() if task["display_lane"] == "READY"],
        "running": [task for task in tasks.values() if task["display_lane"] == "RUNNING"],
        "verify": [task for task in tasks.values() if task["display_lane"] == "VERIFY"],
        "done": [task for task in tasks.values() if task["display_lane"] == "DONE"],
    }

    grouped["needs_attention"].sort(
        key=lambda task: (
            task["sort_priority"],
            attention_reason_priority(task["attention_reason"]),
            task["timestamp"],
        )
    )
    grouped["in_progress"].sort(key=lambda task: (task["sort_priority"], task["timestamp"]))
    grouped["recently_done"].sort(key=lambda task: task["timestamp"], reverse=True)
    workflow_lanes["attention"].sort(
        key=lambda task: (
            task["sort_priority"],
            attention_reason_priority(task["attention_reason"]),
            task["timestamp"],
        )
    )
    workflow_lanes["ready"].sort(key=lambda task: (task["sort_priority"], task["timestamp"]))
    workflow_lanes["running"].sort(key=lambda task: (task["sort_priority"], task["timestamp"]))
    workflow_lanes["verify"].sort(key=lambda task: (task["sort_priority"], task["timestamp"]))
    workflow_lanes["done"].sort(key=lambda task: task["timestamp"], reverse=True)

    ordered = grouped["needs_attention"] + grouped["in_progress"] + grouped["recently_done"]

    system_state = "ready"
    if not events:
        system_state = "no_tools_connected"
    elif not any(workflow_lanes[lane] for lane in ("attention", "ready", "running", "verify")):
        system_state = "no_tasks"

    newest_event = max((event.timestamp for event in events), default=None)
    oldest_attention = min(
        (parse_timestamp(task["timestamp"]) for task in grouped["needs_attention"]),
        default=None,
    )

    return {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "system_state": system_state,
        "summary": {
            "needs_attention": len(grouped["needs_attention"]),
            "in_progress": len(grouped["in_progress"]),
            "recently_done": len(grouped["recently_done"]),
            "total": len(ordered),
            "attention_breakdown": attention_reason_counts(grouped["needs_attention"]),
            "workflow_counts": {
                "attention": len(workflow_lanes["attention"]),
                "ready": len(workflow_lanes["ready"]),
                "running": len(workflow_lanes["running"]),
                "verify": len(workflow_lanes["verify"]),
                "done": len(workflow_lanes["done"]),
            },
        },
        "board_health": {
            "generated_age": age_bucket(now, now)[1],
            "newest_event_age": age_bucket(now, newest_event)[1] if newest_event else None,
            "oldest_attention_age": age_bucket(now, oldest_attention)[1] if oldest_attention else None,
            "active_tasks": len(grouped["needs_attention"]) + len(grouped["in_progress"]),
        },
        "tasks": grouped,
        "workflow_lanes": workflow_lanes,
    }


def atomic_write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        temp_path = Path(handle.name)
    os.replace(temp_path, path)


def main() -> int:
    collector_errors: list[str] = []
    try:
        collect_log_events()
    except Exception as exc:  # noqa: BLE001
        collector_errors.append(f"log collector: {exc}")

    events, errors = load_event_paths([EVENTS_PATH, DERIVED_EVENTS_PATH])
    errors.extend(collector_errors)
    snapshot = reduce_events(events)
    if errors:
        snapshot["system_state"] = "partial_ingestion"
        snapshot["ingestion_errors"] = errors
    atomic_write_json(snapshot, SNAPSHOT_PATH)
    try:
        from scripts.generate_hook_status import write_hook_status

        write_hook_status()
    except Exception as exc:  # noqa: BLE001
        print(f"Warning: failed to refresh hook status: {exc}", file=sys.stderr)
    print(f"Wrote snapshot to {SNAPSHOT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
