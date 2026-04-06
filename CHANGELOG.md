# Changelog

## 0.1.1 - 2026-04-06

Tightened hook safety and made the board calmer under mixed hook and log input.

### Added

- async native-hook launcher via `scripts/hook_event_async.py`
- derived event ingestion from Codex, Claude Code, CodeBuddy, and Cursor local logs
- tighter lane rules for `Needs attention`, `Running`, `Waiting on you`, and `Ready to continue`
- card badges that explain whether a task has hook activity today or is log-backfilled

### Changed

- managed hook installs now skip prompt-submission hooks by default
- hook normalization now stays observer-only and no longer participates in prompt shaping
- managed hook installs reconcile and remove older managed prompt hooks on reinstall
- snapshot generation now uses hooks for live state and logs primarily for enrichment
- README and architecture docs now document the observer-only hook boundary

### Notes

- verified live user-scope installs remain limited to `codex-cli`, `claude-code`, and `codebuddy-ide`
- Cursor remains diagnostic-first rather than a primary semantic task source

## 0.1.0 - 2026-04-05

Initial local-first working release of Agents Whiteboard.

### Added

- append-only event log plus snapshot pipeline
- quiet-operations-desk whiteboard UI
- wrapper-driven lifecycle capture via `run_with_event.py`
- ready-to-use launchers: `codexw` and `claudew`
- shell setup helpers for zsh and bash
- curated quickstart and demo reset flow
- test coverage for snapshot, installer, wrapper, and shell setup paths

### Notes

- automatic config patching is still intentionally blocked
- reliable v1 usage is launcher / wrapper based, not native tool hooks
