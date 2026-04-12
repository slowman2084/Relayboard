#!/usr/bin/env python3
"""Read the latest local decision response for a request."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.decision_store import latest_responses_by_request_id
from scripts.decision_store import load_decision_responses


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--request-id", required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    responses, errors = load_decision_responses()
    if errors:
        print(json.dumps({"errors": errors}, ensure_ascii=False), file=sys.stderr)
    response = latest_responses_by_request_id(responses).get(args.request_id)
    if response is None:
        return 2
    print(json.dumps(response.snapshot_payload(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
