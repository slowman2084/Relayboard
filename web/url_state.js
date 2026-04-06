export function parseViewState(search, storage = {}) {
  const params = new URLSearchParams(search);
  return {
    tool: params.get("tool") || "all",
    project: params.get("project") || "all",
    riskOnly: params.get("risk") === "1",
    language: params.get("lang") || storage.language || "zh-CN",
    theme: params.get("theme") || storage.theme || "washi",
  };
}

export function buildQueryString(currentSearch, state) {
  const params = new URLSearchParams(currentSearch);

  if (!state.tool || state.tool === "all") {
    params.delete("tool");
  } else {
    params.set("tool", state.tool);
  }

  if (!state.project || state.project === "all") {
    params.delete("project");
  } else {
    params.set("project", state.project);
  }

  if (state.riskOnly) {
    params.set("risk", "1");
  } else {
    params.delete("risk");
  }

  params.set("lang", state.language || "zh-CN");
  params.set("theme", state.theme || "washi");
  return params.toString();
}
