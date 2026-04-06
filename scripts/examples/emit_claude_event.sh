#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

if [ "$#" -gt 0 ]; then
  CMD=("$@")
else
  CMD=(echo claude-wrapper-smoke)
fi

python3 "$ROOT_DIR/scripts/run_with_event.py" \
  --tool claude-code \
  --project-path "${PROJECT_PATH:-$PWD}" \
  --task-title "${TASK_TITLE:-Claude task}" \
  --session-hint "${SESSION_HINT:-manual-claude}" \
  --start-text "${START_TEXT:-Started Claude wrapper command.}" \
  --success-text "${SUCCESS_TEXT:-Claude wrapper command completed.}" \
  --failure-text "${FAILURE_TEXT:-Claude wrapper command failed.}" \
  -- "${CMD[@]}"
