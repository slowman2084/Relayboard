#!/usr/bin/env python3
"""Installer skeleton with backup, managed block, manifest, and rollback boundaries."""

from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data"
MANIFEST_DIR = DATA_DIR / "manifests"
EMITTER_PATH = ROOT / "scripts" / "emit_event.py"
HOOK_BRIDGE_PATH = ROOT / "scripts" / "hook_event_bridge.py"
HOOK_LAUNCHER_PATH = ROOT / "scripts" / "hook_event_async.py"
EXAMPLES_DIR = ROOT / "scripts" / "examples"

MANAGED_START = "# >>> agents-whiteboard managed block >>>"
MANAGED_END = "# <<< agents-whiteboard managed block <<<"


@dataclass
class ToolConfig:
    name: str
    config_path: Path
    hook_snippet: str
    hook_surface_verified: bool
    capability_summary: str
    manual_steps: list[str]
    auto_install_safe: bool | None = None
    config_paths: list[Path] = field(default_factory=list)
    supported_events: list[str] = field(default_factory=list)
    reliable_fields: list[str] = field(default_factory=list)
    debug_log_paths: list[str] = field(default_factory=list)
    transcript_paths: list[str] = field(default_factory=list)
    feature_flags: list[str] = field(default_factory=list)
    starter_events: list[str] = field(default_factory=list)

    @property
    def install_allowed(self) -> bool:
        if self.auto_install_safe is None:
            return self.hook_surface_verified
        return self.auto_install_safe

    @property
    def all_config_paths(self) -> list[Path]:
        return self.config_paths or [self.config_path]


def get_supported_tools() -> dict[str, ToolConfig]:
    home = Path.home()
    return {
        "codex-cli": ToolConfig(
            name="codex-cli",
            config_path=home / ".codex" / "hooks.json",
            hook_snippet=f'[agents_whiteboard]\ncommand = "python3 {EMITTER_PATH}"\n',
            hook_surface_verified=True,
            auto_install_safe=False,
            capability_summary="Official docs describe a hooks surface, but this repo does not yet auto-patch Codex configs safely.",
            manual_steps=[
                "Confirm ~/.codex/config.toml exists and enable the experimental hooks feature before expecting native hooks to fire.",
                "Use ~/.codex/hooks.json or <repo>/.codex/hooks.json for hook definitions instead of inventing a custom config surface.",
                "Start with command hooks for SessionStart, PreToolUse, PostToolUse, and Stop.",
                "Inspect ~/.codex/logs/codex-tui.log and ~/.codex/sessions/ when validating the real payload shape on this machine.",
                "Until native hook payloads are validated locally, keep the wrapper path as the honest fallback.",
                f"Daily launcher: {ROOT / 'scripts' / 'bin' / 'codexw'}",
                f"Example wrapper: {EXAMPLES_DIR / 'emit_codex_event.sh'}",
                f'Start with: python3 "{ROOT / "scripts" / "run_with_event.py"}" --tool codex-cli --task-title "Codex task" --project-path "$PWD" -- echo "codex wrapper smoke"',
            ],
            config_paths=[
                home / ".codex" / "hooks.json",
                ROOT / ".codex" / "hooks.json",
                home / ".codex" / "config.toml",
            ],
            supported_events=["SessionStart", "PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop"],
            reliable_fields=[
                "session_id",
                "transcript_path",
                "cwd",
                "hook_event_name",
                "model",
                "tool_name",
                "tool_input.command",
                "tool_response",
                "prompt",
                "last_assistant_message",
            ],
            debug_log_paths=[
                str(home / ".codex" / "logs" / "codex-tui.log"),
            ],
            transcript_paths=[
                str(home / ".codex" / "sessions"),
            ],
            feature_flags=[
                "codex_hooks=true in ~/.codex/config.toml",
            ],
            starter_events=["SessionStart", "PreToolUse", "PostToolUse", "Stop"],
        ),
        "claude-code": ToolConfig(
            name="claude-code",
            config_path=home / ".claude" / "settings.json",
            hook_snippet=json.dumps(
                {
                    "hooks": {
                        "SessionStart": [
                            {
                                "hooks": [
                                    {
                                        "type": "command",
                                        "command": f"python3 {EMITTER_PATH}",
                                    }
                                ]
                            }
                        ]
                    }
                },
                ensure_ascii=False,
            ),
            hook_surface_verified=True,
            auto_install_safe=False,
            capability_summary="Official docs describe Claude hooks in settings.json clearly, but this repo still avoids blind config patching across user and project scopes.",
            manual_steps=[
                "Use ~/.claude/settings.json, <project>/.claude/settings.json, or <project>/.claude/settings.local.json for hook definitions.",
                "Start with command hooks around SessionStart, PreToolUse, PostToolUse, and Stop before you try anything fancier.",
                "Use ~/.claude/debug/ and ~/.claude/projects/ to inspect real hook execution and transcript payloads.",
                "Keep the wrapper path as fallback until we verify merge behavior across scopes and safe managed edits.",
                f"Daily launcher: {ROOT / 'scripts' / 'bin' / 'claudew'}",
                f"Example wrapper: {EXAMPLES_DIR / 'emit_claude_event.sh'}",
                f'Start with: python3 "{ROOT / "scripts" / "run_with_event.py"}" --tool claude-code --task-title "Claude task" --project-path "$PWD" -- echo "claude wrapper smoke"',
            ],
            config_paths=[
                home / ".claude" / "settings.json",
                ROOT / ".claude" / "settings.json",
                ROOT / ".claude" / "settings.local.json",
            ],
            supported_events=[
                "PreToolUse",
                "PostToolUse",
                "Notification",
                "UserPromptSubmit",
                "Stop",
                "SubagentStop",
                "PreCompact",
                "SessionStart",
                "SessionEnd",
            ],
            reliable_fields=[
                "session_id",
                "transcript_path",
                "cwd",
                "permission_mode",
                "hook_event_name",
                "tool_name",
                "tool_input",
                "tool_response",
                "prompt",
                "last_assistant_message",
            ],
            debug_log_paths=[
                str(home / ".claude" / "debug"),
            ],
            transcript_paths=[
                str(home / ".claude" / "projects"),
            ],
            starter_events=["SessionStart", "PreToolUse", "PostToolUse", "Stop"],
        ),
        "cursor": ToolConfig(
            name="cursor",
            config_path=ROOT / ".cursor" / "hooks.json",
            hook_snippet=f'{{"hooks":[{{"event":"beforeShellExecution","command":"python3 {EMITTER_PATH}"}}]}}',
            hook_surface_verified=True,
            auto_install_safe=False,
            capability_summary="Cursor Beta hooks are documented, but automatic patching is still blocked until we validate JSON shape and rollback behavior.",
            manual_steps=[
                "Prefer project-level .cursor/hooks.json first so the setup stays local to the repo.",
                "Start with beforeShellExecution and afterShellExecution before branching into file or MCP events.",
                "Use Cursor's logs folder from the app support directory, not the project tree, when debugging.",
                "Treat Cursor hooks as beta until we validate failClosed, matcher, and loop_limit behavior locally.",
            ],
            config_paths=[
                ROOT / ".cursor" / "hooks.json",
                home / ".cursor" / "hooks.json",
                Path("/etc/cursor/hooks.json"),
            ],
            supported_events=[
                "beforeSubmitPrompt",
                "beforeShellExecution",
                "afterShellExecution",
                "beforeMCPExecution",
                "afterMCPExecution",
                "beforeReadFile",
                "afterReadFile",
                "afterFileEdit",
                "sessionStart",
                "sessionEnd",
                "stop",
            ],
            reliable_fields=[
                "conversation_id",
                "generation_id",
                "hook_event_name",
                "workspace_roots",
                "command",
                "cwd",
                "prompt",
                "attachments",
                "path",
                "edit",
            ],
            debug_log_paths=[
                str(home / "Library" / "Application Support" / "Cursor" / "logs"),
            ],
            transcript_paths=[
                str(home / "Library" / "Application Support" / "Cursor"),
            ],
            starter_events=["sessionStart", "beforeShellExecution", "afterShellExecution", "stop"],
        ),
        "codebuddy-ide": ToolConfig(
            name="codebuddy-ide",
            config_path=home / ".codebuddy" / "settings.json",
            hook_snippet=f'{{"hooks":[{{"event":"PreToolUse","command":"python3 {EMITTER_PATH}"}}]}}',
            hook_surface_verified=True,
            auto_install_safe=False,
            capability_summary="CodeBuddy IDE docs describe a hook surface, but we have not yet implemented safe managed edits for merged user/project settings.",
            manual_steps=[
                "Check both ~/.codebuddy/settings.json and <project>/.codebuddy/settings.json before deciding where the hook should live.",
                "Use command hooks first and validate merged behavior with settings.local.json before attempting any automatic edits.",
                "Tail ~/.codebuddy/logs/agent-craft.log while verifying payloads.",
                "Keep wrapper launchers available as fallback until the IDE path is verified end-to-end.",
            ],
            config_paths=[
                home / ".codebuddy" / "settings.json",
                ROOT / ".codebuddy" / "settings.json",
                ROOT / ".codebuddy" / "settings.local.json",
            ],
            supported_events=[
                "PreToolUse",
                "PostToolUse",
                "Notification",
                "UserPromptSubmit",
                "Stop",
                "SubagentStop",
                "PreCompact",
                "SessionStart",
                "SessionEnd",
            ],
            reliable_fields=[
                "session_id",
                "transcript_path",
                "cwd",
                "permission_mode",
                "hook_event_name",
                "tool_name",
                "tool_input",
                "tool_response",
                "prompt",
                "source",
            ],
            debug_log_paths=[
                str(home / ".codebuddy" / "logs" / "agent-craft.log"),
            ],
            transcript_paths=[
                str(home / ".codebuddy" / "projects"),
                str(ROOT / ".codebuddy" / "chat-history"),
            ],
            starter_events=["SessionStart", "PreToolUse", "PostToolUse", "Stop"],
        ),
        "codebuddy-cli": ToolConfig(
            name="codebuddy-cli",
            config_path=ROOT / ".codebuddy" / "agent-sdk.example.ts",
            hook_snippet='hooks.register("PreToolUse", callback)',
            hook_surface_verified=True,
            auto_install_safe=False,
            capability_summary="CodeBuddy CLI / Agent SDK hooks are code-registered rather than settings-file driven, so this repo can guide but not auto-install them.",
            manual_steps=[
                "Register hooks in your Agent SDK entrypoint rather than expecting a standalone settings file.",
                "Start with SessionStart, PreToolUse, PostToolUse, PostToolUseFailure, and SessionEnd.",
                "Write logs explicitly from your SDK host so the whiteboard can trust what happened.",
                "Use wrapper capture until the SDK registration path is verified in your local runtime.",
            ],
            config_paths=[
                ROOT / ".codebuddy" / "agent-sdk.example.ts",
                ROOT / ".codebuddy" / "agent-sdk.example.py",
            ],
            supported_events=[
                "PreToolUse",
                "PostToolUse",
                "PostToolUseFailure",
                "UserPromptSubmit",
                "SessionStart",
                "SessionEnd",
                "WorktreeCreate",
                "WorktreeRemove",
            ],
            reliable_fields=[
                "session_id",
                "transcript_path",
                "cwd",
                "tool_name",
                "tool_input",
                "tool_response",
            ],
            debug_log_paths=[
                str(home / ".codebuddy" / "logs" / "agent-craft.log"),
                str(home / ".codebuddy" / "bash-command.log"),
            ],
            starter_events=["SessionStart", "PreToolUse", "PostToolUse", "PostToolUseFailure", "SessionEnd"],
        ),
    }


def backup_path_for(path: Path) -> Path:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return path.with_suffix(path.suffix + f".{timestamp}.bak")


def ensure_managed_block(original: str, snippet: str) -> str:
    if MANAGED_START in original and MANAGED_END in original:
        return original
    block = f"\n{MANAGED_START}\n{snippet.rstrip()}\n{MANAGED_END}\n"
    return original.rstrip() + block


def install(tool_name: str) -> Path:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")

    tool = tools[tool_name]
    if not tool.install_allowed:
        raise SystemExit(
            f"{tool_name} detection is ready, but automatic install is blocked: {tool.capability_summary}"
        )
    tool.config_path.parent.mkdir(parents=True, exist_ok=True)
    original = tool.config_path.read_text(encoding="utf-8") if tool.config_path.exists() else ""
    backup_path = backup_path_for(tool.config_path)
    if tool.config_path.exists():
        shutil.copy2(tool.config_path, backup_path)

    updated = ensure_managed_block(original, tool.hook_snippet)
    tool.config_path.write_text(updated, encoding="utf-8")

    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = MANIFEST_DIR / f"{tool.name}.json"
    manifest_path.write_text(
        json.dumps(
            {
                "tool": tool.name,
                "config_path": str(tool.config_path),
                "backup_path": str(backup_path) if tool.config_path.exists() else None,
                "installed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest_path


def uninstall(tool_name: str) -> None:
    manifest_path = MANIFEST_DIR / f"{tool_name}.json"
    if not manifest_path.exists():
        raise SystemExit(f"No manifest found for {tool_name}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config_path = Path(manifest["config_path"])
    backup_path = Path(manifest["backup_path"]) if manifest.get("backup_path") else None

    if backup_path and backup_path.exists():
        shutil.copy2(backup_path, config_path)
    elif config_path.exists():
        current = config_path.read_text(encoding="utf-8")
        if MANAGED_START in current and MANAGED_END in current:
            before, _, rest = current.partition(MANAGED_START)
            _, _, after = rest.partition(MANAGED_END)
            config_path.write_text((before + after).strip() + "\n", encoding="utf-8")
    manifest_path.unlink(missing_ok=True)


def detect(tool_name: str) -> dict[str, str | bool]:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")
    tool = tools[tool_name]
    existing_config_paths = [str(path) for path in tool.all_config_paths if path.exists()]
    return {
        "tool": tool.name,
        "config_path": str(tool.config_path),
        "config_paths": [str(path) for path in tool.all_config_paths],
        "config_exists": tool.config_path.exists(),
        "hook_surface_verified": tool.hook_surface_verified,
        "auto_install_safe": tool.install_allowed,
        "capability_summary": tool.capability_summary,
        "emitter_path": str(EMITTER_PATH),
        "existing_config_paths": existing_config_paths,
        "feature_flags": tool.feature_flags,
    }


def manual_guide(tool_name: str) -> dict[str, str | bool | list[str]]:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")
    tool = tools[tool_name]
    return {
        "tool": tool.name,
        "config_path": str(tool.config_path),
        "config_exists": tool.config_path.exists(),
        "hook_surface_verified": tool.hook_surface_verified,
        "auto_install_safe": tool.install_allowed,
        "capability_summary": tool.capability_summary,
        "config_paths": [str(path) for path in tool.all_config_paths],
        "manual_steps": tool.manual_steps,
        "supported_events": tool.supported_events,
        "reliable_fields": tool.reliable_fields,
        "debug_log_paths": tool.debug_log_paths,
        "transcript_paths": tool.transcript_paths,
        "feature_flags": tool.feature_flags,
    }


def emit_capabilities(tool_name: str) -> dict[str, str | bool | list[str]]:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")
    tool = tools[tool_name]
    return {
        "tool": tool.name,
        "hook_surface_verified": tool.hook_surface_verified,
        "auto_install_safe": tool.install_allowed,
        "capability_summary": tool.capability_summary,
        "config_paths": [str(path) for path in tool.all_config_paths],
        "supported_events": tool.supported_events,
        "reliable_fields": tool.reliable_fields,
        "debug_log_paths": tool.debug_log_paths,
        "transcript_paths": tool.transcript_paths,
        "feature_flags": tool.feature_flags,
    }


def render_template(tool_name: str) -> dict[str, str | bool | list[dict[str, str]] | list[str]]:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")
    tool = tools[tool_name]
    starter_events = tool.starter_events or tool.supported_events
    bridge_command = f'python3 "{HOOK_LAUNCHER_PATH}" --tool {tool.name}'
    starter_hooks = [
        {
            "event": event_name,
            "command": f'{bridge_command} --event-name "{event_name}"',
        }
        for event_name in starter_events
    ]
    return {
        "tool": tool.name,
        "auto_install_safe": tool.install_allowed,
        "capability_summary": tool.capability_summary,
        "config_paths": [str(path) for path in tool.all_config_paths],
        "hook_bridge_command": bridge_command,
        "starter_events": starter_events,
        "starter_hooks": starter_hooks,
        "notes": [
            "Map these event-command pairs into the tool's official native hooks schema.",
            "This repo still treats automatic native-hook installation as unsafe until rollback and merge behavior are verified locally.",
            "The async hook launcher returns immediately, then hands off to the bridge in the background to append normalized events and refresh snapshot.json.",
        ],
    }


def path_is_under_root(path: Path) -> bool:
    try:
        path.relative_to(ROOT)
    except ValueError:
        return False
    return True


def project_config_path_for(tool: ToolConfig) -> Path:
    for path in tool.all_config_paths:
        if path_is_under_root(path):
            return path
    return tool.config_path


def example_path_for(tool: ToolConfig) -> Path:
    project_path = project_config_path_for(tool)
    return project_path.with_name(project_path.name + ".example")


def bridge_command_for(tool_name: str, event_name: str | None = None) -> str:
    command = f"python3 {shlex.quote(str(HOOK_LAUNCHER_PATH))} --tool {shlex.quote(tool_name)}"
    if event_name:
        command += f" --event-name {shlex.quote(event_name)}"
    return command


def render_json_text(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def read_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return {}
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise SystemExit(f"Expected JSON object in {path}")
    return payload


def write_json_file(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_json_text(payload), encoding="utf-8")


def user_manifest_path(tool_name: str) -> Path:
    return MANIFEST_DIR / f"{tool_name}.user.json"


def codex_config_path() -> Path:
    return Path.home() / ".codex" / "config.toml"


def codex_hooks_path() -> Path:
    return Path.home() / ".codex" / "hooks.json"


def claude_settings_path() -> Path:
    return Path.home() / ".claude" / "settings.json"


def codebuddy_settings_path() -> Path:
    return Path.home() / ".codebuddy" / "settings.json"


def codex_feature_enabled(path: Path | None = None) -> bool:
    path = path or codex_config_path()
    if not path.exists():
        return False
    payload = tomllib.loads(path.read_text(encoding="utf-8"))
    return bool(payload.get("features", {}).get("codex_hooks"))


def ensure_codex_feature_enabled() -> tuple[bool, str]:
    before = codex_feature_enabled()
    if before:
        return before, "already-enabled"
    result = subprocess.run(
        ["codex", "features", "enable", "codex_hooks"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "Failed to enable codex_hooks.")
    if not codex_feature_enabled():
        raise SystemExit("Codex reported success enabling codex_hooks, but config.toml does not reflect it.")
    return before, "enabled"


def disable_codex_feature() -> str:
    result = subprocess.run(
        ["codex", "features", "disable", "codex_hooks"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "Failed to disable codex_hooks.")
    return "disabled"


def hook_command_identity(hook: dict[str, Any]) -> tuple[Any, ...]:
    return (
        hook.get("type"),
        hook.get("command"),
        hook.get("statusMessage"),
        hook.get("timeout"),
    )


def hook_group_identity(group: dict[str, Any]) -> tuple[Any, ...]:
    hooks = group.get("hooks", [])
    normalized_hooks = tuple(hook_command_identity(hook) for hook in hooks if isinstance(hook, dict))
    return (
        group.get("matcher"),
        normalized_hooks,
    )


def merge_hook_payload(existing: dict[str, Any], desired: dict[str, Any]) -> tuple[dict[str, Any], int]:
    merged = json.loads(json.dumps(existing or {}))
    merged_hooks = merged.setdefault("hooks", {})
    if not isinstance(merged_hooks, dict):
        raise SystemExit("Existing hooks.json has a non-object 'hooks' field.")

    additions = 0
    for event_name, desired_groups in desired.get("hooks", {}).items():
        current_groups = merged_hooks.setdefault(event_name, [])
        if not isinstance(current_groups, list):
            raise SystemExit(f"Existing hooks.json event {event_name!r} is not a list.")
        existing_ids = {hook_group_identity(group) for group in current_groups if isinstance(group, dict)}
        for group in desired_groups:
            identity = hook_group_identity(group)
            if identity in existing_ids:
                continue
            current_groups.append(group)
            existing_ids.add(identity)
            additions += 1
    return merged, additions


def remove_hook_payload(current: dict[str, Any], removal: dict[str, Any]) -> tuple[dict[str, Any], int]:
    updated = json.loads(json.dumps(current or {}))
    hooks = updated.get("hooks", {})
    if not isinstance(hooks, dict):
        raise SystemExit("Current hooks.json has a non-object 'hooks' field.")

    removed = 0
    for event_name, groups_to_remove in removal.get("hooks", {}).items():
        current_groups = hooks.get(event_name, [])
        if not isinstance(current_groups, list):
            continue
        removal_ids = {hook_group_identity(group) for group in groups_to_remove if isinstance(group, dict)}
        kept_groups = []
        for group in current_groups:
            if not isinstance(group, dict):
                kept_groups.append(group)
                continue
            if hook_group_identity(group) in removal_ids:
                removed += 1
                continue
            kept_groups.append(group)
        if kept_groups:
            hooks[event_name] = kept_groups
        else:
            hooks.pop(event_name, None)

    if not hooks:
        updated.pop("hooks", None)
    return updated, removed


def command_hook(command: str, *, timeout: int | None = None, status_message: str | None = None) -> dict[str, Any]:
    hook: dict[str, Any] = {
        "type": "command",
        "command": command,
    }
    if timeout is not None:
        hook["timeout"] = timeout
    if status_message:
        hook["statusMessage"] = status_message
    return hook


def matcher_group(
    *,
    command: str,
    matcher: str | None = None,
    timeout: int | None = None,
    status_message: str | None = None,
) -> dict[str, Any]:
    group: dict[str, Any] = {
        "hooks": [command_hook(command, timeout=timeout, status_message=status_message)],
    }
    if matcher:
        group["matcher"] = matcher
    return group


def render_codex_config(tool: ToolConfig) -> tuple[str, list[str]]:
    payload = {
        "hooks": {
            "SessionStart": [
                matcher_group(
                    command=bridge_command_for(tool.name, "SessionStart"),
                    matcher="startup|resume",
                    status_message="Syncing whiteboard session",
                )
            ],
            "PreToolUse": [
                matcher_group(
                    command=bridge_command_for(tool.name, "PreToolUse"),
                    matcher="Bash",
                    status_message="Tracking Bash step",
                )
            ],
            "PostToolUse": [
                matcher_group(
                    command=bridge_command_for(tool.name, "PostToolUse"),
                    matcher="Bash",
                    status_message="Updating whiteboard",
                )
            ],
            "Stop": [
                matcher_group(command=bridge_command_for(tool.name, "Stop"))
            ],
        }
    }
    notes = [
        "Requires codex_hooks=true in ~/.codex/config.toml before Codex will execute native hooks.",
        "This example targets the project-local .codex/hooks.json path and uses the repo's async hook launcher with an absolute path.",
        "Prompt-submission hooks are intentionally omitted so the bridge stays observer-only and cannot feed extra context back into the model path.",
        "The launcher exits immediately and pushes event normalization into a background process so hook latency does not sit on Codex's foreground path.",
        "Official Codex docs recommend resolving repo-local hooks from the git root because Codex may start from a subdirectory.",
    ]
    return render_json_text(payload), notes


def render_claude_like_settings(tool: ToolConfig) -> tuple[str, list[str]]:
    matcher = "Bash|Write|Edit"
    payload = {
        "hooks": {
            "SessionStart": [
                matcher_group(command=bridge_command_for(tool.name, "SessionStart"), timeout=30)
            ],
            "PreToolUse": [
                matcher_group(
                    command=bridge_command_for(tool.name, "PreToolUse"),
                    matcher=matcher,
                    timeout=30,
                )
            ],
            "PostToolUse": [
                matcher_group(
                    command=bridge_command_for(tool.name, "PostToolUse"),
                    matcher=matcher,
                    timeout=30,
                )
            ],
            "Stop": [
                matcher_group(command=bridge_command_for(tool.name, "Stop"), timeout=30)
            ],
        }
    }
    if tool.name == "claude-code":
        notes = [
            "Claude project hooks live in .claude/settings.json or .claude/settings.local.json, not hooks.json.",
            "This starter focuses on SessionStart plus a conservative Bash|Write|Edit matcher for tool lifecycle events.",
            "Prompt-submission hooks are intentionally omitted so the bridge stays observer-only and never participates in prompt shaping.",
            "The launcher exits immediately and lets the bridge normalize events in the background so Claude's foreground flow stays untouched.",
            "If you only want local machine changes, copy this example into .claude/settings.local.json instead of the shareable settings.json.",
        ]
    else:
        notes = [
            "CodeBuddy IDE merges user, project, and local settings scopes, so this example targets the project-level .codebuddy/settings.json file only.",
            "CodeBuddy requires hook changes to be reviewed in the /hooks panel before they take effect in the current session.",
            "Prompt-submission hooks are intentionally omitted so the bridge stays observer-only and never participates in prompt shaping.",
            "The launcher exits immediately and lets the bridge normalize events in the background so CodeBuddy's foreground flow stays untouched.",
            "Use absolute paths or $CODEBUDDY_PROJECT_DIR-derived paths when adapting this example outside the repo.",
        ]
    return render_json_text(payload), notes


def render_cursor_config(tool: ToolConfig) -> tuple[str, list[str]]:
    payload = {
        "version": 1,
        "hooks": {
            "sessionStart": [
                matcher_group(command=bridge_command_for(tool.name, "sessionStart"))
            ],
            "beforeShellExecution": [
                matcher_group(command=bridge_command_for(tool.name, "beforeShellExecution"))
            ],
            "afterShellExecution": [
                matcher_group(command=bridge_command_for(tool.name, "afterShellExecution"))
            ],
            "stop": [
                matcher_group(command=bridge_command_for(tool.name, "stop"))
            ],
        },
    }
    notes = [
        "Cursor Beta hooks are still evolving, so this example intentionally starts with session, shell, and stop events only.",
        "This starter intentionally skips beforeSubmitPrompt so the bridge stays observer-only and cannot feed extra context into prompt submission.",
        "The launcher exits immediately and lets the bridge normalize events in the background so Cursor's shell path stays lightweight.",
        "If you validate this in Cursor CLI first, start with beforeShellExecution and afterShellExecution because those are the safest observable events.",
        "The official docs expose additional per-hook options like matcher, failClosed, and loop_limit, but this starter keeps the shape minimal.",
    ]
    return render_json_text(payload), notes


def render_codebuddy_cli_sdk(tool: ToolConfig) -> tuple[str, str, list[str]]:
    ts_contents = f"""import {{ hooks }} from "@codebuddy/agent-sdk";
import {{ spawn }} from "node:child_process";

function emitHookEvent(eventName: string, payload: unknown) {{
  return new Promise<void>((resolve, reject) => {{
    const child = spawn(
      "python3",
      [
        "{HOOK_LAUNCHER_PATH}",
        "--tool",
        "{tool.name}",
        "--event-name",
        eventName,
      ],
      {{
        stdio: ["pipe", "inherit", "inherit"],
        cwd: process.cwd(),
      }},
    );

    child.stdin.write(JSON.stringify(payload));
    child.stdin.end();
    child.on("exit", (code) => {{
      if (code === 0) {{
        resolve();
        return;
      }}
      reject(new Error(`hook launcher exited with code ${{code}}`));
    }});
  }});
}}

hooks.register("SessionStart", async (payload) => {{
  await emitHookEvent("SessionStart", payload);
}});

hooks.register("PreToolUse", async (payload) => {{
  await emitHookEvent("PreToolUse", payload);
}});

hooks.register("PostToolUse", async (payload) => {{
  await emitHookEvent("PostToolUse", payload);
}});

hooks.register("PostToolUseFailure", async (payload) => {{
  await emitHookEvent("PostToolUseFailure", payload);
}});

hooks.register("SessionEnd", async (payload) => {{
  await emitHookEvent("SessionEnd", payload);
}});
"""

    py_contents = f"""import json
import subprocess


def emit_hook_event(event_name: str, payload: dict) -> None:
    subprocess.run(
        [
            "python3",
            "{HOOK_LAUNCHER_PATH}",
            "--tool",
            "{tool.name}",
            "--event-name",
            event_name,
        ],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        check=True,
    )


def register_codebuddy_hooks(hooks) -> None:
    hooks.register("SessionStart", lambda payload: emit_hook_event("SessionStart", payload))
    hooks.register("PreToolUse", lambda payload: emit_hook_event("PreToolUse", payload))
    hooks.register("PostToolUse", lambda payload: emit_hook_event("PostToolUse", payload))
    hooks.register("PostToolUseFailure", lambda payload: emit_hook_event("PostToolUseFailure", payload))
    hooks.register("SessionEnd", lambda payload: emit_hook_event("SessionEnd", payload))
"""

    notes = [
        "CodeBuddy CLI / Agent SDK hooks are registered in code, so this scaffold gives you copy-pasteable TypeScript and Python entrypoints rather than a settings file.",
        "The launcher expects JSON on stdin, returns immediately, and lets the bridge append normalized events plus refresh snapshot.json in the background.",
        "Prompt-submission hooks are intentionally omitted so the bridge stays observer-only and never participates in prompt shaping.",
        "Keep the event names aligned with your runtime: SessionStart, PreToolUse, PostToolUse, PostToolUseFailure, and SessionEnd.",
    ]
    return ts_contents, py_contents, notes


def render_config(tool_name: str) -> dict[str, str | bool | list[str]]:
    tools = get_supported_tools()
    if tool_name not in tools:
        raise SystemExit(f"Unsupported tool: {tool_name}")

    tool = tools[tool_name]
    if tool_name == "codex-cli":
        contents, notes = render_codex_config(tool)
    elif tool_name in {"claude-code", "codebuddy-ide"}:
        contents, notes = render_claude_like_settings(tool)
    elif tool_name == "cursor":
        contents, notes = render_cursor_config(tool)
    elif tool_name == "codebuddy-cli":
        contents, python_contents, notes = render_codebuddy_cli_sdk(tool)
        target_path = ROOT / ".codebuddy" / "agent-sdk.example.ts"
        example_path = target_path
        return {
            "tool": tool.name,
            "target_path": str(target_path),
            "example_path": str(example_path),
            "auto_install_safe": tool.install_allowed,
            "capability_summary": tool.capability_summary,
            "contents": contents,
            "extra_files": [
                {
                    "path": str(ROOT / ".codebuddy" / "agent-sdk.example.py"),
                    "contents": python_contents,
                }
            ],
            "notes": notes,
        }
    else:
        raise SystemExit(f"No config scaffold available for {tool_name}")

    target_path = project_config_path_for(tool)
    example_path = example_path_for(tool)
    return {
        "tool": tool.name,
        "target_path": str(target_path),
        "example_path": str(example_path),
        "auto_install_safe": tool.install_allowed,
        "capability_summary": tool.capability_summary,
        "contents": contents,
        "notes": notes,
    }


def write_example(tool_name: str) -> dict[str, str | list[str]]:
    rendered = render_config(tool_name)
    example_path = Path(str(rendered["example_path"]))
    example_path.parent.mkdir(parents=True, exist_ok=True)
    example_path.write_text(str(rendered["contents"]), encoding="utf-8")
    written_files = [str(example_path)]
    for extra_file in rendered.get("extra_files", []):  # type: ignore[union-attr]
        path = Path(str(extra_file["path"]))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(extra_file["contents"]), encoding="utf-8")
        written_files.append(str(path))
    return {
        "tool": tool_name,
        "example_path": str(example_path),
        "written_files": written_files,
        "notes": list(rendered["notes"]),  # type: ignore[arg-type]
    }


def install_user(tool_name: str) -> dict[str, Any]:
    from scripts.generate_hook_status import write_hook_status

    desired = json.loads(str(render_config(tool_name)["contents"]))
    manifest_path = user_manifest_path(tool_name)
    existing_manifest = read_json_file(manifest_path) if manifest_path.exists() else None

    if tool_name == "codex-cli":
        hooks_path = codex_hooks_path()
        config_path = codex_config_path()
        write_path = hooks_path
        hooks_existed_before = (
            bool(existing_manifest.get("hooks_existed_before"))
            if existing_manifest
            else hooks_path.exists()
        )
        existing_payload = read_json_file(hooks_path) if hooks_path.exists() else {}
    elif tool_name == "claude-code":
        config_path = claude_settings_path()
        hooks_path = config_path
        write_path = config_path
        existing_payload = read_json_file(config_path) if config_path.exists() else {}
        hooks_existed_before = (
            bool(existing_manifest.get("hooks_existed_before"))
            if existing_manifest
            else isinstance(existing_payload.get("hooks"), dict) and bool(existing_payload.get("hooks"))
        )
    elif tool_name == "codebuddy-ide":
        config_path = codebuddy_settings_path()
        hooks_path = config_path
        write_path = config_path
        existing_payload = read_json_file(config_path) if config_path.exists() else {}
        hooks_existed_before = (
            bool(existing_manifest.get("hooks_existed_before"))
            if existing_manifest
            else isinstance(existing_payload.get("hooks"), dict) and bool(existing_payload.get("hooks"))
        )
    else:
        raise SystemExit("User-scope live install is currently supported only for codex-cli, claude-code, and codebuddy-ide.")

    reconciled_payload = existing_payload
    removed_legacy_groups = 0
    if existing_manifest and isinstance(existing_manifest.get("managed_hooks"), dict):
        reconciled_payload, removed_legacy_groups = remove_hook_payload(
            existing_payload,
            existing_manifest["managed_hooks"],
        )

    merged_payload, additions = merge_hook_payload(reconciled_payload, desired)

    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    if existing_manifest:
        config_backup = Path(str(existing_manifest["config_backup_path"]))
        hooks_backup = (
            Path(str(existing_manifest["hooks_backup_path"]))
            if existing_manifest.get("hooks_backup_path")
            else None
        )
        feature_enabled_before = bool(existing_manifest.get("feature_enabled_before"))
    else:
        config_backup = backup_path_for(config_path) if config_path.exists() else None
        if config_backup is not None:
            shutil.copy2(config_path, config_backup)
        hooks_backup = backup_path_for(hooks_path) if hooks_existed_before else None
        if hooks_backup is not None and hooks_path.exists() and hooks_path != config_path:
            shutil.copy2(hooks_path, hooks_backup)
        feature_enabled_before = codex_feature_enabled() if tool_name == "codex-cli" else False

    if tool_name == "codex-cli":
        _, feature_action = ensure_codex_feature_enabled()
    elif tool_name in {"claude-code", "codebuddy-ide"}:
        feature_action = "not-applicable"
    if additions > 0 or removed_legacy_groups > 0 or not hooks_existed_before:
        write_json_file(write_path, merged_payload)
        write_path.chmod(0o600)

    manifest = {
        "tool": tool_name,
        "scope": "user",
        "installed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "config_path": str(config_path),
        "config_backup_path": str(config_backup) if config_backup else None,
        "hooks_path": str(hooks_path),
        "hooks_backup_path": str(hooks_backup) if hooks_backup else None,
        "hooks_existed_before": hooks_existed_before,
        "feature_enabled_before": feature_enabled_before,
        "feature_action": feature_action,
        "added_group_count": additions,
        "removed_legacy_group_count": removed_legacy_groups,
        "managed_hooks": desired,
    }
    write_json_file(manifest_path, manifest)
    write_hook_status()
    return {
        "tool": tool_name,
        "scope": "user",
        "manifest_path": str(manifest_path),
        "config_path": str(config_path),
        "hooks_path": str(hooks_path),
        "hooks_existed_before": hooks_existed_before,
        "feature_enabled_before": feature_enabled_before,
        "feature_action": feature_action,
        "added_group_count": additions,
        "removed_legacy_group_count": removed_legacy_groups,
    }


def uninstall_user(tool_name: str) -> dict[str, Any]:
    from scripts.generate_hook_status import write_hook_status

    manifest_path = user_manifest_path(tool_name)
    if not manifest_path.exists():
        raise SystemExit(f"No user-scope manifest found for {tool_name}")
    manifest = read_json_file(manifest_path)

    if tool_name == "codex-cli":
        hooks_path = Path(str(manifest["hooks_path"]))
        config_path = hooks_path
        feature_action = "left-enabled"
    elif tool_name in {"claude-code", "codebuddy-ide"}:
        config_path = Path(str(manifest["config_path"]))
        hooks_path = config_path
        feature_action = "not-applicable"
    else:
        raise SystemExit("User-scope live uninstall is currently supported only for codex-cli, claude-code, and codebuddy-ide.")

    current_payload = read_json_file(config_path) if config_path.exists() else {}
    updated_payload, removed = remove_hook_payload(current_payload, manifest["managed_hooks"])

    if config_path.exists():
        if updated_payload:
            write_json_file(config_path, updated_payload)
            config_path.chmod(0o600)
        else:
            config_path.unlink(missing_ok=True)

    if tool_name == "codex-cli" and not manifest.get("feature_enabled_before"):
        feature_action = disable_codex_feature()

    manifest_path.unlink(missing_ok=True)
    write_hook_status()
    return {
        "tool": tool_name,
        "scope": "user",
        "hooks_path": str(hooks_path),
        "removed_group_count": removed,
        "feature_action": feature_action,
        "hooks_file_exists": hooks_path.exists(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "detect",
            "guide",
            "install",
            "uninstall",
            "emit-capabilities",
            "render-template",
            "render-config",
            "write-example",
            "install-user",
            "uninstall-user",
        ],
    )
    parser.add_argument("tool")
    args = parser.parse_args()

    if args.action == "detect":
        print(json.dumps(detect(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "guide":
        print(json.dumps(manual_guide(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "emit-capabilities":
        print(json.dumps(emit_capabilities(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "render-template":
        print(json.dumps(render_template(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "render-config":
        print(json.dumps(render_config(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "write-example":
        print(json.dumps(write_example(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "install-user":
        print(json.dumps(install_user(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "uninstall-user":
        print(json.dumps(uninstall_user(args.tool), ensure_ascii=False, indent=2))
    elif args.action == "install":
        manifest_path = install(args.tool)
        print(f"Installed managed block for {args.tool}. Manifest: {manifest_path}")
    else:
        uninstall(args.tool)
        print(f"Rolled back managed block for {args.tool}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
