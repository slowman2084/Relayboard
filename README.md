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

## What Works Today

- Verified user-scope hook installs for `codex-cli`, `claude-code`, and `codebuddy-ide`
- Wrapper-based lifecycle capture through `scripts/run_with_event.py`
- Daily launchers via `scripts/bin/codexw` and `scripts/bin/claudew`
- Native-hook bridge via `scripts/hook_event_bridge.py`
- Local snapshots in `data/snapshot.json`
- Live hook/install status in `data/hook_status.json`
- Dry-run native hook verification without touching your real board data
- Theme and language switching in the UI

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
  -> scripts/generate_snapshot.py
  -> data/snapshot.json
  -> data/hook_status.json
  -> static local board
```

The board is useful only if people trust it, so the architecture stays intentionally boring:

- local files
- append-only event log
- atomic snapshot writes
- explicit workflow rules
- no cloud dependency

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
