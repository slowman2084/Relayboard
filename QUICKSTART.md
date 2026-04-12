# Quickstart

Three-minute path to a live local whiteboard.

## 1. Enable the launchers in this shell

```bash
source "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/shell/agents-whiteboard.zsh"
```

If you use bash instead:

```bash
source "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/shell/agents-whiteboard.bash"
```

## 2. Start the whiteboard server

In one terminal:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
python3 scripts/serve.py
```

Open [http://127.0.0.1:8421](http://127.0.0.1:8421).

## 3. Run a wrapped command

In another terminal:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
TASK_TITLE="Codex smoke task" codexw --help
```

Or with Claude:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
TASK_TITLE="Claude smoke task" claudew --help
```

The launcher will:

1. emit a `doing` event
2. run the real command
3. emit a `done` or `failed` event
4. refresh `data/snapshot.json`

## 5. Try the Codex decision adapter

With `codexw` available in your shell, you also get `codex-decision`.

Create a decision request:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
codex-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next implementation path" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite"
```

Then pick an option in Relayboard and read it back later:

```bash
codex-decision status --request-id req-123
codex-decision read --request-id req-123
codex-decision resume-text --request-id req-123
```

Or continue a fresh interactive Codex session directly from that choice:

```bash
RELAYBOARD_REQUEST_ID=req-123 codexw
```

You can also pass it explicitly without exporting an env var:

```bash
codexw --resume-request-id req-123
```

## 6. Try the Claude decision adapter

With `claudew` available in your shell, you also get `claude-decision`.

Create a decision request:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
claude-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next implementation path" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite"
```

Then pick an option in Relayboard and continue a fresh Claude session:

```bash
RELAYBOARD_REQUEST_ID=req-123 claudew
```

## 7. Try the CodeBuddy decision adapter

With `codebuddyw` available in your shell, you also get `codebuddy-decision`.

Create a decision request:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
codebuddy-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next implementation path" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite"
```

Then pick an option in Relayboard and continue a fresh CodeBuddy session:

```bash
RELAYBOARD_REQUEST_ID=req-123 codebuddyw
```

## 8. Try the Cursor decision adapter

With `cursorw` available in your shell, you also get `cursor-decision`.

Create a decision request:

```bash
cd "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard"
cursor-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next implementation path" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite"
```

Then pick an option in Relayboard and continue a fresh Cursor Agent session:

```bash
RELAYBOARD_REQUEST_ID=req-123 cursorw
```

## 4. Check that the board moved

You should now see:

- the task appear on the board
- the latest snapshot time update
- attention / in-progress / done counts refresh automatically

## Common commands

Print shell setup instructions:

```bash
python3 scripts/print_shell_setup.py --shell zsh
```

Run a one-off wrapped command without the launcher:

```bash
python3 scripts/run_with_event.py --tool codex-cli --task-title "Manual wrapper smoke" --project-path "$PWD" -- echo "hello"
```

Inspect adapter status:

```bash
python3 scripts/install_hooks.py detect codex-cli
python3 scripts/install_hooks.py guide codex-cli
```

Run the test suite:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

Reset the board to the curated demo baseline:

```bash
python3 scripts/reset_demo_state.py
```

## Current limits

- automatic config patching is still blocked until a hook surface is verified
- the reliable path today is launcher / wrapper based
- this project is local-first and does not use cloud sync
