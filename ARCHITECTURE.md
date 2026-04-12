# Architecture

Agents Whiteboard is a local-first supervision loop for multi-AI work.

It is intentionally small:

```text
launcher / wrapper
  -> append-only events.ndjson
  -> generate_snapshot.py
  -> snapshot.json
  -> hook_status.json
  -> static whiteboard UI
```

No daemon. No cloud sync. No remote control plane.

Future human-in-the-loop decision support is described separately in
[DECISION_BROKER.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_BROKER.md).
That proposal is intentionally not part of the v1 runtime contract yet.

## Core pieces

### Event ingestion

- [emit_event.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/emit_event.py)
- [hook_event_bridge.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/hook_event_bridge.py)
- [run_with_event.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/run_with_event.py)
- [codexw](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/codexw)
- [claudew](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/claudew)

`emit_event.py` appends a single normalized event.

`hook_event_bridge.py` is the native-hook entrypoint. It accepts vendor hook
payloads on stdin, keeps lightweight session state in a local JSON file, emits
normalized lifecycle events, and refreshes `snapshot.json`.

For safe verification, ingestion scripts also honor `AGENTS_WHITEBOARD_DATA_DIR`.
That lets us run isolated native-hook dry-runs without polluting the repo's
real `data/` directory.

`run_with_event.py` is the honest v1 integration path. It wraps a real command, emits:

1. `doing`
2. real command execution
3. `done` or `failed`
4. automatic snapshot refresh

This is how we avoid pretending we have native tool hooks when we do not.

### Snapshot generation

- [generate_snapshot.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/generate_snapshot.py)
- [generate_hook_status.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/generate_hook_status.py)

The snapshot generator:

1. reads `data/events.ndjson`
2. deduplicates by `event_id`
3. derives `task_key`
4. maps raw status into canonical state
5. derives whiteboard workflow lanes
6. computes attention reason and board summary
6. writes `data/snapshot.json` atomically
7. refreshes `data/hook_status.json` so the UI can show live install and smoke state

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

## Future decision layer

Relayboard may later grow a local decision broker for human-in-the-loop task
resolution.

If that happens, the control boundary should stay explicit:

- native hooks remain observational
- decision requests come from wrappers, SDK hosts, or explicit tool adapters
- Relayboard stores and renders structured choices
- hard blocking is allowed only on tool-specific, opt-in runtimes we actually control

This avoids turning prompt hooks into a hidden control plane.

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
6. launcher / wrapper or native-hook bridge usage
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

Potential future decision handling is not a contradiction here. It would be a
new, explicit local adapter contract, not a hidden hook-driven orchestration
layer.

## Why this shape

Because it keeps the truth boring.

The board is useful if and only if people trust it. That means:

- local files
- explicit state
- wrapper-first lifecycle capture
- atomic snapshot writes
- no fake “smart” integrations
