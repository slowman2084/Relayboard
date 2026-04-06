#!/usr/bin/env python3
"""Serve the local whiteboard and snapshot data."""

from __future__ import annotations

import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
import os

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
DATA_DIR = ROOT / "data"
TASK_LANE_OVERRIDES_PATH = DATA_DIR / "task_lane_overrides.json"
PORT = 8421


def read_task_lane_overrides(path: Path = TASK_LANE_OVERRIDES_PATH) -> dict[str, dict[str, str]]:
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
    path: Path = TASK_LANE_OVERRIDES_PATH,
) -> dict[str, dict[str, str]]:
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


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0]
        if clean == "/" or clean == "":
            return str(WEB_DIR / "index.html")
        if clean.startswith("/data/"):
            return str(DATA_DIR / clean.removeprefix("/data/"))
        return str(WEB_DIR / clean.removeprefix("/"))

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        clean = self.path.split("?", 1)[0]
        if clean != "/api/task-lane-overrides":
            self.send_error(404, "Not Found")
            return

        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:  # noqa: BLE001
            self._send_json(400, {"error": "invalid_json"})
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
