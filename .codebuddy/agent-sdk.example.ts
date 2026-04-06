import { hooks } from "@codebuddy/agent-sdk";
import { spawn } from "node:child_process";

function emitHookEvent(eventName: string, payload: unknown) {
  return new Promise<void>((resolve, reject) => {
    const child = spawn(
      "python3",
      [
        "/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/hook_event_bridge.py",
        "--tool",
        "codebuddy-cli",
        "--event-name",
        eventName,
      ],
      {
        stdio: ["pipe", "inherit", "inherit"],
        cwd: process.cwd(),
      },
    );

    child.stdin.write(JSON.stringify(payload));
    child.stdin.end();
    child.on("exit", (code) => {
      if (code === 0) {
        resolve();
        return;
      }
      reject(new Error(`hook bridge exited with code ${code}`));
    });
  });
}

hooks.register("SessionStart", async (payload) => {
  await emitHookEvent("SessionStart", payload);
});

hooks.register("UserPromptSubmit", async (payload) => {
  await emitHookEvent("UserPromptSubmit", payload);
});

hooks.register("PreToolUse", async (payload) => {
  await emitHookEvent("PreToolUse", payload);
});

hooks.register("PostToolUse", async (payload) => {
  await emitHookEvent("PostToolUse", payload);
});

hooks.register("PostToolUseFailure", async (payload) => {
  await emitHookEvent("PostToolUseFailure", payload);
});

hooks.register("SessionEnd", async (payload) => {
  await emitHookEvent("SessionEnd", payload);
});
