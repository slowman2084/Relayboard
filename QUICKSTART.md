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
