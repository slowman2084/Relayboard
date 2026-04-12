#!/usr/bin/env python3
"""Serve the local whiteboard and snapshot data."""

from __future__ import annotations

import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from datetime import UTC, datetime
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
import threading
import time
import os
import sys

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
PORT = 8421
SNAPSHOT_REFRESH_TTL_SECONDS = 10
HOOK_STATUS_REFRESH_TTL_SECONDS = 10
_REFRESH_LOCK = threading.Lock()
RUNTIME_ROOT = Path.home() / ".relayboard-runtime"
RUNTIME_DATA_DIR = RUNTIME_ROOT / "data"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.decision_store import append_decision_response


def resolve_data_dir() -> Path:
    configured = os.environ.get("AGENTS_WHITEBOARD_DATA_DIR")
    if configured:
        return Path(configured)
    if RUNTIME_DATA_DIR.exists():
        return RUNTIME_DATA_DIR
    return ROOT / "data"


def refresh_env() -> dict[str, str]:
    env = os.environ.copy()
    env["AGENTS_WHITEBOARD_DATA_DIR"] = str(resolve_data_dir())
    return env


def resolve_task_lane_overrides_path() -> Path:
    return resolve_data_dir() / "task_lane_overrides.json"


def resolve_decision_responses_path() -> Path:
    return resolve_data_dir() / "decision_responses.ndjson"


def read_task_lane_overrides(path: Path | None = None) -> dict[str, dict[str, str]]:
    path = path or resolve_task_lane_overrides_path()
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return payload if isinstance(payload, dict) else {}


def atomic_write_json(payload: dict[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", delete=False, dir=path.parent) as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        temp_path = Path(handle.name)
    os.replace(temp_path, path)


def save_task_lane_override(
    task_key: str,
    display_lane: str | None,
    *,
    updated_at: str | None = None,
    path: Path | None = None,
) -> dict[str, dict[str, str]]:
    path = path or resolve_task_lane_overrides_path()
    overrides = read_task_lane_overrides(path)
    if display_lane is None:
        overrides.pop(task_key, None)
    else:
        overrides[task_key] = {
            "display_lane": display_lane,
            "updated_at": updated_at
            or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "source": "manual",
        }
    atomic_write_json(overrides, path)
    return overrides


def refresh_snapshot() -> int:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_snapshot.py")],
        check=False,
        capture_output=True,
        text=True,
        env=refresh_env(),
    )
    return result.returncode


def refresh_hook_status() -> int:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_hook_status.py")],
        check=False,
        capture_output=True,
        text=True,
        env=refresh_env(),
    )
    return result.returncode


def file_age_seconds(path: Path) -> float | None:
    if not path.exists():
        return None
    return max(0.0, time.time() - path.stat().st_mtime)


def refresh_snapshot_if_stale(*, max_age_seconds: int = SNAPSHOT_REFRESH_TTL_SECONDS) -> bool:
    snapshot_path = resolve_data_dir() / "snapshot.json"
    age_seconds = file_age_seconds(snapshot_path)
    if age_seconds is not None and age_seconds <= max_age_seconds:
        return True

    with _REFRESH_LOCK:
        age_seconds = file_age_seconds(snapshot_path)
        if age_seconds is not None and age_seconds <= max_age_seconds:
            return True
        return refresh_snapshot() == 0


def refresh_hook_status_if_stale(*, max_age_seconds: int = HOOK_STATUS_REFRESH_TTL_SECONDS) -> bool:
    hook_status_path = resolve_data_dir() / "hook_status.json"
    age_seconds = file_age_seconds(hook_status_path)
    if age_seconds is not None and age_seconds <= max_age_seconds:
        return True

    with _REFRESH_LOCK:
        age_seconds = file_age_seconds(hook_status_path)
        if age_seconds is not None and age_seconds <= max_age_seconds:
            return True
        return refresh_hook_status() == 0


def save_decision_response(
    request_id: str,
    task_key: str,
    selected_option_id: str,
    *,
    selected_title: str = "",
    updated_at: str | None = None,
    source: str = "relayboard-ui",
    path: Path | None = None,
) -> dict[str, object]:
    path = path or resolve_decision_responses_path()
    return append_decision_response(
        {
            "request_id": request_id,
            "task_key": task_key,
            "selected_option_id": selected_option_id,
            "selected_title": selected_title,
            "timestamp": updated_at
            or datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "source": source,
        },
        path=path,
    )


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0]
        if clean == "/" or clean == "":
            return str(WEB_DIR / "index.html")
        if clean.startswith("/data/"):
            return str(resolve_data_dir() / clean.removeprefix("/data/"))
        return str(WEB_DIR / clean.removeprefix("/"))

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        clean = self.path.split("?", 1)[0]
        if clean == "/data/snapshot.json":
            refresh_snapshot_if_stale()
        elif clean == "/data/hook_status.json":
            refresh_hook_status_if_stale()
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        clean = self.path.split("?", 1)[0]
        if clean == "/api/task-lane-overrides":
            self._handle_task_lane_override()
            return
        if clean == "/api/decision-responses":
            self._handle_decision_response()
            return
        self.send_error(404, "Not Found")

    def _read_json_body(self) -> dict[str, object] | None:
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            self._send_json(400, {"error": "invalid_json"})
            return None
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "invalid_json"})
            return None
        return payload

    def _handle_task_lane_override(self) -> None:
        payload = self._read_json_body()
        if payload is None:
            return

        task_key = str(payload.get("task_key", "")).strip()
        display_lane = payload.get("display_lane")
        updated_at = payload.get("updated_at")
        if not task_key:
            self._send_json(400, {"error": "missing_task_key"})
            return
        if display_lane not in {"DONE", None}:
            self._send_json(400, {"error": "unsupported_lane"})
            return
        if updated_at is not None and not isinstance(updated_at, str):
            self._send_json(400, {"error": "invalid_updated_at"})
            return

        overrides = save_task_lane_override(
            task_key,
            display_lane,
            updated_at=updated_at,
        )
        self._send_json(
            200,
            {
                "ok": True,
                "task_key": task_key,
                "display_lane": display_lane,
                "override": overrides.get(task_key),
            },
        )

    def _handle_decision_response(self) -> None:
        payload = self._read_json_body()
        if payload is None:
            return

        request_id = str(payload.get("request_id", "")).strip()
        task_key = str(payload.get("task_key", "")).strip()
        selected_option_id = str(payload.get("selected_option_id", "")).strip()
        selected_title = str(payload.get("selected_title", "")).strip()
        updated_at = payload.get("updated_at")
        if not request_id:
            self._send_json(400, {"error": "missing_request_id"})
            return
        if not task_key:
            self._send_json(400, {"error": "missing_task_key"})
            return
        if not selected_option_id:
            self._send_json(400, {"error": "missing_selected_option_id"})
            return
        if updated_at is not None and not isinstance(updated_at, str):
            self._send_json(400, {"error": "invalid_updated_at"})
            return

        entry = save_decision_response(
            request_id,
            task_key,
            selected_option_id,
            selected_title=selected_title,
            updated_at=updated_at,
        )
        refresh_code = refresh_snapshot()
        self._send_json(
            200,
            {
                "ok": True,
                "response": entry,
                "snapshot_refreshed": refresh_code == 0,
            },
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=PORT)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Serving Agents Whiteboard on http://127.0.0.1:{args.port}")
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
