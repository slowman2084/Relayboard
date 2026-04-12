#!/usr/bin/env python3
"""Reduce append-only NDJSON events into an atomically published snapshot."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.hook_event_bridge import codex_transcript_task_title
from scripts.hook_event_bridge import is_weak_task_title
from scripts.decision_store import DecisionRequest
from scripts.decision_store import DecisionResponse
from scripts.decision_store import load_decision_requests
from scripts.decision_store import load_decision_responses
from scripts.human_todo import HumanTodo
from scripts.human_todo import load_human_todos
from scripts.task_keys import build_task_key

DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
EVENTS_PATH = DATA_DIR / "events.ndjson"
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
ATTENTION_REASON_PRIORITY = {
    "blocked": 0,
}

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


@dataclass
class Event:
    event_id: str
    tool: str
    project_path: str
    session_hint: str
    task_title: str
    raw_status: str
    progress_text: str
    timestamp: datetime

    @property
    def canonical_status(self) -> str:
        return CANONICAL_STATUS.get(self.raw_status.lower(), "TODO")

    @property
    def normalized_raw_status(self) -> str:
        return self.raw_status.lower()

    @property
    def task_key(self) -> str:
        return build_task_key(
            self.tool,
            self.project_path,
            self.session_hint,
            self.task_title,
            self.event_id,
        )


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


def is_weak_resume_progress(progress_text: str) -> bool:
    normalized = (progress_text or "").strip()
    if normalized == "Prompt submitted.":
        return True
    prefix = "Prompt submitted: "
    if not normalized.startswith(prefix):
        return False
    prompt = normalized[len(prefix) :].strip()
    return is_weak_task_title(prompt)


def load_events(path: Path) -> tuple[list[Event], list[str]]:
    events: list[Event] = []
    seen_event_ids: set[str] = set()
    errors: list[str] = []
    title_cache: dict[str, str | None] = {}

    if not path.exists():
        return events, [f"Missing events log: {path}"]

    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            event = Event(
                event_id=payload["event_id"],
                tool=payload["tool"],
                project_path=payload["project_path"],
                session_hint=payload.get("session_hint", ""),
                task_title=payload["task_title"],
                raw_status=payload["status"],
                progress_text=payload.get("progress_text", ""),
                timestamp=parse_timestamp(payload["timestamp"]),
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Line {lineno}: {exc}")
            continue

        if event.tool.lower() == "codex-cli" and is_weak_task_title(event.task_title):
            session_hint = event.session_hint
            if session_hint not in title_cache:
                title_cache[session_hint] = codex_transcript_task_title(session_hint)
            enriched_title = title_cache.get(session_hint)
            if enriched_title:
                event.task_title = enriched_title

        if event.event_id in seen_event_ids:
            continue
        seen_event_ids.add(event.event_id)
        events.append(event)

    events.sort(key=lambda event: event.timestamp)
    return events, errors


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


def looks_like_waiting_for_user(task: dict[str, Any]) -> bool:
    haystack = text_haystack(task.get("task_title"), task.get("progress_text"))
    return any(keyword in haystack for keyword in HANDOFF_KEYWORDS)


def looks_like_explicit_completion(task: dict[str, Any]) -> bool:
    haystack = text_haystack(task.get("task_title"), task.get("progress_text"))
    return any(keyword in haystack for keyword in EXPLICIT_COMPLETION_KEYWORDS)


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
    lane_overrides: dict[str, dict[str, str]] | None = None,
) -> tuple[str, str | None, dict[str, str] | None]:
    raw_status = task["normalized_raw_status"]
    manual_override = active_manual_lane_override(task, lane_overrides or {})
    last_updated_at = parse_timestamp(task["timestamp"])
    if task.get("source_kind") == "human_todo_file":
        if raw_status in ATTENTION_RAW_STATUSES:
            return "ATTENTION", None, None
        if raw_status == "done":
            return "DONE", None, None
        return "READY", None, None
    if raw_status in ATTENTION_RAW_STATUSES:
        if manual_override:
            return "DONE", "manual", manual_override
        return "ATTENTION", None, None
    if manual_override:
        return "DONE", "manual", manual_override
    pending_decision = task.get("pending_decision")
    if pending_decision:
        decision_timestamp = parse_timestamp(pending_decision["timestamp"])
        if decision_timestamp >= last_updated_at:
            return "VERIFY", None, None
    resolved_decision = task.get("resolved_decision")
    if resolved_decision:
        decision_timestamp = parse_timestamp(resolved_decision["timestamp"])
        if decision_timestamp >= last_updated_at:
            return "READY", None, None
    if now - last_updated_at >= ENDED_AFTER:
        return "DONE", "inactive", None
    if raw_status in VERIFY_RAW_STATUSES:
        return "VERIFY", None, None
    if looks_like_waiting_for_user(task):
        return "VERIFY", None, None
    if raw_status in RUNNING_RAW_STATUSES or task["canonical_status"] == "DOING":
        return "RUNNING", None, None
    if raw_status in READY_RAW_STATUSES or task["canonical_status"] == "TODO":
        return "READY", None, None
    started_at = parse_timestamp(task["started_at"])
    if now - started_at <= READY_WINDOW or not looks_like_explicit_completion(task):
        return "READY", None, None
    return "READY", None, None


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
    return 4


def _option_title_lookup(request: DecisionRequest) -> dict[str, str]:
    return {option.id: option.title for option in request.options}


def _decision_summary_text(request: DecisionRequest, response: DecisionResponse | None) -> str:
    if response:
        selected_title = response.selected_title or _option_title_lookup(request).get(
            response.selected_option_id, response.selected_option_id
        )
        return f"Choice selected: {selected_title}".strip()
    return request.question


def _base_task_payload(
    *,
    now: datetime,
    task_key: str,
    tool: str,
    project_path: str,
    task_title: str,
    canonical_status: str,
    raw_status: str,
    progress_text: str,
    timestamp: datetime,
) -> dict[str, Any]:
    freshness, age_label = age_bucket(now, timestamp)
    iso_timestamp = timestamp.isoformat().replace("+00:00", "Z")
    return {
        "task_key": task_key,
        "event_id": f"synthetic::{task_key}",
        "tool": tool,
        "project_path": project_path,
        "task_title": task_title,
        "canonical_status": canonical_status,
        "raw_status": raw_status,
        "normalized_raw_status": normalize_raw_status(tool, raw_status),
        "progress_text": progress_text,
        "started_at": iso_timestamp,
        "timestamp": iso_timestamp,
        "last_update_age": age_label,
        "freshness": freshness,
        "source_kind": "decision_request",
        "owner_type": "ai",
        "collaboration_kind": "solo",
        "linked_human_count": 0,
        "linked_ai_count": 0,
    }


def _decision_counts(tasks: dict[str, dict[str, Any]], now: datetime) -> dict[str, int]:
    pending = 0
    resolved_today = 0
    for task in tasks.values():
        if task.get("decision_state") == "pending":
            pending += 1
            continue
        resolved = task.get("resolved_decision")
        if resolved and parse_timestamp(resolved["timestamp"]).date() == now.date():
            resolved_today += 1
    return {
        "pending": pending,
        "resolved_today": resolved_today,
    }


def apply_decision_state(
    tasks: dict[str, dict[str, Any]],
    requests: list[DecisionRequest],
    responses: list[DecisionResponse],
    now: datetime,
) -> None:
    latest_requests_by_id: dict[str, DecisionRequest] = {}
    latest_responses_by_request_id: dict[str, DecisionResponse] = {}
    for request in requests:
        latest_requests_by_id[request.request_id] = request
    for response in responses:
        latest_responses_by_request_id[response.request_id] = response

    for task in tasks.values():
        task["decision_state"] = "none"
        task["decision_request_id"] = None
        task["pending_decision"] = None
        task["resolved_decision"] = None

    for request_id, request in latest_requests_by_id.items():
        response = latest_responses_by_request_id.get(request_id)
        task_key = request.task_key
        task = tasks.get(task_key)
        task_timestamp = parse_timestamp(task["timestamp"]) if task else None
        if task is None:
            raw_status = "ready" if response else "verify"
            task = _base_task_payload(
                now=now,
                task_key=task_key,
                tool=request.tool,
                project_path=request.project_path,
                task_title=request.task_title,
                canonical_status="TODO",
                raw_status=raw_status,
                progress_text=_decision_summary_text(request, response),
                timestamp=response.timestamp if response else request.timestamp,
            )
            tasks[task_key] = task
            task_timestamp = parse_timestamp(task["timestamp"])

        request_payload = request.snapshot_payload()
        task["decision_request_id"] = request.request_id
        if response is None:
            if task_timestamp and task_timestamp > request.timestamp:
                continue
            task["decision_state"] = "pending"
            task["pending_decision"] = request_payload
            task["resolved_decision"] = None
            request_timestamp = request.timestamp.isoformat().replace("+00:00", "Z")
            if parse_timestamp(task["timestamp"]) <= request.timestamp:
                task["progress_text"] = request.question
                task["timestamp"] = request_timestamp
                task["last_update_age"] = age_bucket(now, request.timestamp)[1]
                task["freshness"] = age_bucket(now, request.timestamp)[0]
            continue

        selected_title = response.selected_title or _option_title_lookup(request).get(
            response.selected_option_id, response.selected_option_id
        )
        if task_timestamp and task_timestamp > response.timestamp:
            continue
        task["decision_state"] = "resolved"
        task["pending_decision"] = None
        task["resolved_decision"] = {
            **response.snapshot_payload(),
            "selected_title": selected_title,
            "question": request.question,
            "blocking_mode": request.blocking_mode,
        }
        if parse_timestamp(task["timestamp"]) <= response.timestamp:
            task["progress_text"] = f"Choice selected: {selected_title}".strip()
            task["timestamp"] = response.timestamp.isoformat().replace("+00:00", "Z")
            task["last_update_age"] = age_bucket(now, response.timestamp)[1]
            task["freshness"] = age_bucket(now, response.timestamp)[0]


def apply_human_todos(
    tasks: dict[str, dict[str, Any]],
    human_todos: list[HumanTodo],
    now: datetime,
) -> None:
    for item in human_todos:
        freshness, age_label = age_bucket(now, item.timestamp)
        canonical_status = CANONICAL_STATUS.get(item.raw_status.lower(), "TODO")
        iso_timestamp = item.timestamp.isoformat().replace("+00:00", "Z")
        tasks[item.task_key] = {
            "task_key": item.task_key,
            "event_id": f"human::{item.line_number}",
            "tool": "human",
            "project_path": item.project_path,
            "task_title": item.title,
            "canonical_status": canonical_status,
            "raw_status": item.raw_status,
            "normalized_raw_status": normalize_raw_status("human", item.raw_status),
            "progress_text": item.progress_text,
            "started_at": iso_timestamp,
            "timestamp": iso_timestamp,
            "last_update_age": age_label,
            "freshness": freshness,
            "source_kind": "human_todo_file",
            "owner_type": "human",
            "collaboration_kind": "solo",
            "linked_human_count": 0,
            "linked_ai_count": 0,
            "group_label": item.group_label,
            "progress_percent": item.progress_percent,
            "source_path": item.source_path,
            "source_line": item.line_number,
        }


def annotate_task_relationships(tasks: dict[str, dict[str, Any]]) -> None:
    by_project: dict[str, list[dict[str, Any]]] = {}
    for task in tasks.values():
        task["owner_type"] = task.get("owner_type") or "ai"
        task["collaboration_kind"] = "solo"
        task["linked_human_count"] = 0
        task["linked_ai_count"] = 0
        by_project.setdefault(task["project_path"], []).append(task)

    for project_tasks in by_project.values():
        human_tasks = [task for task in project_tasks if task.get("owner_type") == "human"]
        ai_tasks = [task for task in project_tasks if task.get("owner_type") != "human"]
        if not human_tasks or not ai_tasks:
            continue
        for task in human_tasks:
            task["collaboration_kind"] = "shared"
            task["linked_ai_count"] = len(ai_tasks)
        for task in ai_tasks:
            task["collaboration_kind"] = "shared"
            task["linked_human_count"] = len(human_tasks)


def reduce_events(
    events: list[Event],
    *,
    now: datetime | None = None,
    lane_overrides: dict[str, dict[str, str]] | None = None,
    decision_requests: list[DecisionRequest] | None = None,
    decision_responses: list[DecisionResponse] | None = None,
    human_todos: list[HumanTodo] | None = None,
) -> dict[str, Any]:
    if now is None:
        now = datetime.now(UTC)
    if lane_overrides is None:
        lane_overrides = load_lane_overrides(TASK_LANE_OVERRIDES_PATH)
    tasks: dict[str, dict[str, Any]] = {}

    for event in events:
        freshness, age_label = age_bucket(now, event.timestamp)
        existing = tasks.get(event.task_key)
        if (
            existing
            and existing["canonical_status"] == "DONE"
            and event.canonical_status == "DOING"
            and is_weak_resume_progress(event.progress_text)
        ):
            continue
        started_at = existing["started_at"] if existing else event.timestamp.isoformat().replace("+00:00", "Z")
        tasks[event.task_key] = {
            "task_key": event.task_key,
            "event_id": event.event_id,
            "tool": event.tool,
            "project_path": event.project_path,
            "task_title": event.task_title,
            "canonical_status": event.canonical_status,
            "raw_status": event.raw_status,
            "normalized_raw_status": normalize_raw_status(event.tool, event.raw_status),
            "progress_text": event.progress_text,
            "started_at": started_at,
            "timestamp": event.timestamp.isoformat().replace("+00:00", "Z"),
            "last_update_age": age_label,
            "freshness": freshness,
            "source_kind": "event",
            "owner_type": "ai",
            "collaboration_kind": "solo",
            "linked_human_count": 0,
            "linked_ai_count": 0,
        }

    apply_decision_state(
        tasks,
        decision_requests or [],
        decision_responses or [],
        now,
    )
    apply_human_todos(tasks, human_todos or [], now)
    annotate_task_relationships(tasks)

    for task in tasks.values():
        workflow_stage, done_reason, manual_override = workflow_stage_for(
            task,
            now,
            lane_overrides=lane_overrides,
        )
        display_lane = workflow_stage
        risk_badges: list[str] = []
        if display_lane == "ATTENTION" and task["normalized_raw_status"] in ATTENTION_RAW_STATUSES:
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
        system_state = "ready" if ordered else "no_tools_connected"
    elif not any(workflow_lanes[lane] for lane in ("attention", "ready", "running", "verify")):
        system_state = "no_tasks"

    newest_event = max((event.timestamp for event in events), default=None)
    newest_decision_activity = max(
        (
            request.timestamp
            for request in (decision_requests or [])
        ),
        default=None,
    )
    newest_response_activity = max(
        (
            response.timestamp
            for response in (decision_responses or [])
        ),
        default=None,
    )
    newest_human_activity = max((item.timestamp for item in (human_todos or [])), default=None)
    newest_activity = max(
        [
            value
            for value in (
                newest_event,
                newest_decision_activity,
                newest_response_activity,
                newest_human_activity,
            )
            if value is not None
        ],
        default=None,
    )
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
            "decision_counts": _decision_counts(tasks, now),
        },
        "board_health": {
            "generated_age": age_bucket(now, now)[1],
            "newest_event_age": age_bucket(now, newest_activity)[1] if newest_activity else None,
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
    events, errors = load_events(EVENTS_PATH)
    decision_requests, request_errors = load_decision_requests()
    decision_responses, response_errors = load_decision_responses()
    human_todos, human_errors = load_human_todos()
    snapshot = reduce_events(
        events,
        decision_requests=decision_requests,
        decision_responses=decision_responses,
        human_todos=human_todos,
    )
    errors.extend(request_errors)
    errors.extend(response_errors)
    errors.extend(human_errors)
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
