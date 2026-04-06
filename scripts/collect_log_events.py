#!/usr/bin/env python3
"""Collect transcript and debug-log events into derived whiteboard events."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.hook_event_bridge import is_weak_task_title
from scripts.hook_event_bridge import summarize
from scripts.hook_event_bridge import transcript_title_candidate
from scripts.hook_event_bridge import trim_title_candidate

CURSOR_LOG_LINE_RE = re.compile(r"^\[(?P<timestamp>[^\]]+)\]\s*(?P<message>.*)$")
CURSOR_PROJECT_PATH_RE = re.compile(r"Project config path .*: (?P<path>.+?\.cursor/hooks\.json)$")
CURSOR_WORKSPACE_ID_RE = re.compile(r"workspaceId-(?P<workspace>[a-z0-9]+)", re.IGNORECASE)

UNKNOWN_PROJECT_PATH = str(Path.home())
CONFIDENCE_BY_SOURCE_KIND = {
    "codex-session-jsonl": 0.95,
    "codex-session-json": 0.7,
    "claude-project-jsonl": 0.9,
    "codebuddy-project-jsonl": 0.9,
    "cursor-hooks-log": 0.55,
}


@dataclass(frozen=True)
class SourceFile:
    tool: str
    kind: str
    path: Path
    line_based: bool = True


def data_dir() -> Path:
    return Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))


def derived_events_path() -> Path:
    return data_dir() / "derived_events.ndjson"


def source_cursors_path() -> Path:
    return data_dir() / "source_cursors.json"


def source_status_path() -> Path:
    return data_dir() / "source_status.json"


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_HOME", str(Path.home() / ".claude")))


def codebuddy_home() -> Path:
    return Path(os.environ.get("CODEBUDDY_HOME", str(Path.home() / ".codebuddy")))


def cursor_logs_root() -> Path:
    default = Path.home() / "Library" / "Application Support" / "Cursor" / "logs"
    return Path(os.environ.get("CURSOR_LOGS_DIR", str(default)))


def should_scan_external_logs() -> bool:
    if os.environ.get("AGENTS_WHITEBOARD_SCAN_REAL_LOGS", "").lower() in {"1", "true", "yes"}:
        return True

    configured_data_dir = os.environ.get("AGENTS_WHITEBOARD_DATA_DIR")
    default_data_dir = ROOT / "data"
    if configured_data_dir and Path(configured_data_dir) != default_data_dir:
        explicit_source_overrides = any(
            key in os.environ
            for key in ("CODEX_HOME", "CLAUDE_HOME", "CODEBUDDY_HOME", "CURSOR_LOGS_DIR")
        )
        return explicit_source_overrides
    return True


def atomic_write_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        temp_path = Path(handle.name)
    os.replace(temp_path, path)


def load_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return payload if isinstance(payload, dict) else {}


def iso_timestamp(value: Any, *, fallback: str | None = None) -> str:
    if isinstance(value, (int, float)):
        seconds = float(value) / 1000.0 if float(value) > 10_000_000_000 else float(value)
        return datetime.fromtimestamp(seconds, tz=UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, str) and value.strip():
        try:
            return (
                datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
                .astimezone(UTC)
                .isoformat()
                .replace("+00:00", "Z")
            )
        except ValueError:
            pass
    if fallback:
        return fallback
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def stable_event_id(*parts: str) -> str:
    digest = hashlib.sha1("\0".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"drv-{digest}"


def session_hint_from_path(path: Path) -> str:
    workspace_match = CURSOR_WORKSPACE_ID_RE.search(path.name)
    if workspace_match:
        return workspace_match.group("workspace")
    stem = path.stem
    pieces = [piece for piece in stem.split("-") if piece]
    return pieces[-1] if pieces else stem


def first_nonempty(*values: Any) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def nested_get(value: Any, *keys: str) -> Any:
    current = value
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def extract_text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, list):
        texts: list[str] = []
        for item in value:
            text = extract_text(item)
            if text:
                texts.append(text)
        return "\n".join(texts).strip() or None
    if isinstance(value, dict):
        direct_text = value.get("text")
        if isinstance(direct_text, str) and direct_text.strip():
            return direct_text.strip()
        for key in ("content", "message", "output"):
            text = extract_text(value.get(key))
            if text:
                return text
    return None


def title_from_text(text: str | None) -> str | None:
    if not text:
        return None
    candidate = transcript_title_candidate(text)
    if candidate:
        return candidate
    trimmed = trim_title_candidate(text)
    if not trimmed or is_weak_task_title(trimmed):
        return None
    return summarize(trimmed)


def remember_task_title(state: dict[str, Any], candidate: str | None) -> str | None:
    existing = first_nonempty(state.get("task_title"))
    if existing and not is_weak_task_title(existing):
        return existing
    if candidate:
        state["task_title"] = candidate
        return candidate
    return existing


def status_from_assistant_error(error_text: str | None) -> str:
    return "failed" if error_text else "done"


def make_event(
    *,
    source: SourceFile,
    raw_key: str,
    timestamp: str,
    project_path: str,
    session_hint: str,
    task_title: str,
    status: str,
    progress_text: str,
    source_offset: int | None = None,
) -> dict[str, Any]:
    event = {
        "event_id": stable_event_id(str(source.path), raw_key),
        "tool": source.tool,
        "project_path": project_path or UNKNOWN_PROJECT_PATH,
        "session_hint": session_hint,
        "task_title": task_title,
        "status": status,
        "progress_text": progress_text,
        "timestamp": timestamp,
        "source_kind": source.kind,
        "source_path": str(source.path),
        "confidence": CONFIDENCE_BY_SOURCE_KIND.get(source.kind, 0.5),
    }
    if source_offset is not None:
        event["source_offset"] = source_offset
    return event


def discover_sources() -> list[SourceFile]:
    sources: list[SourceFile] = []

    codex_sessions_dir = codex_home() / "sessions"
    if codex_sessions_dir.exists():
        for path in sorted(codex_sessions_dir.rglob("*.jsonl")):
            sources.append(SourceFile(tool="codex-cli", kind="codex-session-jsonl", path=path))
        for path in sorted(codex_sessions_dir.glob("*.json")):
            sources.append(
                SourceFile(
                    tool="codex-cli",
                    kind="codex-session-json",
                    path=path,
                    line_based=False,
                )
            )

    claude_projects_dir = claude_home() / "projects"
    if claude_projects_dir.exists():
        for path in sorted(claude_projects_dir.rglob("*.jsonl")):
            sources.append(SourceFile(tool="claude-code", kind="claude-project-jsonl", path=path))

    codebuddy_projects_dir = codebuddy_home() / "projects"
    if codebuddy_projects_dir.exists():
        for path in sorted(codebuddy_projects_dir.rglob("*.jsonl")):
            sources.append(
                SourceFile(tool="codebuddy-cli", kind="codebuddy-project-jsonl", path=path)
            )

    cursor_dir = cursor_logs_root()
    if cursor_dir.exists():
        for path in sorted(cursor_dir.rglob("cursor.hooks*.log")):
            sources.append(SourceFile(tool="cursor", kind="cursor-hooks-log", path=path))

    return sources


def parse_codex_jsonl_line(
    source: SourceFile,
    raw_line: str,
    offset: int,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    record = json.loads(raw_line)
    record_type = record.get("type")
    payload = record.get("payload", {})
    if not isinstance(payload, dict):
        payload = {}

    if record_type == "session_meta":
        state["session_hint"] = first_nonempty(payload.get("id")) or session_hint_from_path(source.path)
        state["project_path"] = first_nonempty(payload.get("cwd")) or state.get("project_path")
        return []

    if record_type == "turn_context":
        state["project_path"] = first_nonempty(payload.get("cwd")) or state.get("project_path")
        return []

    if record_type != "event_msg":
        return []

    event_type = payload.get("type")
    session_hint = first_nonempty(state.get("session_hint")) or session_hint_from_path(source.path)
    project_path = first_nonempty(state.get("project_path")) or UNKNOWN_PROJECT_PATH
    timestamp = iso_timestamp(record.get("timestamp"))

    if event_type == "user_message":
        prompt = first_nonempty(payload.get("message"))
        title = remember_task_title(state, title_from_text(prompt)) or f"codex-cli session {session_hint[:8]}"
        progress = f"Prompt submitted: {summarize(prompt)}" if prompt else "Prompt submitted."
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status="doing",
                progress_text=progress,
                source_offset=offset,
            )
        ]

    if event_type == "agent_message":
        remember_task_title(state, title_from_text(first_nonempty(payload.get("message"))))
        return []

    if event_type == "task_complete":
        summary_text = first_nonempty(payload.get("last_agent_message"), payload.get("message"))
        title = remember_task_title(state, title_from_text(summary_text)) or f"codex-cli session {session_hint[:8]}"
        progress = summarize(summary_text, limit=120) if summary_text else "Task completed from Codex transcript."
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status="done",
                progress_text=progress,
                source_offset=offset,
            )
        ]

    return []


def parse_codex_legacy_session(source: SourceFile, raw_text: str) -> list[dict[str, Any]]:
    payload = json.loads(raw_text)
    session = payload.get("session", {})
    items = payload.get("items", [])
    if not isinstance(items, list):
        items = []

    session_hint = first_nonempty(session.get("id")) or session_hint_from_path(source.path)
    timestamp = iso_timestamp(session.get("timestamp"), fallback=iso_timestamp(source.path.stat().st_mtime))
    project_path = first_nonempty(session.get("cwd")) or UNKNOWN_PROJECT_PATH

    user_text = None
    assistant_text = None
    for item in items:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = extract_text(item.get("content"))
        if role == "user" and not user_text:
            user_text = content
        if role == "assistant" and content:
            assistant_text = content

    title = title_from_text(user_text or assistant_text)
    if not title:
        return []

    return [
        make_event(
            source=source,
            raw_key=raw_text,
            timestamp=timestamp,
            project_path=project_path,
            session_hint=session_hint,
            task_title=title,
            status="done" if assistant_text else "doing",
            progress_text=(
                summarize(assistant_text, limit=120)
                if assistant_text
                else "Recovered Codex legacy session transcript."
            ),
        )
    ]


def claude_error_text(record: dict[str, Any]) -> str | None:
    return first_nonempty(
        record.get("error"),
        nested_get(record, "error", "error", "message"),
        nested_get(record, "error", "error", "error", "message"),
        extract_text(record.get("message")),
    )


def parse_claude_jsonl_line(
    source: SourceFile,
    raw_line: str,
    offset: int,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    record = json.loads(raw_line)
    session_hint = first_nonempty(record.get("sessionId"), state.get("session_hint")) or session_hint_from_path(
        source.path
    )
    project_path = first_nonempty(record.get("cwd"), state.get("project_path")) or UNKNOWN_PROJECT_PATH
    state["session_hint"] = session_hint
    state["project_path"] = project_path
    timestamp = iso_timestamp(record.get("timestamp"))

    record_type = record.get("type")
    if record_type == "user":
        prompt = extract_text(record.get("message"))
        title = remember_task_title(state, title_from_text(prompt)) or f"claude-code session {session_hint[:8]}"
        progress = f"Prompt submitted: {summarize(prompt)}" if prompt else "Prompt submitted."
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status="doing",
                progress_text=progress,
                source_offset=offset,
            )
        ]

    if record_type == "assistant":
        message_text = extract_text(record.get("message"))
        error_text = claude_error_text(record) if record.get("isApiErrorMessage") or record.get("error") else None
        title = remember_task_title(state, title_from_text(message_text)) or f"claude-code session {session_hint[:8]}"
        progress = summarize(error_text or message_text or "Assistant response recorded.", limit=120)
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status=status_from_assistant_error(error_text),
                progress_text=progress,
                source_offset=offset,
            )
        ]

    if record_type == "system" and record.get("subtype") == "api_error":
        error_text = claude_error_text(record) or "Claude request failed."
        title = remember_task_title(state, None) or f"claude-code session {session_hint[:8]}"
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status="failed",
                progress_text=summarize(error_text, limit=120),
                source_offset=offset,
            )
        ]

    return []


def codebuddy_tool_for(record: dict[str, Any]) -> str:
    agent = first_nonempty(
        nested_get(record, "providerData", "agent"),
        nested_get(record, "providerData", "source"),
    )
    return "codebuddy-cli" if agent == "cli" else "codebuddy-ide"


def parse_codebuddy_jsonl_line(
    source: SourceFile,
    raw_line: str,
    offset: int,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    record = json.loads(raw_line)
    source = SourceFile(
        tool=codebuddy_tool_for(record),
        kind=source.kind,
        path=source.path,
        line_based=source.line_based,
    )
    session_hint = first_nonempty(record.get("sessionId"), state.get("session_hint")) or session_hint_from_path(
        source.path
    )
    project_path = first_nonempty(record.get("cwd"), state.get("project_path")) or UNKNOWN_PROJECT_PATH
    state["session_hint"] = session_hint
    state["project_path"] = project_path
    timestamp = iso_timestamp(record.get("timestamp"))

    record_type = record.get("type")
    if record_type == "message":
        role = record.get("role")
        text = extract_text(record.get("content"))
        if role == "user":
            title = remember_task_title(state, title_from_text(text)) or f"{source.tool} session {session_hint[:8]}"
            progress = f"Prompt submitted: {summarize(text)}" if text else "Prompt submitted."
            return [
                make_event(
                    source=source,
                    raw_key=raw_line,
                    timestamp=timestamp,
                    project_path=project_path,
                    session_hint=session_hint,
                    task_title=title,
                    status="doing",
                    progress_text=progress,
                    source_offset=offset,
                )
            ]
        if role == "assistant":
            title = remember_task_title(state, title_from_text(text)) or f"{source.tool} session {session_hint[:8]}"
            status = "failed" if first_nonempty(record.get("status")) in {"failed", "error"} else "done"
            progress = summarize(text or "Assistant response recorded.", limit=120)
            return [
                make_event(
                    source=source,
                    raw_key=raw_line,
                    timestamp=timestamp,
                    project_path=project_path,
                    session_hint=session_hint,
                    task_title=title,
                    status=status,
                    progress_text=progress,
                    source_offset=offset,
                )
            ]
        return []

    title = remember_task_title(state, None)
    if not title:
        return []

    if record_type == "function_call":
        tool_name = first_nonempty(record.get("name")) or "tool"
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status="doing",
                progress_text=f"Running {summarize(tool_name)}.",
                source_offset=offset,
            )
        ]

    if record_type == "function_call_result":
        tool_name = first_nonempty(record.get("name")) or "tool"
        status = "failed" if first_nonempty(record.get("status")) in {"failed", "error"} else "doing"
        verb = "failed" if status == "failed" else "completed"
        return [
            make_event(
                source=source,
                raw_key=raw_line,
                timestamp=timestamp,
                project_path=project_path,
                session_hint=session_hint,
                task_title=title,
                status=status,
                progress_text=f"{summarize(tool_name)} {verb}.",
                source_offset=offset,
            )
        ]

    return []


def parse_cursor_hooks_line(
    source: SourceFile,
    raw_line: str,
    offset: int,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    match = CURSOR_LOG_LINE_RE.match(raw_line)
    if not match:
        return []

    timestamp = iso_timestamp(match.group("timestamp"))
    message = match.group("message").strip()
    path_match = CURSOR_PROJECT_PATH_RE.search(message)
    if path_match:
        config_path = Path(path_match.group("path")).expanduser()
        state["project_path"] = str(config_path.parent.parent)
        return []

    if "Failed to parse project hooks configuration" not in message and not message.startswith("ERROR:"):
        return []

    session_hint = first_nonempty(state.get("session_hint")) or session_hint_from_path(source.path)
    state["session_hint"] = session_hint
    project_path = first_nonempty(state.get("project_path")) or UNKNOWN_PROJECT_PATH
    return [
        make_event(
            source=source,
            raw_key=raw_line,
            timestamp=timestamp,
            project_path=project_path,
            session_hint=session_hint,
            task_title="Cursor hooks configuration",
            status="failed",
            progress_text=summarize(message, limit=120),
            source_offset=offset,
        )
    ]


def parse_line_for_source(
    source: SourceFile,
    raw_line: str,
    offset: int,
    state: dict[str, Any],
) -> list[dict[str, Any]]:
    if source.kind == "codex-session-jsonl":
        return parse_codex_jsonl_line(source, raw_line, offset, state)
    if source.kind == "claude-project-jsonl":
        return parse_claude_jsonl_line(source, raw_line, offset, state)
    if source.kind == "codebuddy-project-jsonl":
        return parse_codebuddy_jsonl_line(source, raw_line, offset, state)
    if source.kind == "cursor-hooks-log":
        return parse_cursor_hooks_line(source, raw_line, offset, state)
    return []


def scan_line_based_source(
    source: SourceFile,
    cursor_entry: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    stat = source.path.stat()
    offset = cursor_entry.get("offset", 0)
    if not isinstance(offset, int) or offset < 0 or offset > stat.st_size:
        offset = 0

    state = cursor_entry.get("state", {})
    if not isinstance(state, dict):
        state = {}

    errors: list[str] = []
    events: list[dict[str, Any]] = []
    with source.path.open("r", encoding="utf-8", errors="replace") as handle:
        if offset:
            handle.seek(offset)
        while True:
            line_offset = handle.tell()
            line = handle.readline()
            if not line:
                break
            raw_line = line.rstrip("\n")
            if not raw_line.strip():
                continue
            try:
                events.extend(parse_line_for_source(source, raw_line, line_offset, state))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"offset {line_offset}: {exc}")

        next_offset = handle.tell()

    updated_cursor = {
        "offset": next_offset,
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "state": state,
    }
    status = {
        "tool": source.tool,
        "source_kind": source.kind,
        "path": str(source.path),
        "status": "error" if errors else "ok",
        "events_emitted": len(events),
        "cursor_offset": next_offset,
    }
    if errors:
        status["errors"] = errors
    return events, updated_cursor, status


def scan_structured_source(
    source: SourceFile,
    cursor_entry: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    stat = source.path.stat()
    fingerprint = {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}
    if (
        cursor_entry.get("mtime_ns") == fingerprint["mtime_ns"]
        and cursor_entry.get("size") == fingerprint["size"]
    ):
        return [], dict(cursor_entry), {
            "tool": source.tool,
            "source_kind": source.kind,
            "path": str(source.path),
            "status": "ok",
            "events_emitted": 0,
            "cursor_offset": stat.st_size,
        }

    raw_text = source.path.read_text(encoding="utf-8", errors="replace")
    events = parse_codex_legacy_session(source, raw_text) if raw_text.strip() else []
    updated_cursor = {
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "state": {},
    }
    status = {
        "tool": source.tool,
        "source_kind": source.kind,
        "path": str(source.path),
        "status": "ok",
        "events_emitted": len(events),
        "cursor_offset": stat.st_size,
    }
    return events, updated_cursor, status


def append_derived_events(events: list[dict[str, Any]]) -> int:
    if not events:
        return 0
    output_path = derived_events_path()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    seen_ids: set[str] = set()
    if output_path.exists():
        for line in output_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            event_id = payload.get("event_id")
            if isinstance(event_id, str) and event_id:
                seen_ids.add(event_id)

    ordered = []
    for event in sorted(events, key=lambda event: event["timestamp"]):
        event_id = str(event.get("event_id", ""))
        if not event_id or event_id in seen_ids:
            continue
        seen_ids.add(event_id)
        ordered.append(event)

    if not ordered:
        return 0
    with output_path.open("a", encoding="utf-8") as handle:
        for event in ordered:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    return len(ordered)


def collect_log_events() -> dict[str, Any]:
    data_dir().mkdir(parents=True, exist_ok=True)
    cursors = load_json_file(source_cursors_path())
    source_statuses: list[dict[str, Any]] = []
    emitted_events: list[dict[str, Any]] = []

    discovered_sources = discover_sources() if should_scan_external_logs() else []

    for source in discovered_sources:
        cursor_entry = cursors.get(str(source.path), {})
        try:
            if source.line_based:
                events, updated_cursor, status = scan_line_based_source(source, cursor_entry)
            else:
                events, updated_cursor, status = scan_structured_source(source, cursor_entry)
            cursors[str(source.path)] = updated_cursor
            emitted_events.extend(events)
            source_statuses.append(status)
        except Exception as exc:  # noqa: BLE001
            source_statuses.append(
                {
                    "tool": source.tool,
                    "source_kind": source.kind,
                    "path": str(source.path),
                    "status": "error",
                    "events_emitted": 0,
                    "error": str(exc),
                }
            )

    written = append_derived_events(emitted_events)
    atomic_write_json(cursors, source_cursors_path())
    atomic_write_json(
        {
            "generated_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "summary": {
                "sources": len(source_statuses),
                "events_written": written,
                "error_sources": sum(1 for status in source_statuses if status.get("status") == "error"),
            },
            "sources": source_statuses,
        },
        source_status_path(),
    )
    return {
        "sources": len(source_statuses),
        "events_written": written,
        "source_status_path": str(source_status_path()),
        "derived_events_path": str(derived_events_path()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--print-summary", action="store_true")
    args = parser.parse_args()
    summary = collect_log_events()
    if args.print_summary:
        print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
