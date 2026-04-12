# Relayboard

[English](README.md) | [简体中文](README.zh-CN.md) | [日本語](README.ja.md)

Local-first Kanban board for supervising multiple AI agents across projects.

Relayboard turns native hooks, wrapper events, and local snapshots into a calm workflow board. It helps you answer four questions fast:

- What is running right now?
- What is waiting for my input?
- What failed or looks risky?
- What has quietly gone inactive?

No cloud sync. No remote control plane. No daemon required. Everything lives in local files you can inspect.

Current version: `0.1.0`  
Release notes: [CHANGELOG.md](CHANGELOG.md)  
Architecture: [ARCHITECTURE.md](ARCHITECTURE.md)  
Decision flow design: [DECISION_BROKER.md](DECISION_BROKER.md)  
Decision Phase 1 plan: [DECISION_PHASE1_PLAN.md](DECISION_PHASE1_PLAN.md)  
Decision Phase 2 adapters: [DECISION_PHASE2_ADAPTERS.md](DECISION_PHASE2_ADAPTERS.md)  
Quickstart: [QUICKSTART.md](QUICKSTART.md)  
Contributing: [CONTRIBUTING.md](CONTRIBUTING.md)  
License: [LICENSE](LICENSE)

## Why Relayboard

Once you have five or ten agent sessions open, the hard part is no longer starting them. The hard part is keeping state legible.

Relayboard gives you one board with five workflow lanes:

- `Needs attention`
- `Ready to continue`
- `Running`
- `Waiting for you`
- `Recently ended`

It is designed to stay quiet by default, surface risk first, and keep human handoff visible.

It can also pull in a local human todo file and show those items beside AI work, with lightweight project-based linking instead of hard auto-merge.

## What Works Today

- Verified user-scope hook installs for `codex-cli`, `claude-code`, and `codebuddy-ide`
- Wrapper-based lifecycle capture through `scripts/run_with_event.py`
- Daily launchers via `scripts/bin/codexw`, `scripts/bin/claudew`, `scripts/bin/codebuddyw`, and `scripts/bin/cursorw`
- First real soft-block adapters via `scripts/bin/codex-decision`, `scripts/bin/claude-decision`, `scripts/bin/codebuddy-decision`, and `scripts/bin/cursor-decision`
- Native-hook bridge via `scripts/hook_event_bridge.py`
- Async native-hook shim via `scripts/hook_event_async.py`, so existing user-scope hook installs can forward payloads without blocking the IDE
- Local snapshots in `data/snapshot.json`
- Live hook/install status in `data/hook_status.json`
- Optional human task ingestion from `工作日志.todo`
- Dry-run native hook verification without touching your real board data
- Theme and language switching in the UI
- Weak-signal running cards when local AI processes are active but no live hook card has landed yet

## Fast Start

In one terminal:

```bash
source shell/agents-whiteboard.zsh
python3 scripts/serve.py
```

In another terminal:

```bash
source shell/agents-whiteboard.zsh
TASK_TITLE="Codex smoke task" codexw --help
```

Then open [http://127.0.0.1:8421](http://127.0.0.1:8421).

If you use bash instead of zsh:

```bash
source shell/agents-whiteboard.bash
```

## How It Works

```text
launcher / wrapper / native hooks
  -> data/events.ndjson
human todo file
  -> synthetic human tasks
  -> scripts/generate_snapshot.py
  -> data/snapshot.json
  -> data/hook_status.json
  -> static local board
```

The board is useful only if people trust it, so the architecture stays intentionally boring:

- local files
- append-only event log
- read-only human todo import
- atomic snapshot writes
- explicit workflow rules
- no cloud dependency

By default, the human todo import reads `/Users/wenxinhuang/Documents/all_in_one/工作日志.todo`. You can override it with `AGENTS_WHITEBOARD_HUMAN_TODO_PATH=/path/to/file.todo`. When `AGENTS_WHITEBOARD_DATA_DIR` points at a temp or test directory, Relayboard will not read your real todo file unless you explicitly opt in.

## Supported Tools

### Verified live user-scope installs

- `codex-cli`
- `claude-code`
- `codebuddy-ide`

### Safe manual / project-local paths

- `cursor`
- `codebuddy-cli`

### Wrapper fallback

Anything you can launch through `scripts/run_with_event.py` can emit lifecycle events into Relayboard, even if the native hook surface is not yet verified.

## Common Commands

Start the local board:

```bash
python3 scripts/serve.py
```

Append a one-off event:

```bash
python3 scripts/emit_event.py \
  --tool codex-cli \
  --project-path "$PWD" \
  --task-title "Verify hook emission" \
  --status doing \
  --progress-text "Manual smoke test event"
```

Wrap a real command and refresh the board automatically:

```bash
python3 scripts/run_with_event.py \
  --tool codex-cli \
  --task-title "Wrapper smoke" \
  --project-path "$PWD" \
  -- echo "hello from wrapper"
```

Emit a Codex decision request:

```bash
codex-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next implementation path" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite"
```

Resume a fresh Codex session from a resolved Relayboard choice:

```bash
RELAYBOARD_REQUEST_ID=req-123 codexw
```

Resume a fresh Claude session from a resolved Relayboard choice:

```bash
RELAYBOARD_REQUEST_ID=req-123 claudew
```

Resume a fresh CodeBuddy session from a resolved Relayboard choice:

```bash
RELAYBOARD_REQUEST_ID=req-123 codebuddyw
```

Resume a fresh Cursor Agent session from a resolved Relayboard choice:

```bash
RELAYBOARD_REQUEST_ID=req-123 cursorw
```

Inspect tool capability metadata:

```bash
python3 scripts/install_hooks.py emit-capabilities codex-cli
python3 scripts/install_hooks.py emit-capabilities claude-code
python3 scripts/install_hooks.py emit-capabilities cursor
python3 scripts/install_hooks.py emit-capabilities codebuddy-ide
python3 scripts/install_hooks.py emit-capabilities codebuddy-cli
```

Render starter native-hook wiring:

```bash
python3 scripts/install_hooks.py render-template codex-cli
```

Write local example configs:

```bash
python3 scripts/install_hooks.py write-example codex-cli
python3 scripts/install_hooks.py write-example claude-code
python3 scripts/install_hooks.py write-example cursor
python3 scripts/install_hooks.py write-example codebuddy-ide
python3 scripts/install_hooks.py write-example codebuddy-cli
```

Install verified live hooks:

```bash
python3 scripts/install_hooks.py install-user codex-cli
python3 scripts/install_hooks.py install-user claude-code
python3 scripts/install_hooks.py install-user codebuddy-ide
```

Run dry-run hook verification:

```bash
python3 scripts/dry_run_hooks.py --tool codex-cli
python3 scripts/dry_run_hooks.py --tool claude-code
python3 scripts/dry_run_hooks.py --tool cursor
python3 scripts/dry_run_hooks.py --tool codebuddy-ide
python3 scripts/dry_run_hooks.py --tool codebuddy-cli
```

## Project Map

```text
relayboard/
├── web/                  UI
├── data/                 local event log and snapshots
├── scripts/              emitters, wrappers, installers, server
│   ├── bin/              daily launchers: codexw / claudew
│   └── examples/         example wrappers
├── shell/                shell integration snippets
├── tests/                snapshot / installer / emitter tests
├── QUICKSTART.md
├── ARCHITECTURE.md
├── SUPPORT_MATRIX.md
├── CHANGELOG.md
└── VERSION
```

## Safety Model

Automatic config patching is intentionally narrow.

- Verified user-scope auto-install exists only where rollback is known to be safe
- Everything else stays on `detect -> guide -> render -> dry-run`
- Wrapper capture remains the honest fallback when native hooks are uncertain

Relayboard also keeps a hard boundary between observation and future control:

- native hooks mirror lifecycle state
- wrappers / SDK adapters may later request structured human decisions
- prompt hooks should not be used as a universal blocking mechanism

Read the proposed human-in-the-loop design in [DECISION_BROKER.md](DECISION_BROKER.md).

## Notes On Running

The local board now refreshes `snapshot.json` and `hook_status.json` on demand when the browser requests them, with a short TTL. This avoids a common failure mode where the UI keeps showing a stale file even though the underlying agents are still moving.

If `Running` is empty, Relayboard now distinguishes between three cases:

- Fresh live hook events exist, so the real running cards should appear.
- No fresh live hook exists, but wrapper runtime state exists, so the board explains that live hooks have not caught up yet.
- No fresh live hook exists, but local AI-related processes are still visible, so the board shows weak-signal running cards instead of pretending nothing is happening.

That means `Running` stays hook-first, but it no longer goes blind when the signal chain is partially broken.

Read more in [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md).

## Tests

Run the test suite:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## Reset Demo State

If the board gets cluttered with smoke-test data, reset it to the curated baseline:

```bash
python3 scripts/reset_demo_state.py
```
