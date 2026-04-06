#!/usr/bin/env python3
"""Normalize native hook payloads into local whiteboard events."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.emit_event import append_event
from scripts.run_with_event import refresh_snapshot

DATA_DIR = Path(os.environ.get("AGENTS_WHITEBOARD_DATA_DIR", ROOT / "data"))
STATE_PATH = DATA_DIR / "hook_sessions.json"
CODEX_HOME = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
CODEX_SESSIONS_DIR = CODEX_HOME / "sessions"
PROMPT_HOOK_ENV = "AGENTS_WHITEBOARD_ENABLE_PROMPT_HOOKS"

VERIFY_KEYWORDS = (
    "verify",
    "verification",
    "verifying",
    "testing",
    "test",
    "qa",
    "review",
    "approve",
    "approval",
    "smoke",
    "check",
    "validate",
    "validation",
    "验收",
    "验证",
    "测试",
    "复核",
    "检查",
    "确认",
    "レビュー",
    "検証",
    "確認",
    "テスト",
)

WEAK_TITLE_EXACT = {
    "a",
    "b",
    "c",
    "continue",
    "continue please",
    "go on",
    "keep going",
    "k",
    "kk",
    "ok",
    "okay",
    "please continue",
    "please keep going",
    "please resume",
    "resume",
    "sure",
    "yes",
    "yep",
    "好",
    "好的",
    "可以",
    "行",
    "收到",
    "嗯",
    "嗯嗯",
    "继续",
    "继续吧",
    "继续下去",
    "继续一下",
    "请继续",
    "接着做",
    "接着来",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--event-name")
    parser.add_argument("--project-path", default=str(Path.cwd()))
    parser.add_argument("--payload-file")
    parser.add_argument("--skip-snapshot-refresh", action="store_true")
    parser.add_argument("--print-result", action="store_true")
    return parser


def load_state(path: Path | None = None) -> dict[str, dict[str, str]]:
    path = path or STATE_PATH
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def save_state(state: dict[str, dict[str, str]], path: Path | None = None) -> None:
    path = path or STATE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(state, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        temp_path = Path(handle.name)
    temp_path.replace(path)


def load_payload(stdin: io.TextIOBase) -> dict[str, Any]:
    if stdin.isatty():
        return {}
    raw = stdin.read().strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def load_payload_file(path_value: str | None) -> dict[str, Any]:
    if not path_value:
        return {}

    path = Path(path_value)
    try:
        raw = path.read_text(encoding="utf-8").strip()
    except OSError:
        raw = ""
    finally:
        path.unlink(missing_ok=True)

    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def deep_get(payload: dict[str, Any], *keys: str) -> Any:
    current: Any = payload
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def first_nonempty(*values: Any) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def normalize_event_name(name: str | None) -> str:
    return "".join(ch.lower() for ch in (name or "") if ch.isalnum())


def normalize_space(value: str) -> str:
    return " ".join(value.split())


def summarize(value: str, limit: int = 72) -> str:
    normalized = normalize_space(value)
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3].rstrip() + "..."


def strip_markdown_links(value: str) -> str:
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)


def trim_title_candidate(value: str) -> str:
    cleaned = strip_markdown_links(value).strip()
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = normalize_space(cleaned)
    cleaned = cleaned.lstrip("-*• \t")
    previous = None
    while cleaned and cleaned != previous:
        previous = cleaned
        cleaned = re.sub(r"^https?://\S+\s*", "", cleaned)
        cleaned = re.sub(r"^(?:[$/][\w:.-]+)\s*", "", cleaned)
        cleaned = cleaned.lstrip(":：-–—| \t")
    cleaned = re.split(r"(?<=[。！？!?])\s+|\n+", cleaned, maxsplit=1)[0]
    return cleaned.strip(" .。!！?？")


def is_weak_task_title(value: str | None) -> bool:
    if not value:
        return True
    normalized = trim_title_candidate(value).lower()
    if not normalized:
        return True
    if normalized in WEAK_TITLE_EXACT:
        return True
    if re.fullmatch(r"(请)?继续(吧|一下|下去)?", normalized):
        return True
    if re.fullmatch(r"(please )?(continue|resume|go on|keep going)( please)?", normalized):
        return True
    if re.fullmatch(r"[0-9]+", normalized):
        return True
    if normalized.startswith("http://") or normalized.startswith("https://"):
        return True
    if re.fullmatch(r"(?:[$/][\w:.-]+)+", normalized):
        return True
    if re.fullmatch(r"[a-z0-9-]+ session [0-9a-f]{8}", normalized):
        return True
    return False


def transcript_title_candidate(text: str | None) -> str | None:
    if not text:
        return None
    candidate = trim_title_candidate(text)
    if not candidate or is_weak_task_title(candidate):
        return None
    return summarize(candidate)


def codex_session_transcript_path(session_hint: str | None) -> Path | None:
    if not session_hint or not CODEX_SESSIONS_DIR.exists():
        return None
    matches = sorted(
        CODEX_SESSIONS_DIR.rglob(f"*{session_hint}*.jsonl"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    return matches[0] if matches else None


def codex_transcript_task_title(session_hint: str | None) -> str | None:
    transcript_path = codex_session_transcript_path(session_hint)
    if transcript_path is None:
        return None

    try:
        lines = transcript_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue

        payload = entry.get("payload", {})
        if entry.get("type") != "event_msg" or not isinstance(payload, dict):
            continue

        if payload.get("type") == "task_complete":
            candidate = transcript_title_candidate(payload.get("last_agent_message"))
            if candidate:
                return candidate

        if payload.get("type") in {"user_message", "agent_message"}:
            candidate = transcript_title_candidate(payload.get("message"))
            if candidate:
                return candidate

    return None


def session_hint_from_payload(payload: dict[str, Any]) -> str | None:
    return first_nonempty(
        payload.get("session_id"),
        payload.get("conversation_id"),
        payload.get("generation_id"),
        payload.get("thread_id"),
        payload.get("run_id"),
        payload.get("request_id"),
    )


def project_path_from_payload(payload: dict[str, Any], fallback: str) -> str:
    workspace_roots = payload.get("workspace_roots")
    if isinstance(workspace_roots, list) and workspace_roots:
        root = first_nonempty(workspace_roots[0])
        if root:
            return root
    return first_nonempty(payload.get("cwd"), fallback) or fallback


def prompt_text_from_payload(payload: dict[str, Any]) -> str | None:
    prompt = payload.get("prompt")
    if isinstance(prompt, str) and prompt.strip():
        return prompt.strip()
    return first_nonempty(
        payload.get("message"),
        payload.get("input"),
        deep_get(payload, "tool_input", "prompt"),
    )


def tool_name_from_payload(payload: dict[str, Any]) -> str | None:
    return first_nonempty(
        payload.get("tool_name"),
        payload.get("tool"),
        payload.get("toolName"),
        deep_get(payload, "tool_input", "tool_name"),
        deep_get(payload, "tool_input", "name"),
    )


def activity_subject_from_payload(payload: dict[str, Any]) -> str | None:
    command = first_nonempty(payload.get("command"), deep_get(payload, "tool_input", "command"))
    if command:
        return command

    path = first_nonempty(payload.get("path"), deep_get(payload, "tool_input", "path"))
    tool_name = tool_name_from_payload(payload)
    if tool_name and path:
        return f"{tool_name}: {path}"
    if tool_name:
        return tool_name
    return path


def has_failure_signal(payload: dict[str, Any]) -> bool:
    exit_code = deep_get(payload, "tool_response", "exit_code")
    if isinstance(exit_code, int) and exit_code != 0:
        return True

    exit_code = payload.get("exit_code") or payload.get("exitCode")
    if isinstance(exit_code, int) and exit_code != 0:
        return True

    success = deep_get(payload, "tool_response", "success")
    if success is False:
        return True

    status = first_nonempty(
        str(deep_get(payload, "tool_response", "status") or ""),
        str(payload.get("status") or ""),
    )
    if status and status.lower() in {"failed", "error", "denied"}:
        return True

    return any(
        first_nonempty(
            payload.get("error"),
            str(deep_get(payload, "tool_response", "error") or ""),
            str(deep_get(payload, "tool_response", "stderr") or ""),
        )
        for _ in [0]
    )


def infer_task_title(tool: str, payload: dict[str, Any], state_entry: dict[str, str]) -> str:
    existing_title = state_entry.get("task_title")
    if existing_title and not is_weak_task_title(existing_title):
        return existing_title

    prompt = prompt_text_from_payload(payload)
    if prompt and not is_weak_task_title(prompt):
        return summarize(prompt)

    session_hint = session_hint_from_payload(payload)
    if tool.lower() == "codex-cli":
        transcript_title = codex_transcript_task_title(session_hint)
        if transcript_title:
            return transcript_title

    subject = activity_subject_from_payload(payload)
    if subject and not is_weak_task_title(subject):
        return summarize(subject)

    if existing_title:
        return summarize(existing_title)
    if prompt:
        return summarize(prompt)
    if subject:
        return summarize(subject)

    session_hint = session_hint or "session"
    return f"{tool} session {session_hint[:8]}"


def infer_progress_text(event_name: str, payload: dict[str, Any], status: str) -> str:
    normalized = normalize_event_name(event_name)
    prompt = prompt_text_from_payload(payload)
    subject = activity_subject_from_payload(payload)
    tool_name = tool_name_from_payload(payload) or "tool"

    if normalized in {"userpromptsubmit", "beforesubmitprompt"}:
        if prompt:
            return f"Prompt submitted: {summarize(prompt)}"
        return "Prompt submitted."
    if normalized in {"pretooluse", "beforeshellexecution", "beforemcpexecution", "beforereadfile"}:
        if subject:
            return f"Running {summarize(subject)}."
        return f"Running {tool_name}."
    if normalized in {"posttoolusefailure"}:
        if subject:
            return f"{summarize(subject)} failed."
        return f"{tool_name} failed."
    if normalized in {"posttooluse", "aftershellexecution", "aftermcpexecution", "afterreadfile", "afterfileedit"}:
        if status == "failed":
            if subject:
                return f"{summarize(subject)} failed."
            return f"{tool_name} failed."
        if subject:
            return f"Completed {summarize(subject)}."
        return f"{tool_name} step completed."
    if normalized in {"stop", "sessionend"}:
        return "Session ended."
    return f"Hook event: {event_name or 'unknown'}."


def infer_status(event_name: str, payload: dict[str, Any]) -> str | None:
    normalized = normalize_event_name(event_name)
    if normalized in {"sessionstart"}:
        return None
    if normalized in {"stop", "sessionend"}:
        return "done"
    if normalized in {"posttoolusefailure"}:
        return "failed"
    if has_failure_signal(payload):
        return "failed"
    return "doing"


def prompt_hooks_enabled() -> bool:
    return os.environ.get(PROMPT_HOOK_ENV, "").lower() in {"1", "true", "yes"}


def should_ignore_event(event_name: str, payload: dict[str, Any], state_entry: dict[str, str]) -> bool:
    normalized = normalize_event_name(event_name)
    if normalized in {"userpromptsubmit", "beforesubmitprompt"} and not prompt_hooks_enabled():
        return True
    if normalized in {"sessionstart"} and not state_entry:
        return True
    if normalized in {"stop", "sessionend"} and not state_entry and not prompt_text_from_payload(payload):
        return True
    return False


def normalize_hook_event(
    *,
    tool: str,
    event_name: str,
    payload: dict[str, Any],
    fallback_project_path: str,
    state_entry: dict[str, str],
) -> tuple[dict[str, str] | None, dict[str, str] | None]:
    if should_ignore_event(event_name, payload, state_entry):
        return None, state_entry or None

    status = infer_status(event_name, payload)
    if status is None:
        return None, state_entry or None

    session_hint = session_hint_from_payload(payload)
    project_path = project_path_from_payload(payload, fallback_project_path)
    task_title = infer_task_title(tool, payload, state_entry)
    progress_text = infer_progress_text(event_name, payload, status)

    next_state = {
        "task_title": task_title,
        "project_path": project_path,
        "last_event_name": event_name,
    }
    if status == "done":
        next_state = None

    return (
        {
            "tool": tool,
            "project_path": project_path,
            "session_hint": session_hint or "",
            "task_title": task_title,
            "status": status,
            "progress_text": progress_text,
            "source_kind": "hook",
        },
        next_state,
    )


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    payload = load_payload_file(args.payload_file) if args.payload_file else load_payload(sys.stdin)
    event_name = first_nonempty(payload.get("hook_event_name"), args.event_name) or "unknown"
    session_hint = session_hint_from_payload(payload)

    state = load_state()
    state_entry = state.get(session_hint or "", {})
    event_payload, next_state = normalize_hook_event(
        tool=args.tool,
        event_name=event_name,
        payload=payload,
        fallback_project_path=args.project_path,
        state_entry=state_entry,
    )

    if session_hint:
        if next_state is None:
            state.pop(session_hint, None)
        else:
            state[session_hint] = next_state
        save_state(state)

    if event_payload is None:
        return 0

    event = append_event(event_payload)
    if not args.skip_snapshot_refresh:
        refresh_code = refresh_snapshot()
        if refresh_code != 0:
            print(
                f"Warning: snapshot refresh failed with exit code {refresh_code}. Events were still recorded.",
                file=sys.stderr,
            )

    if args.print_result:
        print(json.dumps(event, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
