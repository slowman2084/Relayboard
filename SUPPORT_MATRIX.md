# AI Tool Support Matrix

This matrix defines the first-wave integration surface for Agents Whiteboard.

Confidence labels:
- `High` — path/capability is well-known or directly documented
- `Medium` — likely correct, verify before shipping
- `Low` — placeholder assumption, do not ship without confirmation

| Tool | Hook / Rule / Script Surface | Likely Config Path | Events We Can Capture in v1 | Can Write Local File? | Scriptable Install? | Fallback | Confidence |
|------|------------------------------|--------------------|-----------------------------|-----------------------|---------------------|----------|------------|
| Codex CLI | Official hooks docs plus project/user hooks.json, gated by `codex_hooks=true` | `~/.codex/hooks.json`, `<repo>/.codex/hooks.json`, plus `~/.codex/config.toml` feature flag | today: wrapper lifecycle via `run_with_event.py` / `codexw`; native starter hooks for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`; soft-block decisions via `codex-decision` | Yes through wrapper path and repo-local example config | Yes for merge-safe user-scope install; project scope still manual | use launcher/wrapper if you do not want user-level config changes | High for config path and hook shape, Medium for user-scope auto-install safety |
| Claude Code | Official settings-file hooks surface with merged user/project/local scopes | `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json` | today: wrapper lifecycle via `run_with_event.py` / `claudew`; native starter hooks for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop`; soft-block decisions via `claude-decision` | Yes through wrapper path and repo-local example config | Yes for merge-safe user-scope install; project scope still manual | prefer project/local settings examples when you do not want shared user hooks | High for config path and hook shape, Medium for user-scope auto-install safety |
| Cursor | Beta hooks with project/user/system hooks.json files plus local `cursor-agent` CLI | `.cursor/hooks.json`, `~/.cursor/hooks.json`, `/etc/cursor/hooks.json`, `~/.local/bin/cursor-agent` | starter native hooks for `sessionStart`, `beforeSubmitPrompt`, `beforeShellExecution`, `afterShellExecution`, `stop`; wrapper lifecycle via `cursorw`; soft-block decisions via `cursor-decision` | Yes through repo-local example config and local agent wrapper | Not yet safely for config patching | prefer local agent wrapper before editing beta hook config | Medium |
| CodeBuddy IDE | Official settings-based hooks compatible with Claude-style config | `~/.codebuddy/settings.json`, `.codebuddy/settings.json`, `.codebuddy/settings.local.json` | native starter hooks for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop` | Yes through repo-local example config | Yes for merge-safe user-scope install; project scope still manual | prefer project/local settings examples when you do not want shared user hooks | Medium |
| CodeBuddy CLI / SDK | Code-registered hook callbacks rather than a single settings file | custom TS/Python SDK entrypoint | starter wiring via `render-template`; verified dry-run coverage for `SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUseFailure`, `SessionEnd`; wrapper lifecycle via `codebuddyw`; soft-block decisions via `codebuddy-decision` | Yes through SDK host code and generated example files | No generic patcher; use generated SDK scaffolds | use wrapper or SDK registration guide | Medium |

## First Release Recommendation

Support only the tools that satisfy all three:

1. Config path is known
2. Hook invocation can run an external local command
3. Install can be rolled back safely

That still means only a narrow slice is verified for automatic config patching today.

The current best candidates are:

- `codex-cli` for config-path detection, wrapper capture, and verified user-scope install
- `claude-code` for config-path detection, wrapper capture, and verified user-scope install
- `codebuddy-ide` for config-path detection, wrapper capture, and verified user-scope install

Everything else should stay out of the first release until the matrix is verified with real configs.

## Required Verification Before Shipping

For each tool before it enters the first release:

- confirm the exact config file path on this machine
- confirm whether managed blocks are safe in that file format
- confirm hook payload shape and what fields are actually available
- confirm rollback restores the pre-install state without duplicates
- confirm the tool can invoke a local Python script without user prompts every time

## Safe v1 Fallback

When hook support is unverified, adapters should not stop at a dead-end error. They should:

1. expose `detect()` so the user can confirm the real config path
2. expose a manual integration guide with safe next steps
3. recommend launcher / wrapper scripts over blind config edits
4. refuse automatic install until the hook surface is documented and rollbackable

## Current Practical Recommendation

Today the honest first-use path is:

1. `detect()` for config-path confidence
2. `guide()` for safe setup instructions
3. `run_with_event.py` or `scripts/bin/codexw` / `scripts/bin/claudew` for real lifecycle capture
4. use the verified user-scope installer for Codex, Claude, or CodeBuddy IDE, or stay on wrapper/manual wiring for everything else

## Research-Backed Capability Metadata

The repo now carries a machine-readable version of the researched hook surface in:

- [install_hooks.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/install_hooks.py)

Use:

- `python3 scripts/install_hooks.py emit-capabilities codex-cli`
- `python3 scripts/install_hooks.py emit-capabilities claude-code`
- `python3 scripts/install_hooks.py emit-capabilities cursor`
- `python3 scripts/install_hooks.py emit-capabilities codebuddy-ide`
- `python3 scripts/install_hooks.py emit-capabilities codebuddy-cli`

This command reports, per tool:

- known config paths
- whether the hook surface is documented
- whether auto-install is considered safe
- supported events
- reliable payload fields
- debug log locations
- transcript locations
- required feature flags

This matters because the product can now reason about native hook capability
without hard-coding those assumptions in the UI or installer docs.

## Starter Native Hook Wiring

The repo now also exposes starter event-command pairs for each researched tool:

- `python3 scripts/install_hooks.py render-template codex-cli`
- `python3 scripts/install_hooks.py render-template claude-code`
- `python3 scripts/install_hooks.py render-template cursor`
- `python3 scripts/install_hooks.py render-template codebuddy-ide`
- `python3 scripts/install_hooks.py render-template codebuddy-cli`

These templates do not pretend to be drop-in vendor config files. They are the
safe bridge layer:

- which events to wire first
- which command to run for each event
- which script turns native hook payloads into whiteboard events

## Project-Local Config Scaffolds

The installer now renders vendor-shaped project examples for the file-based
tools:

- `python3 scripts/install_hooks.py render-config codex-cli`
- `python3 scripts/install_hooks.py render-config claude-code`
- `python3 scripts/install_hooks.py render-config cursor`
- `python3 scripts/install_hooks.py render-config codebuddy-ide`
- `python3 scripts/install_hooks.py render-config codebuddy-cli`

And it can write them into this repo as `.example` files:

- `python3 scripts/install_hooks.py write-example codex-cli`
- `python3 scripts/install_hooks.py write-example claude-code`
- `python3 scripts/install_hooks.py write-example cursor`
- `python3 scripts/install_hooks.py write-example codebuddy-ide`
- `python3 scripts/install_hooks.py write-example codebuddy-cli`

For `codebuddy-cli`, `render-config` and `write-example` generate SDK host
examples rather than a single settings file:

- `.codebuddy/agent-sdk.example.ts`
- `.codebuddy/agent-sdk.example.py`

## Safe Dry-Run Verification

The repo now includes an end-to-end dry-run harness for the file-based native
hook tools:

- `python3 scripts/dry_run_hooks.py --tool codex-cli`
- `python3 scripts/dry_run_hooks.py --tool claude-code`
- `python3 scripts/dry_run_hooks.py --tool cursor`
- `python3 scripts/dry_run_hooks.py --tool codebuddy-ide`
- `python3 scripts/dry_run_hooks.py --tool codebuddy-cli`

This command:

- feeds representative vendor hook payloads into `hook_event_bridge.py`
- writes events, hook session state, and snapshot output into a temporary data directory
- confirms the resulting task lands in the expected whiteboard lane

So we now have a safer confidence ladder:

1. `emit-capabilities`
2. `render-template`
3. `render-config`
4. `dry_run_hooks.py`
5. only then consider editing a real user or project config

## Live User Install

Codex, Claude, and CodeBuddy IDE now have real user-scope management paths in
the repo:

- `python3 scripts/install_hooks.py install-user codex-cli`
- `python3 scripts/install_hooks.py uninstall-user codex-cli`
- `python3 scripts/install_hooks.py install-user claude-code`
- `python3 scripts/install_hooks.py uninstall-user claude-code`
- `python3 scripts/install_hooks.py install-user codebuddy-ide`
- `python3 scripts/install_hooks.py uninstall-user codebuddy-ide`

These flows are intentionally narrower than the generic installer:

- Codex targets only `~/.codex/config.toml` and `~/.codex/hooks.json`
- Claude targets only `~/.claude/settings.json`
- CodeBuddy IDE targets only `~/.codebuddy/settings.json`
- all three merge managed hook groups instead of clobbering the whole user config
- all three record a user-scope manifest so re-runs preserve the original pre-install state
- uninstall removes only the managed hook groups, and Codex disables `codex_hooks` only if this repo enabled it
- all three also refresh `data/hook_status.json`, which the whiteboard uses to show live install and smoke verification state

## Adapter Contract

Every adapter in v1 must implement the same thin contract:

- `detect()` — is this tool present and is the config path real?
- `guide()` — if auto-install is unsafe, print the safest manual path forward
- `install()` — backup + patch managed block + manifest write
- `uninstall()` — restore from manifest/backup or remove managed block
- `emit_capabilities()` — declare which event fields are reliable

No plugin system. No custom framework. Thin adapters only.

For decision-enabled integrations, Phase 2 adds a second thin contract:

- [DECISION_PHASE2_ADAPTERS.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_PHASE2_ADAPTERS.md)

That contract keeps soft-block explicit:

- emit a local `decision_request`
- stop the current flow by convention
- read a later `decision_response`
- continue on the next turn
