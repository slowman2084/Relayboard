#!/usr/bin/env python3
"""Append a local decision request and refresh the snapshot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.decision_store import append_decision_request
from scripts.run_with_event import refresh_snapshot


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tool", required=True)
    parser.add_argument("--project-path", default=str(Path.cwd()))
    parser.add_argument("--task-title", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--session-hint", default="")
    parser.add_argument("--blocking-mode", default="soft")
    parser.add_argument(
        "--option",
        action="append",
        dest="options",
        required=True,
        help="Repeat for each option label to show in Relayboard.",
    )
    parser.add_argument(
        "--recommended-index",
        type=int,
        default=1,
        help="1-based index of the recommended option.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    options = []
    recommended_option_id = None
    for index, title in enumerate(args.options, start=1):
        option_id = f"option-{index}"
        if index == args.recommended_index:
            recommended_option_id = option_id
        options.append(
            {
                "id": option_id,
                "title": title,
                "recommended": index == args.recommended_index,
            }
        )

    entry = append_decision_request(
        {
            "tool": args.tool,
            "project_path": args.project_path,
            "session_hint": args.session_hint,
            "task_title": args.task_title,
            "question": args.question,
            "options": options,
            "recommended_option_id": recommended_option_id,
            "blocking_mode": args.blocking_mode,
        }
    )
    refresh_code = refresh_snapshot()
    if refresh_code != 0:
        print(
            f"Warning: snapshot refresh failed with exit code {refresh_code}. "
            "Decision request was still recorded.",
            file=sys.stderr,
        )
    print(json.dumps(entry, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
