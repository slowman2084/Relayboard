import json
import subprocess


def emit_hook_event(event_name: str, payload: dict) -> None:
    subprocess.run(
        [
            "python3",
            "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/hook_event_bridge.py",
            "--tool",
            "codebuddy-cli",
            "--event-name",
            event_name,
        ],
        input=json.dumps(payload, ensure_ascii=False),
        text=True,
        check=True,
    )


def register_codebuddy_hooks(hooks) -> None:
    hooks.register("SessionStart", lambda payload: emit_hook_event("SessionStart", payload))
    hooks.register("UserPromptSubmit", lambda payload: emit_hook_event("UserPromptSubmit", payload))
    hooks.register("PreToolUse", lambda payload: emit_hook_event("PreToolUse", payload))
    hooks.register("PostToolUse", lambda payload: emit_hook_event("PostToolUse", payload))
    hooks.register("PostToolUseFailure", lambda payload: emit_hook_event("PostToolUseFailure", payload))
    hooks.register("SessionEnd", lambda payload: emit_hook_event("SessionEnd", payload))
