#!/usr/bin/env python3
"""Print shell setup instructions for Agents Whiteboard launchers."""

from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELL_FILES = {
    "zsh": ROOT / "shell" / "agents-whiteboard.zsh",
    "bash": ROOT / "shell" / "agents-whiteboard.bash",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shell", choices=sorted(SHELL_FILES), default="zsh")
    args = parser.parse_args()

    shell_file = SHELL_FILES[args.shell]
    print(f"# Temporary for this terminal")
    print(f'source "{shell_file}"')
    print()
    print(f"# Add this line to your ~/.{args.shell}rc when you want it permanently")
    print(f'source "{shell_file}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
