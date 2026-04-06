# Architecture

Agents Whiteboard is a local-first supervision loop for multi-AI work.

It is intentionally small:

```text
launcher / wrapper / native hooks
tool transcripts / debug logs
  -> append-only events.ndjson
  -> append-only derived_events.ndjson
  -> collect_log_events.py
  -> generate_snapshot.py
  -> snapshot.json
  -> hook_status.json
  -> static whiteboard UI
```

No daemon. No cloud sync. No remote control plane.

## Core pieces

### Event ingestion

- [emit_event.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/emit_event.py)
- [hook_event_async.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/hook_event_async.py)
- [hook_event_bridge.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/hook_event_bridge.py)
- [run_with_event.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/run_with_event.py)
- [collect_log_events.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/collect_log_events.py)
- [codexw](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/codexw)
- [claudew](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/claudew)

`emit_event.py` appends a single normalized event.

`hook_event_async.py` is the managed hook entrypoint. It captures the vendor
payload, returns immediately to the host tool, and launches background
normalization so Relayboard does not sit on the AI's foreground execution path.

`hook_event_bridge.py` is the normalizer. It accepts vendor hook payloads on
stdin or through a temporary payload file, keeps lightweight session state in a
local JSON file, emits normalized lifecycle events, and refreshes
`snapshot.json`.

The hook boundary is intentionally observer-only:

- no prompt-submission hooks in managed installs
- no hook stdout used to shape the host model prompt
- no transcript-only inference allowed to create `Running` tasks

For safe verification, ingestion scripts also honor `AGENTS_WHITEBOARD_DATA_DIR`.
That lets us run isolated native-hook dry-runs without polluting the repo's
real `data/` directory.

`run_with_event.py` is the honest v1 integration path. It wraps a real command, emits:

1. `doing`
2. real command execution
3. `done` or `failed`
4. automatic snapshot refresh

This is how we avoid pretending we have native tool hooks when we do not.

`collect_log_events.py` is the transcript / debug-log sidecar. It scans local
tool-owned files and writes derived events plus cursor state:

- `data/derived_events.ndjson`
- `data/source_cursors.json`
- `data/source_status.json`

Current log-backed sources:

- Codex sessions from `~/.codex/sessions/**/*.jsonl`, plus legacy `*.json`
- Claude Code project transcripts from `~/.claude/projects/**/*.jsonl`
- CodeBuddy project transcripts from `~/.codebuddy/projects/**/*.jsonl`
- Cursor `cursor.hooks*.log` files for hook-health diagnostics

This keeps direct events and log-derived events separate. Hook / wrapper events
stay the highest-confidence control-plane input, while transcripts and debug
logs backfill or enrich state when live hooks are absent.

### Snapshot generation

- [generate_snapshot.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/generate_snapshot.py)
- [generate_hook_status.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/generate_hook_status.py)

The snapshot generator:

1. refreshes transcript / log-derived events into `data/derived_events.ndjson`
2. reads `data/events.ndjson` and `data/derived_events.ndjson`
3. deduplicates by `event_id`
4. derives `task_key`
5. maps raw status into canonical state
6. derives whiteboard workflow lanes
7. computes attention reason and board summary
8. writes `data/snapshot.json` atomically
9. refreshes `data/hook_status.json` so the UI can show live install and smoke state

Important rules:

- `blocked` outranks `stale`
- stale `doing` tasks move into `ATTENTION`
- `done` tasks do not get fake risk badges
- snapshot publication is atomic

### UI

- [index.html](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/index.html)
- [app.js](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/app.js)
- [styles.css](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/styles.css)

The UI is static and reads only `snapshot.json`.

It also reads `hook_status.json` for the narrow “is this tool really wired and
verified?” strip. That status view is intentionally separate from task flow.

That matters. The browser does not invent state. It does not derive business rules. It renders what the snapshot says.

Current design principles:

- risk-first lanes
- quiet by default
- project-grouped tasks
- remembered expand/collapse state
- explicit degraded / no-tools / no-tasks system states

### Installer boundary

- [install_hooks.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/install_hooks.py)
- [SUPPORT_MATRIX.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/SUPPORT_MATRIX.md)

The installer exists, but automatic patching is still intentionally narrow.

Why:

- Codex uses real `hooks.json` files, but only the user-scope path is verified locally
- Claude uses real settings-file hooks, but only the user-scope merge path is verified locally
- CodeBuddy IDE uses the same settings-file pattern, and the user-scope merge path is also verified locally
- project-scope edits and the remaining tools still stay on the safer manual path

So the real v1 contract is:

1. `detect()`
2. `guide()`
3. `emit-capabilities()`
4. `render-template()`
5. `render-config()` / `write-example()` for project-local scaffolds
6. launcher / wrapper or async native-hook launcher usage
7. automatic install only after hook verification

Codex, Claude, and CodeBuddy IDE are now the first user-scope exceptions: this
repo has merge-safe `install-user` / `uninstall-user` paths for
`~/.codex/config.toml` + `~/.codex/hooks.json`,
`~/.claude/settings.json`, and `~/.codebuddy/settings.json`, backed by user
manifests so re-runs do not lose the original pre-install state.

`codebuddy-cli` stays on a slightly different path. Instead of a single
settings file, the installer renders SDK-host examples such as
`.codebuddy/agent-sdk.example.ts` and `.codebuddy/agent-sdk.example.py`, and
the bridge already understands CodeBuddy-style payload aliases and failure
events like `PostToolUseFailure`.

## Data model

Each event carries:

- `event_id`
- `tool`
- `project_path`
- `session_hint`
- `task_title`
- `status`
- `progress_text`
- `timestamp`

Derived events may also carry source metadata such as:

- `source_kind`
- `source_path`
- `source_offset`
- `confidence`

Each reduced task carries:

- `task_key`
- canonical state
- workflow stage
- display lane
- freshness
- `attention_reason`
- risk badges
- sort priority

The snapshot now also carries `workflow_lanes` so the UI can render the whiteboard
without guessing whether a task belongs in `待开始`, `进行中`, or `待验证`.

## Demo state

- [reset_demo_state.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/reset_demo_state.py)

The repo includes a curated baseline demo state. Use it to clear smoke-test noise before a walkthrough.

## Non-goals for v1

- native config-hook auto-install for unverified tools
- remote sync
- daemonized ingestion service
- orchestration or reverse task assignment
- AI similarity clustering across tasks

## Why this shape

Because it keeps the truth boring.

The board is useful if and only if people trust it. That means:

- local files
- explicit state
- wrapper-first lifecycle capture
- atomic snapshot writes
- no fake “smart” integrations
