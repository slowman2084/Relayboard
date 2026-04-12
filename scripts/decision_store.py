#!/usr/bin/env python3
"""Load and append local decision request / response entries."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.task_keys import build_task_key

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
DECISION_REQUESTS_PATH = DATA_DIR / "decision_requests.ndjson"
DECISION_RESPONSES_PATH = DATA_DIR / "decision_responses.ndjson"
VALID_BLOCKING_MODES = {"soft", "hard", "notify_only"}


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


@dataclass
class DecisionOption:
    id: str
    title: str
    summary: str
    impact: str
    recommended: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "summary": self.summary,
            "impact": self.impact,
            "recommended": self.recommended,
        }


@dataclass
class DecisionRequest:
    request_id: str
    tool: str
    project_path: str
    session_hint: str
    task_title: str
    question: str
    options: list[DecisionOption]
    recommended_option_id: str | None
    blocking_mode: str
    timestamp: datetime
    explicit_task_key: str | None = None

    @property
    def task_key(self) -> str:
        if self.explicit_task_key:
            return self.explicit_task_key
        return build_task_key(
            self.tool,
            self.project_path,
            self.session_hint,
            self.task_title,
            self.request_id,
        )

    def snapshot_payload(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "question": self.question,
            "options": [option.as_dict() for option in self.options],
            "recommended_option_id": self.recommended_option_id,
            "blocking_mode": self.blocking_mode,
            "timestamp": self.timestamp.isoformat().replace("+00:00", "Z"),
        }


@dataclass
class DecisionResponse:
    request_id: str
    task_key: str
    selected_option_id: str
    selected_title: str
    timestamp: datetime
    source: str

    def snapshot_payload(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "task_key": self.task_key,
            "selected_option_id": self.selected_option_id,
            "selected_title": self.selected_title,
            "timestamp": self.timestamp.isoformat().replace("+00:00", "Z"),
            "source": self.source,
        }


def _string(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value)


def _parse_options(raw_options: Any, recommended_option_id: str | None) -> list[DecisionOption]:
    if not isinstance(raw_options, list):
        return []
    parsed: list[DecisionOption] = []
    for index, raw_option in enumerate(raw_options, start=1):
        if not isinstance(raw_option, dict):
            continue
        option_id = _string(raw_option.get("id"), f"option-{index}").strip() or f"option-{index}"
        title = _string(raw_option.get("title")).strip()
        if not title:
            continue
        parsed.append(
            DecisionOption(
                id=option_id,
                title=title,
                summary=_string(raw_option.get("summary")).strip(),
                impact=_string(raw_option.get("impact")).strip(),
                recommended=bool(raw_option.get("recommended")) or option_id == recommended_option_id,
            )
        )
    return parsed


def load_decision_requests(path: Path | None = None) -> tuple[list[DecisionRequest], list[str]]:
    path = path or DECISION_REQUESTS_PATH
    requests: list[DecisionRequest] = []
    errors: list[str] = []
    if not path.exists():
        return requests, errors

    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            recommended_option_id = _string(payload.get("recommended_option_id")).strip() or None
            request = DecisionRequest(
                request_id=_string(payload["request_id"]).strip(),
                tool=_string(payload["tool"]).strip(),
                project_path=_string(payload["project_path"]).strip(),
                session_hint=_string(payload.get("session_hint")).strip(),
                task_title=_string(payload.get("task_title")).strip()
                or _string(payload.get("question")).strip()
                or "Decision request",
                question=_string(payload["question"]).strip(),
                options=_parse_options(payload.get("options"), recommended_option_id),
                recommended_option_id=recommended_option_id,
                blocking_mode=(
                    _string(payload.get("blocking_mode"), "soft").strip().lower() or "soft"
                ),
                timestamp=parse_timestamp(_string(payload["timestamp"])),
                explicit_task_key=_string(payload.get("task_key")).strip() or None,
            )
            if not request.request_id:
                raise ValueError("request_id is required")
            if not request.tool or not request.project_path:
                raise ValueError("tool and project_path are required")
            if not request.question:
                raise ValueError("question is required")
            if not request.options:
                raise ValueError("at least one valid option is required")
            if request.blocking_mode not in VALID_BLOCKING_MODES:
                request.blocking_mode = "soft"
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Line {lineno}: {exc}")
            continue
        requests.append(request)

    requests.sort(key=lambda request: request.timestamp)
    return requests, errors


def load_decision_responses(path: Path | None = None) -> tuple[list[DecisionResponse], list[str]]:
    path = path or DECISION_RESPONSES_PATH
    responses: list[DecisionResponse] = []
    errors: list[str] = []
    if not path.exists():
        return responses, errors

    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            response = DecisionResponse(
                request_id=_string(payload["request_id"]).strip(),
                task_key=_string(payload.get("task_key")).strip(),
                selected_option_id=_string(payload["selected_option_id"]).strip(),
                selected_title=_string(payload.get("selected_title")).strip(),
                timestamp=parse_timestamp(_string(payload["timestamp"])),
                source=_string(payload.get("source"), "relayboard-ui").strip() or "relayboard-ui",
            )
            if not response.request_id or not response.selected_option_id:
                raise ValueError("request_id and selected_option_id are required")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Line {lineno}: {exc}")
            continue
        responses.append(response)

    responses.sort(key=lambda response: response.timestamp)
    return responses, errors


def latest_responses_by_request_id(
    responses: list[DecisionResponse],
) -> dict[str, DecisionResponse]:
    latest: dict[str, DecisionResponse] = {}
    for response in responses:
        latest[response.request_id] = response
    return latest


def latest_requests_by_request_id(
    requests: list[DecisionRequest],
) -> dict[str, DecisionRequest]:
    latest: dict[str, DecisionRequest] = {}
    for request in requests:
        latest[request.request_id] = request
    return latest


def append_decision_request(payload: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    path = path or DECISION_REQUESTS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "request_id": payload.get("request_id") or f"req-{uuid.uuid4()}",
        "tool": payload["tool"],
        "project_path": payload["project_path"],
        "session_hint": payload.get("session_hint", ""),
        "task_title": payload.get("task_title") or payload.get("question") or "Decision request",
        "question": payload["question"],
        "options": payload["options"],
        "recommended_option_id": payload.get("recommended_option_id"),
        "blocking_mode": payload.get("blocking_mode", "soft"),
        "timestamp": payload.get("timestamp")
        or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    if payload.get("task_key"):
        entry["task_key"] = payload["task_key"]
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def append_decision_response(payload: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    path = path or DECISION_RESPONSES_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "request_id": payload["request_id"],
        "task_key": payload.get("task_key", ""),
        "selected_option_id": payload["selected_option_id"],
        "selected_title": payload.get("selected_title", ""),
        "timestamp": payload.get("timestamp")
        or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": payload.get("source", "relayboard-ui"),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry
