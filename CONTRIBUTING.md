# Contributing to Relayboard

Thanks for helping improve Relayboard.

## Before You Start

- Read [README.md](README.md) for the product overview.
- Read [ARCHITECTURE.md](ARCHITECTURE.md) if your change touches event flow, snapshots, or hook installers.
- Prefer small, reviewable pull requests over large rewrites.

## Development Setup

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
python3 -m py_compile scripts/*.py
node --check web/app.js
```

If you want to run the board locally:

```bash
source shell/agents-whiteboard.zsh
python3 scripts/serve.py
```

Then open `http://127.0.0.1:8421`.

## What Good Contributions Look Like

- Keep Relayboard local-first.
- Keep workflow rules explicit and understandable.
- Prefer honest fallbacks over pretending native hook support is broader than it really is.
- Avoid adding cloud dependencies or hidden background services.
- Preserve rollback safety for any config-install change.

## Code and Documentation Guidelines

- Keep patches focused.
- Update docs when behavior changes.
- Add or update tests when you change snapshot, installer, bridge, or server logic.
- Do not commit personal runtime data, local event logs, or machine-specific secrets.

## Pull Request Checklist

- Explain what changed and why.
- Mention any tool or platform assumptions.
- Include tests or a short verification note.
- Call out user-facing behavior changes, especially workflow lane logic or hook installation behavior.

## Scope Notes

Relayboard is intentionally conservative about automation. If a tool's native hook surface is uncertain, prefer `detect -> guide -> render -> dry-run` or wrapper capture instead of unsafe auto-install behavior.
