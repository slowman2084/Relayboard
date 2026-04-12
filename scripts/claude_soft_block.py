#!/usr/bin/env python3
"""Claude soft-block decision adapter for Relayboard."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.decision_adapter_cli import run_cli


def main() -> int:
    return run_cli(tool="claude-code", assistant_name="Claude")


if __name__ == "__main__":
    raise SystemExit(main())
