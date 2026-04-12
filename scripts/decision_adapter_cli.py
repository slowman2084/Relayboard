#!/usr/bin/env python3
"""Shared soft-block decision adapter CLI helpers."""

from __future__ import annotations

import argparse
import json
import sys

from scripts.decision_store import append_decision_request
from scripts.decision_store import latest_requests_by_request_id
from scripts.decision_store import latest_responses_by_request_id
from scripts.decision_store import load_decision_requests
from scripts.decision_store import load_decision_responses
from scripts.run_with_event import refresh_snapshot


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)

    request_parser = subparsers.add_parser("request")
    request_parser.add_argument("--project-path", required=True)
    request_parser.add_argument("--task-title", required=True)
    request_parser.add_argument("--question", required=True)
    request_parser.add_argument("--session-hint", default="")
    request_parser.add_argument("--recommended-index", type=int, default=1)
    request_parser.add_argument("--blocking-mode", default="soft")
    request_parser.add_argument(
        "--option",
        action="append",
        dest="options",
        required=True,
        help="Repeat for each option shown in Relayboard.",
    )

    read_parser = subparsers.add_parser("read")
    read_parser.add_argument("--request-id", required=True)

    resume_parser = subparsers.add_parser("resume-text")
    resume_parser.add_argument("--request-id", required=True)

    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--request-id", required=True)

    return parser


def build_options(labels: list[str], recommended_index: int) -> tuple[list[dict[str, object]], str | None]:
    options: list[dict[str, object]] = []
    recommended_option_id = None
    for index, title in enumerate(labels, start=1):
        option_id = f"option-{index}"
        if index == recommended_index:
            recommended_option_id = option_id
        options.append(
            {
                "id": option_id,
                "title": title,
                "recommended": index == recommended_index,
            }
        )
    return options, recommended_option_id


def request_choice(args: argparse.Namespace, *, tool: str) -> int:
    options, recommended_option_id = build_options(args.options, args.recommended_index)
    entry = append_decision_request(
        {
            "tool": tool,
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
    payload = {
        "request_id": entry["request_id"],
        "task_title": entry["task_title"],
        "question": entry["question"],
        "options": entry["options"],
        "recommended_option_id": entry.get("recommended_option_id"),
        "relayboard_status": "waiting_for_human_choice",
        "stop_reason": "soft_block",
        "snapshot_refreshed": refresh_code == 0,
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def latest_request_and_response(request_id: str):
    requests, request_errors = load_decision_requests()
    responses, response_errors = load_decision_responses()
    if request_errors:
        print(json.dumps({"errors": request_errors}, ensure_ascii=False), file=sys.stderr)
    if response_errors:
        print(json.dumps({"errors": response_errors}, ensure_ascii=False), file=sys.stderr)
    request = latest_requests_by_request_id(requests).get(request_id)
    response = latest_responses_by_request_id(responses).get(request_id)
    return request, response


def read_choice(args: argparse.Namespace) -> int:
    _, response = latest_request_and_response(args.request_id)
    if response is None:
        return 2
    print(json.dumps(response.snapshot_payload(), ensure_ascii=False))
    return 0


def resume_text(args: argparse.Namespace, *, assistant_name: str) -> int:
    request, response = latest_request_and_response(args.request_id)
    if response is None:
        return 2
    selected_title = response.selected_title or response.selected_option_id
    question = request.question if request else "the previous task"
    print(
        f'Continue the previous {assistant_name} task. The human selected "{selected_title}" for "{question}".'
    )
    return 0


def status(args: argparse.Namespace) -> int:
    request, response = latest_request_and_response(args.request_id)
    payload = {
        "request_id": args.request_id,
        "request_present": request is not None,
        "response_present": response is not None,
        "state": "resolved" if response is not None else "pending" if request is not None else "missing",
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if request is not None else 2


def run_cli(*, tool: str, assistant_name: str) -> int:
    args = build_parser().parse_args()
    if args.command == "request":
        return request_choice(args, tool=tool)
    if args.command == "read":
        return read_choice(args)
    if args.command == "resume-text":
        return resume_text(args, assistant_name=assistant_name)
    if args.command == "status":
        return status(args)
    raise SystemExit(f"Unknown command: {args.command}")
