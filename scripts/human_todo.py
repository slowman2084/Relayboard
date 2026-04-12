#!/usr/bin/env python3
"""Parse the user's human todo file into lightweight task records."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL_IN_ONE_ROOT = ROOT.parent.parent
DEFAULT_TODO_PATH = ALL_IN_ONE_ROOT / "工作日志.todo"
DEFAULT_DATA_DIR = ROOT / "data"

CHECKBOX_RE = re.compile(r"^(?P<mark>[☐✔])\s+(?P<body>.+)$")
DONE_AT_RE = re.compile(r"@done\((?P<value>[^)]+)\)")
PROJECT_RE = re.compile(r"关联(?:正在进行的)?项目：(?P<value>[^\s，,；;]+)")
PROGRESS_RE = re.compile(r"进展[:：]\s*(?P<value>\d{1,3})%")
BOLD_HEADING_RE = re.compile(r"^\*\*(?P<label>.+?)\*\*$")
GENERIC_SECTIONS = {"Projects", "Todos", "New", "Done", "Timekeeping"}


@dataclass
class HumanTodo:
    line_number: int
    title: str
    raw_status: str
    project_path: str
    group_label: str
    timestamp: datetime
    source_path: str
    progress_text: str
    progress_percent: int | None

    @property
    def task_key(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-") or f"line-{self.line_number}"
        return f"human::{self.project_path}::{slug}"


def human_todo_path() -> Path:
    explicit = os.environ.get("AGENTS_WHITEBOARD_HUMAN_TODO_PATH")
    if explicit:
        return Path(explicit)

    data_dir = os.environ.get("AGENTS_WHITEBOARD_DATA_DIR")
    if data_dir and Path(data_dir).resolve() != DEFAULT_DATA_DIR.resolve():
        # Keep temp/test data dirs isolated from the user's real todo file unless
        # the caller explicitly opts in with AGENTS_WHITEBOARD_HUMAN_TODO_PATH.
        return Path(data_dir) / "human_todo.disabled"

    return DEFAULT_TODO_PATH


def _push_section(stack: list[tuple[int, str]], indent: int, label: str) -> None:
    while stack and stack[-1][0] >= indent:
        stack.pop()
    stack.append((indent, label))


def _relative_project_to_abs(value: str) -> str:
    if not value:
        return ""
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str((ALL_IN_ONE_ROOT / path).resolve())


def _parse_done_at(value: str) -> datetime | None:
    raw = value.strip()
    try:
        local = datetime.strptime(raw, "%y-%m-%d %H:%M")
    except ValueError:
        return None
    local = local.replace(year=2000 + int(raw[:2]))
    local = local.astimezone() if local.tzinfo else local
    return local.astimezone(UTC)


def _display_group(stack: list[tuple[int, str]]) -> str:
    labels = [label for _, label in stack if label not in GENERIC_SECTIONS]
    return labels[-1] if labels else "我的工作"


def _synthetic_project(group_label: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "-", group_label).strip("-") or "General"
    return f"Human/{slug}"


def _clean_title(body: str) -> str:
    cleaned = DONE_AT_RE.sub("", body)
    cleaned = PROJECT_RE.sub("", cleaned)
    cleaned = PROGRESS_RE.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"[，,；;]\s*$", "", cleaned)
    return cleaned.strip()


def load_human_todos(path: Path | None = None) -> tuple[list[HumanTodo], list[str]]:
    path = path or human_todo_path()
    todos: list[HumanTodo] = []
    errors: list[str] = []
    if not path.exists():
        return todos, errors

    default_timestamp = datetime.fromtimestamp(path.stat().st_mtime, UTC)
    section_stack: list[tuple[int, str]] = []

    for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        bold_heading = BOLD_HEADING_RE.match(stripped)
        if bold_heading:
            _push_section(section_stack, indent, bold_heading.group("label").strip())
            continue

        if stripped.endswith(":") and not CHECKBOX_RE.match(stripped):
            _push_section(section_stack, indent, stripped[:-1].strip())
            continue

        match = CHECKBOX_RE.match(stripped)
        if not match:
            continue

        body = match.group("body").strip()
        title = _clean_title(body)
        if not title:
            errors.append(f"Line {lineno}: empty human todo title")
            continue

        done_match = DONE_AT_RE.search(body)
        timestamp = _parse_done_at(done_match.group("value")) if done_match else default_timestamp
        timestamp = timestamp or default_timestamp

        project_match = PROJECT_RE.search(body)
        project_path = _relative_project_to_abs(project_match.group("value").strip()) if project_match else ""
        group_label = _display_group(section_stack)
        if not project_path:
            project_path = _synthetic_project(group_label)

        progress_match = PROGRESS_RE.search(body)
        progress_percent = int(progress_match.group("value")) if progress_match else None
        if match.group("mark") == "✔":
            raw_status = "done"
        elif progress_percent and 0 < progress_percent < 100:
            raw_status = "doing"
        else:
            raw_status = "ready"

        progress_text = f"人工任务 · {group_label}"
        if progress_percent is not None and raw_status != "done":
            progress_text = f"{progress_text} · 进展 {progress_percent}%"

        todos.append(
            HumanTodo(
                line_number=lineno,
                title=title,
                raw_status=raw_status,
                project_path=project_path,
                group_label=group_label,
                timestamp=timestamp,
                source_path=str(path),
                progress_text=progress_text,
                progress_percent=progress_percent,
            )
        )

    todos.sort(key=lambda item: item.timestamp)
    return todos, errors
