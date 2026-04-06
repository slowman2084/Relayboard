# Changelog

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
