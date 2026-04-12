#!/usr/bin/env python3
"""Minimal no-op hook shim for local Codex tool execution.

Some local shell wrappers expect this file to exist before invoking commands.
The original helper is unavailable in this workspace, so this fallback simply
exits successfully without performing any side effects.
"""

from __future__ import annotations


def main() -> int:
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
