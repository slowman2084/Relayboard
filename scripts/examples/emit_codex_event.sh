#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [ "$#" -gt 0 ]; then
  CMD=("$@")
else
  CMD=(echo codex-wrapper-smoke)
fi

python3 "$ROOT_DIR/scripts/run_with_event.py" \
  --tool codex-cli \
  --project-path "${PROJECT_PATH:-$PWD}" \
  --task-title "${TASK_TITLE:-Codex task}" \
  --session-hint "${SESSION_HINT:-manual-codex}" \
  --start-text "${START_TEXT:-Started Codex wrapper command.}" \
  --success-text "${SUCCESS_TEXT:-Codex wrapper command completed.}" \
  --failure-text "${FAILURE_TEXT:-Codex wrapper command failed.}" \
  -- "${CMD[@]}"
