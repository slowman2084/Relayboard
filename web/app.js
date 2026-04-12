import { copy } from "./i18n.js";
import { buildQueryString, parseViewState } from "./url_state.js";

const projectGroupTemplate = document.getElementById("project-group-template");
const taskTemplate = document.getElementById("task-card-template");
const integrationTemplate = document.getElementById("integration-card-template");
const integrationPanel = document.getElementById("integration-panel");
const integrationToggleHint = document.getElementById("integration-toggle-hint");
const flowboard = document.getElementById("flowboard");
const attentionSidebar = document.getElementById("attention-sidebar");
const attentionToggle = document.getElementById("attention-toggle");
const attentionToggleLabel = document.getElementById("attention-toggle-label");
const attentionToggleCount = document.getElementById("attention-toggle-count");
const attentionToggleHint = document.getElementById("attention-toggle-hint");
const attentionPanel = document.getElementById("attention-panel");
const toolFilter = document.getElementById("tool-filter");
const projectFilter = document.getElementById("project-filter");
const riskOnlyToggle = document.getElementById("risk-only");
const refreshButton = document.getElementById("refresh-button");
const expandAttentionButton = document.getElementById("expand-attention-button");
const collapseDoneButton = document.getElementById("collapse-done-button");
const detailPanel = document.getElementById("detail-panel");
const detailTitle = document.getElementById("detail-title");
const detailMeta = document.getElementById("detail-meta");
const detailSummary = document.getElementById("detail-summary");
const detailActivity = document.getElementById("detail-activity");
const detailClearButton = document.getElementById("detail-clear");
const signalGrid = document.getElementById("signal-grid");
const themeButtons = Array.from(document.querySelectorAll("[data-theme]"));
const langButtons = Array.from(document.querySelectorAll("[data-lang]"));

const EXPANSION_STATE_KEY = "agents-whiteboard:expansion-state";
const THEME_KEY = "agents-whiteboard:theme";
const LANG_KEY = "agents-whiteboard:lang";
const INTEGRATION_PANEL_KEY = "agents-whiteboard:integration-panel-open";
const ATTENTION_SIDEBAR_KEY = "agents-whiteboard:attention-sidebar-open";
const TASK_LANE_OVERRIDE_ENDPOINT = "/api/task-lane-overrides";
const DECISION_RESPONSE_ENDPOINT = "/api/decision-responses";
const DONE_LANE_ID = "recently-done";

let currentSnapshot = null;
let currentHookStatus = null;
let currentLaneOverrides = {};
let currentLanguage = window.localStorage.getItem(LANG_KEY) || "zh-CN";
let currentTheme = window.localStorage.getItem(THEME_KEY) || "washi";
let currentToolFilter = "all";
let currentProjectFilter = "all";
let currentRiskOnly = false;
let draggedTaskKey = null;
let attentionSidebarOpen = window.localStorage.getItem(ATTENTION_SIDEBAR_KEY) === "1";
let currentSelectedProject = null;
let currentSelectedTaskKey = null;

const attentionReasonPriority = {
  blocked: 0,
};

function t() {
  return copy[currentLanguage] || copy["zh-CN"];
}

function isChinese() {
  return currentLanguage === "zh-CN";
}

function isJapanese() {
  return currentLanguage === "ja";
}

function isCjkLanguage() {
  return isChinese() || isJapanese();
}

function displayLocale() {
  if (isChinese()) {
    return "zh-CN";
  }
  if (isJapanese()) {
    return "ja-JP";
  }
  return "en-US";
}

function formatAbsoluteTime(value) {
  if (!value) {
    return t().words.unknown;
  }
  const date = new Date(value);
  return date.toLocaleString(displayLocale(), {
    hour: "2-digit",
    minute: "2-digit",
    month: "short",
    day: "numeric",
  });
}

function timestampValue(value) {
  const parsed = Date.parse(value || "");
  return Number.isNaN(parsed) ? 0 : parsed;
}

function formatRelativeFromDelta(deltaMs) {
  if (!Number.isFinite(deltaMs) || deltaMs < 0) {
    return t().words.unknown;
  }
  const seconds = Math.floor(deltaMs / 1000);
  if (seconds < 45) {
    return t().words.justNow;
  }
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) {
    if (isChinese()) {
      return `${minutes} 分钟前`;
    }
    if (isJapanese()) {
      return `${minutes}分前`;
    }
    return `${minutes}m ago`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 48) {
    if (isChinese()) {
      return `${hours} 小时前`;
    }
    if (isJapanese()) {
      return `${hours}時間前`;
    }
    return `${hours}h ago`;
  }
  const days = Math.floor(hours / 24);
  if (days < 14) {
    if (isChinese()) {
      return `${days} 天前`;
    }
    if (isJapanese()) {
      return `${days}日前`;
    }
    return `${days}d ago`;
  }
  const weeks = Math.floor(days / 7);
  if (isChinese()) {
    return `${weeks} 周前`;
  }
  if (isJapanese()) {
    return `${weeks}週前`;
  }
  return `${weeks}w ago`;
}

function formatRelativeAge(ageText, timestamp) {
  const fromTimestamp = timestampValue(timestamp);
  if (fromTimestamp > 0) {
    return formatRelativeFromDelta(Date.now() - fromTimestamp);
  }

  const normalized = String(ageText || "").trim().toLowerCase();
  if (!normalized) {
    return t().words.unknown;
  }
  if (normalized === "just now" || normalized === "now") {
    return t().words.justNow;
  }
  const match = normalized.match(/^(\d+)\s*([smhdw])\s*ago$/);
  if (!match) {
    return ageText;
  }
  const value = Number(match[1]);
  const unit = match[2];
  if (unit === "s") {
    return formatRelativeFromDelta(value * 1000);
  }
  if (unit === "m") {
    return formatRelativeFromDelta(value * 60 * 1000);
  }
  if (unit === "h") {
    return formatRelativeFromDelta(value * 60 * 60 * 1000);
  }
  if (unit === "d") {
    return formatRelativeFromDelta(value * 24 * 60 * 60 * 1000);
  }
  return formatRelativeFromDelta(value * 7 * 24 * 60 * 60 * 1000);
}

function newestLiveHookTimestamp() {
  const tools = Array.isArray(currentHookStatus?.tools) ? currentHookStatus.tools : [];
  const values = tools
    .map((tool) => tool?.latest_event?.timestamp || "")
    .map((value) => timestampValue(value))
    .filter((value) => value > 0);
  if (!values.length) {
    return "";
  }
  const newest = Math.max(...values);
  return new Date(newest).toISOString();
}

function missingLiveSignalMessage(latestTimestamp) {
  const relative = latestTimestamp ? formatRelativeAge("", latestTimestamp) : t().words.unknown;
  const absolute = latestTimestamp ? formatAbsoluteTime(latestTimestamp) : t().words.unknown;
  if (isChinese()) {
    return `进行中为空，因为最近没有新的实时 hook 信号；最后一次 live hook 是 ${absolute}（${relative}）。`;
  }
  if (isJapanese()) {
    return `進行中が空なのは、新しい live hook シグナルがないためです。最後の live hook は ${absolute}（${relative}）です。`;
  }
  return `Running is empty because no recent live hook signal was received. The last live hook was ${absolute} (${relative}).`;
}

function activeRuntimeCount() {
  const tools = Array.isArray(currentHookStatus?.tools) ? currentHookStatus.tools : [];
  return tools.reduce((sum, tool) => sum + Number(tool?.active_runtime_count || 0), 0);
}

function activeProcessCount() {
  const tools = Array.isArray(currentHookStatus?.tools) ? currentHookStatus.tools : [];
  return tools.reduce((sum, tool) => sum + Number(tool?.active_process_count || 0), 0);
}

function processGapMessage(processCount) {
  if (isChinese()) {
    return `进行中为空，但检测到 ${processCount} 个本地 AI 相关进程；说明这些会话还没命中 live hook 或 wrapper。`;
  }
  if (isJapanese()) {
    return `進行中は空ですが、ローカル AI 関連プロセスを ${processCount} 件検出しました。これらのセッションはまだ live hook や wrapper に乗っていません。`;
  }
  return `Running is empty, but ${processCount} local AI-related processes are active. Those sessions are not hitting live hooks or wrappers yet.`;
}

function liveSignalState(toolStatus) {
  const timestamp = toolStatus?.latest_event?.timestamp || "";
  const value = timestampValue(timestamp);
  if (!value) {
    return "missing";
  }
  return Date.now() - value > 20 * 60 * 1000 ? "stale" : "healthy";
}

function liveSignalStatusLabel(state) {
  if (state === "healthy") {
    return t().signal.healthy;
  }
  if (state === "stale") {
    return t().signal.stale;
  }
  return t().signal.missing;
}

function optionLabel(value) {
  const parts = value.split("/");
  return parts[parts.length - 1] || value;
}

const GENERIC_PROGRESS_STATES = new Set([
  "session ended.",
  "session ended",
  "session completed.",
  "session completed",
  "completed.",
  "completed",
  "done.",
  "done",
  "stopped.",
  "stopped",
  "stop completed.",
  "stop completed",
]);

function compactProjectPath(value) {
  const segments = String(value || "")
    .split("/")
    .filter(Boolean);
  if (segments.length <= 3) {
    return value;
  }
  return `.../${segments.slice(-3).join("/")}`;
}

function translateBadgeLabel(label) {
  const map = {
    blocked: t().words.blocked,
    stale: t().words.stale,
    fresh: t().words.fresh,
    aging: t().words.aging,
  };
  return map[label] || label;
}

function makeBadge(label, tone = label) {
  const span = document.createElement("span");
  span.className = `badge badge-${tone}`;
  span.textContent = label;
  return span;
}

function buildBadgeSpecs(task) {
  if (task.is_weak_signal) {
    return [{ label: t().words.weakSignal, tone: "aging" }];
  }
  if (task.display_lane !== "ATTENTION") {
    return [];
  }

  const specs = [];
  if (task.attention_reason) {
    specs.push({ label: translateBadgeLabel(task.attention_reason), tone: "reason" });
  }
  task.risk_badges.forEach((badge) => {
    specs.push({ label: translateBadgeLabel(badge), tone: badge });
  });
  return specs;
}

function makeMetaRow(label, value, options = {}) {
  const row = document.createElement("div");
  row.className = "integration-row";

  const key = document.createElement("span");
  key.className = "integration-key mono";
  key.textContent = label;

  const detail = document.createElement("span");
  detail.className = `integration-value${options.path ? " is-path" : ""}`;
  detail.textContent = value;
  if (options.title) {
    detail.title = options.title;
  }

  row.appendChild(key);
  row.appendChild(detail);
  return row;
}

function allTasks(snapshot) {
  return [
    ...snapshot.tasks.needs_attention,
    ...snapshot.tasks.in_progress,
    ...snapshot.tasks.recently_done,
  ];
}

function visibleTaskPool(snapshot) {
  return pruneLowSignalTasks(allTasks(snapshot).map(applyLaneOverrideToTask));
}

function cloneTask(task) {
  return { ...task };
}

function activeLaneOverrideForTask(task) {
  const override = currentLaneOverrides?.[task.task_key];
  if (!override || override.display_lane !== "DONE") {
    return null;
  }
  if (timestampValue(override.updated_at) < timestampValue(task.timestamp)) {
    return null;
  }
  return override;
}

function applyLaneOverrideToTask(task) {
  const override = activeLaneOverrideForTask(task);
  if (!override) {
    return cloneTask(task);
  }
  return {
    ...task,
    display_lane: override.display_lane,
    workflow_stage: override.display_lane,
    manual_lane_override: override.display_lane,
    done_reason: "manual",
    risk_badges: [],
    attention_reason: null,
  };
}

function uniqueTools(snapshot) {
  return [...new Set(allTasks(snapshot).map((task) => task.tool))].sort((left, right) =>
    left.localeCompare(right),
  );
}

function uniqueProjects(snapshot) {
  return [...new Set(allTasks(snapshot).map((task) => task.project_path))].sort((left, right) =>
    left.localeCompare(right),
  );
}

function sortAttentionReasons(reasons) {
  return [...reasons].sort((left, right) => {
    const leftPriority = attentionReasonPriority[left] ?? 98;
    const rightPriority = attentionReasonPriority[right] ?? 98;
    if (leftPriority !== rightPriority) {
      return leftPriority - rightPriority;
    }
    return left.localeCompare(right);
  });
}

function normalizeText(value) {
  return String(value || "").trim().toLowerCase();
}

function isLowSignalTask(task) {
  const title = normalizeText(task.task_title).replace(/\s+/g, " ");
  if (!title) {
    return true;
  }
  if (/^\d+$/.test(title)) {
    return true;
  }

  const genericPrefixes = [
    "you are a helpful assistant",
    "you are chatgpt",
    "you are codex",
    "you will be presented with a user prompt",
  ];
  return genericPrefixes.some((prefix) => title.startsWith(prefix));
}

function pruneLowSignalTasks(tasks) {
  const tasksByProject = new Map();
  tasks.forEach((task) => {
    const key = task.project_path || "";
    if (!tasksByProject.has(key)) {
      tasksByProject.set(key, []);
    }
    tasksByProject.get(key).push(task);
  });

  const keptTasks = [];
  tasksByProject.forEach((projectTasks) => {
    const meaningfulTasks = projectTasks.filter((task) => !isLowSignalTask(task));
    if (meaningfulTasks.length === 0) {
      const newestTask = [...projectTasks].sort(
        (left, right) => timestampValue(right.timestamp) - timestampValue(left.timestamp),
      )[0];
      if (newestTask) {
        keptTasks.push(newestTask);
      }
      return;
    }

    projectTasks.forEach((task) => {
      if (!isLowSignalTask(task)) {
        keptTasks.push(task);
        return;
      }

      const hasNewerMeaningfulTask = meaningfulTasks.some(
        (otherTask) => timestampValue(otherTask.timestamp) >= timestampValue(task.timestamp),
      );
      if (!hasNewerMeaningfulTask) {
        keptTasks.push(task);
      }
    });
  });

  return keptTasks;
}

function looksLikeVerifyTask(task) {
  const haystack = `${task.raw_status || ""} ${task.progress_text || ""} ${task.task_title || ""}`.toLowerCase();
  const keywords = [
    "verify",
    "verification",
    "verifying",
    "testing",
    "test",
    "qa",
    "review",
    "approve",
    "approval",
    "smoke",
    "check",
    "validate",
    "validation",
    "验收",
    "验证",
    "测试",
    "复核",
    "检查",
    "确认",
  ];
  return keywords.some((keyword) => haystack.includes(keyword));
}

function classifyTaskLane(task) {
  const raw = normalizeText(task.raw_status);
  const title = normalizeText(task.task_title);
  const progress = normalizeText(task.progress_text);

  if (["blocked", "error", "failed"].includes(raw)) {
    return "attention";
  }

  if (["doing", "running", "in_progress", "working"].includes(raw)) {
    return "running";
  }

  if (["verify", "verifying", "verification", "testing", "test", "review", "qa", "approve", "approval", "validated"].includes(raw) || looksLikeVerifyTask(task)) {
    return "verify";
  }

  if (["todo", "ready", "queued", "queue", "planned", "plan", "backlog"].includes(raw)) {
    return "ready";
  }

  const explicitDoneKeywords = ["已写完", "已完成", "完成了", "写完", "改完", "finished", "completed", "published", "完了"];
  if (explicitDoneKeywords.some((keyword) => title.includes(keyword.toLowerCase()) || progress.includes(keyword.toLowerCase()))) {
    return "done";
  }

  return "ready";
}

function classifyInProgressTasks(tasks) {
  const ready = [];
  const running = [];
  const verify = [];

  tasks.forEach((task) => {
    const lane = classifyTaskLane(task);
    if (lane === "verify") {
      verify.push(task);
    } else if (lane === "ready") {
      ready.push(task);
    } else if (lane === "done") {
      verify.push(task);
    } else {
      running.push(task);
    }
  });

  return { ready, running, verify };
}

function splitBoard(snapshot) {
  const taskPool = visibleTaskPool(snapshot);
  let lanes;
  if (snapshot.workflow_lanes) {
    lanes = {
      attention: filterTasks(taskPool.filter((task) => task.display_lane === "ATTENTION")),
      ready: filterTasks(taskPool.filter((task) => task.display_lane === "READY")),
      running: filterTasks(taskPool.filter((task) => task.display_lane === "RUNNING")),
      verify: filterTasks(taskPool.filter((task) => task.display_lane === "VERIFY")),
      done: filterTasks(taskPool.filter((task) => task.display_lane === "DONE")),
    };
  } else {
    const filteredAttention = filterTasks(taskPool.filter((task) => task.display_lane === "ATTENTION"));
    const filteredDone = filterTasks(taskPool.filter((task) => task.display_lane === "DONE"));
    const inProgressBuckets = classifyInProgressTasks(
      filterTasks(taskPool.filter((task) => task.display_lane !== "ATTENTION" && task.display_lane !== "DONE")),
    );
    lanes = {
      attention: filteredAttention,
      ready: inProgressBuckets.ready,
      running: inProgressBuckets.running,
      verify: inProgressBuckets.verify,
      done: filteredDone,
    };
  }

  if (lanes.running.length === 0) {
    lanes.running = [...lanes.running, ...buildWeakSignalTasks()];
  }
  return lanes;
}

function summarizeCommand(command) {
  const compact = String(command || "").trim().replace(/\s+/g, " ");
  if (!compact) {
    return t().words.weakSignalHint;
  }
  if (compact.length <= 96) {
    return compact;
  }
  return `${compact.slice(0, 93)}...`;
}

function weakSignalProjectLabel(toolStatus) {
  if (isChinese()) {
    return `${toolStatus.display_name || toolStatus.tool} · ${t().words.weakSignalGroup}`;
  }
  if (isJapanese()) {
    return `${toolStatus.display_name || toolStatus.tool} ・ ${t().words.weakSignalGroup}`;
  }
  return `${toolStatus.display_name || toolStatus.tool} · ${t().words.weakSignalGroup}`;
}

function buildWeakSignalTasks() {
  const tools = Array.isArray(currentHookStatus?.tools) ? currentHookStatus.tools : [];
  const weakTasks = [];

  tools.forEach((toolStatus) => {
    const runtimeSessions = Array.isArray(toolStatus?.active_runtimes) ? toolStatus.active_runtimes : [];
    const activeProcesses = Array.isArray(toolStatus?.active_processes) ? toolStatus.active_processes : [];

    runtimeSessions.forEach((runtime, index) => {
      weakTasks.push({
        task_key: `weak-runtime::${toolStatus.tool}::${runtime.session_hint || index}`,
        tool: toolStatus.tool,
        project_path: weakSignalProjectLabel(toolStatus),
        task_title: runtime.task_title || t().words.weakSignalGroup,
        raw_status: "running",
        progress_text: runtime.project_path
          ? `${t().words.weakSignalHint} · ${runtime.project_path}`
          : t().words.weakSignalHint,
        timestamp: runtime.started_at || currentHookStatus?.generated_at || new Date().toISOString(),
        last_update_age: "",
        display_lane: "RUNNING",
        workflow_stage: "RUNNING",
        owner_type: "ai",
        collaboration_kind: "solo",
        linked_human_count: 0,
        linked_ai_count: 0,
        risk_badges: [],
        attention_reason: null,
        manual_lane_override: null,
        pending_decision: null,
        resolved_decision: null,
        is_weak_signal: true,
      });
    });

    if (runtimeSessions.length > 0) {
      return;
    }

    activeProcesses.slice(0, 3).forEach((process, index) => {
      weakTasks.push({
        task_key: `weak-process::${toolStatus.tool}::${process.pid || index}`,
        tool: toolStatus.tool,
        project_path: weakSignalProjectLabel(toolStatus),
        task_title: `${toolStatus.display_name || toolStatus.tool} process ${process.pid || ""}`.trim(),
        raw_status: "running",
        progress_text: summarizeCommand(process.command),
        timestamp: currentHookStatus?.generated_at || new Date().toISOString(),
        last_update_age: "",
        display_lane: "RUNNING",
        workflow_stage: "RUNNING",
        owner_type: "ai",
        collaboration_kind: "solo",
        linked_human_count: 0,
        linked_ai_count: 0,
        risk_badges: [],
        attention_reason: null,
        manual_lane_override: null,
        pending_decision: null,
        resolved_decision: null,
        is_weak_signal: true,
      });
    });
  });

  return weakTasks;
}

function laneLabelForTask(task) {
  if (task.display_lane === "ATTENTION") {
    return t().labels.attention;
  }
  if (task.display_lane === "RUNNING") {
    return t().labels.running;
  }
  if (task.display_lane === "VERIFY") {
    return t().labels.verify;
  }
  if (task.display_lane === "DONE") {
    return t().labels.done;
  }
  return t().labels.ready;
}

function selectTask(task) {
  currentSelectedProject = task.project_path || null;
  currentSelectedTaskKey = task.task_key || null;
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
}

function selectProject(projectPath) {
  currentSelectedProject = projectPath || null;
  currentSelectedTaskKey = null;
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
}

function clearSelection() {
  currentSelectedProject = null;
  currentSelectedTaskKey = null;
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
}

function groupTasksByProject(tasks) {
  const groups = new Map();
  tasks.forEach((task) => {
    const key = task.project_path;
    if (!groups.has(key)) {
      groups.set(key, []);
    }
    groups.get(key).push(task);
  });
  return [...groups.entries()]
    .map(([projectPath, projectTasks]) => {
      const sortedTasks = [...projectTasks].sort(
        (left, right) => timestampValue(right.timestamp) - timestampValue(left.timestamp),
      );
      return {
        projectPath,
        projectLabel: optionLabel(projectPath),
        tasks: sortedTasks,
        latestTimestamp: sortedTasks[0]?.timestamp || "",
        summary: {
          attention: sortedTasks.filter((task) => task.display_lane === "ATTENTION").length,
          active: sortedTasks.filter((task) => task.display_lane !== "DONE").length,
          done: sortedTasks.filter((task) => task.display_lane === "DONE").length,
          attentionReasons: sortAttentionReasons(
            [...new Set(sortedTasks.map((task) => task.attention_reason).filter(Boolean))],
          ),
        },
      };
    })
    .sort((left, right) => timestampValue(right.latestTimestamp) - timestampValue(left.latestTimestamp));
}

function projectMetaText(group) {
  return group.latestTimestamp ? formatRelativeAge("", group.latestTimestamp) : t().words.noRecentTimestamp;
}

function defaultExpandedForLane(laneId, group) {
  return laneId === "needs-attention" && group.summary.attention > 0;
}

function readExpansionState() {
  try {
    return JSON.parse(window.localStorage.getItem(EXPANSION_STATE_KEY) || "{}");
  } catch {
    return {};
  }
}

function writeExpansionState(state) {
  window.localStorage.setItem(EXPANSION_STATE_KEY, JSON.stringify(state));
}

function expansionKey(laneId, projectPath) {
  return `${laneId}::${projectPath}`;
}

function isExpanded(laneId, group) {
  const state = readExpansionState();
  const key = expansionKey(laneId, group.projectPath);
  if (Object.hasOwn(state, key)) {
    return Boolean(state[key]);
  }
  return defaultExpandedForLane(laneId, group);
}

function rememberExpansion(laneId, projectPath, open) {
  const state = readExpansionState();
  state[expansionKey(laneId, projectPath)] = open;
  writeExpansionState(state);
}

function setExpansionForLane(laneId, tasks, open) {
  const state = readExpansionState();
  groupTasksByProject(tasks).forEach((group) => {
    state[expansionKey(laneId, group.projectPath)] = open;
  });
  writeExpansionState(state);
}

function syncToolFilter(snapshot) {
  const selected = currentToolFilter || "all";
  const tools = uniqueTools(snapshot);
  toolFilter.innerHTML = "";

  const allOption = document.createElement("option");
  allOption.value = "all";
  allOption.textContent = t().labels.allTools;
  toolFilter.appendChild(allOption);

  tools.forEach((tool) => {
    const option = document.createElement("option");
    option.value = tool;
    option.textContent = tool;
    toolFilter.appendChild(option);
  });

  toolFilter.value = tools.includes(selected) || selected === "all" ? selected : "all";
  currentToolFilter = toolFilter.value;
}

function syncProjectFilter(snapshot) {
  const selected = currentProjectFilter || "all";
  const projects = uniqueProjects(snapshot);
  projectFilter.innerHTML = "";

  const allOption = document.createElement("option");
  allOption.value = "all";
  allOption.textContent = t().labels.allProjects;
  projectFilter.appendChild(allOption);

  projects.forEach((project) => {
    const option = document.createElement("option");
    option.value = project;
    option.textContent = optionLabel(project);
    option.title = project;
    projectFilter.appendChild(option);
  });

  projectFilter.value = projects.includes(selected) || selected === "all" ? selected : "all";
  currentProjectFilter = projectFilter.value;
}

function writeUrlState() {
  const nextQuery = buildQueryString(window.location.search, {
    tool: currentToolFilter,
    project: currentProjectFilter,
    riskOnly: currentRiskOnly,
    language: currentLanguage,
    theme: currentTheme,
  });
  const nextUrl = `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ""}`;
  window.history.replaceState({}, "", nextUrl);
}

function applyUrlState() {
  const state = parseViewState(window.location.search, {
    language: window.localStorage.getItem(LANG_KEY) || "zh-CN",
    theme: window.localStorage.getItem(THEME_KEY) || "washi",
  });
  currentToolFilter = state.tool;
  currentProjectFilter = state.project;
  currentRiskOnly = state.riskOnly;
  toolFilter.value = currentToolFilter;
  projectFilter.value = currentProjectFilter;
  riskOnlyToggle.checked = currentRiskOnly;
  currentLanguage = state.language;
  currentTheme = state.theme;
}

function filterTasks(tasks) {
  return tasks.filter((task) => {
    if (currentToolFilter !== "all" && task.tool !== currentToolFilter) {
      return false;
    }
    if (currentProjectFilter !== "all" && task.project_path !== currentProjectFilter) {
      return false;
    }
    if (currentRiskOnly && task.risk_badges.length === 0) {
      return false;
    }
    return true;
  });
}

function compactProgressText(task) {
  const text = String(task.progress_text || "").trim();
  if (!text) {
    return "";
  }

  let normalized = normalizeText(text).replace(/\s+/g, " ");
  if (GENERIC_PROGRESS_STATES.has(normalized)) {
    return "";
  }

  if (normalized === normalizeText(task.task_title)) {
    return "";
  }

  let compact = text
    .replace(/^Prompt submitted:\s*/i, "")
    .replace(/^Running\s+/i, "")
    .replace(/^Completed\s+/i, "")
    .replace(/\.\s*$/, "")
    .trim();

  normalized = normalizeText(compact).replace(/\s+/g, " ");
  if (!normalized || normalized === normalizeText(task.task_title)) {
    return "";
  }

  return compact;
}

function displayProjectLabel(task) {
  return optionLabel(task.project_path || "");
}

function displayToolLabel(task) {
  const normalized = normalizeText(task.tool);
  if (normalized === "human") {
    return t().words.human;
  }
  if (normalized === "codex-cli") {
    return "Codex";
  }
  if (normalized === "claude-code") {
    return "Claude";
  }
  if (normalized === "codebuddy" || normalized === "codebuddy-cli" || normalized === "codebuddy-ide") {
    return "CodeBuddy";
  }
  if (normalized === "cursor") {
    return "Cursor";
  }
  return task.tool || "";
}

function linkedTaskSummary(task) {
  const humanCount = Number(task.linked_human_count || 0);
  const aiCount = Number(task.linked_ai_count || 0);
  if (humanCount > 0) {
    if (isChinese()) {
      return `关联 ${humanCount} 个人工任务`;
    }
    if (isJapanese()) {
      return `人のタスク ${humanCount} 件と関連`;
    }
    return `Linked ${humanCount} human task${humanCount === 1 ? "" : "s"}`;
  }
  if (aiCount > 0) {
    if (isChinese()) {
      return `关联 ${aiCount} 个 AI 任务`;
    }
    if (isJapanese()) {
      return `AI タスク ${aiCount} 件と関連`;
    }
    return `Linked ${aiCount} AI task${aiCount === 1 ? "" : "s"}`;
  }
  return "";
}

function taskContextCopy(task) {
  const parts = [];
  if (task.is_weak_signal) {
    parts.push(t().words.weakSignalHint);
  }
  if (task.owner_type === "human") {
    parts.push(t().words.human);
  } else if (task.collaboration_kind === "shared") {
    parts.push(t().words.shared);
  }

  const linkedSummary = linkedTaskSummary(task);
  if (linkedSummary) {
    parts.push(linkedSummary);
  }
  return parts.join(isJapanese() ? " ・ " : " · ");
}

function displayTaskHeadline(task) {
  const taskTitle = String(task.task_title || "").trim();
  if (isLowSignalTask(task)) {
    return t().words.recentSession;
  }
  if (!taskTitle) {
    return t().words.recentSession;
  }
  return taskTitle;
}

function taskTitleTooltip(task, toolLabel, projectLabel) {
  const lines = [];
  if (projectLabel) {
    lines.push(projectLabel);
  }
  const taskTitle = String(task.task_title || "").trim();
  if (taskTitle) {
    lines.push(taskTitle);
  }
  if (toolLabel) {
    lines.push(toolLabel);
  }
  lines.push(formatAbsoluteTime(task.timestamp));
  return lines.filter(Boolean).join("\n");
}

function renderTask(task, options = {}) {
  const isHistoryTask = options.history === true;
  const hasActivePendingDecision = !isHistoryTask && task.display_lane === "VERIFY" && !!task.pending_decision;
  const node = taskTemplate.content.firstElementChild.cloneNode(true);
  const badges = node.querySelector(".badges");
  const actionButton = node.querySelector(".task-action");
  const decisionSection = node.querySelector(".task-decision");
  const decisionQuestion = node.querySelector(".task-decision-question");
  const decisionOptions = node.querySelector(".task-decision-options");
  if (isHistoryTask) {
    node.classList.add("is-history-task");
  }

  if (task.display_lane === "RUNNING") {
    node.classList.add("is-running-task");
  }
  if (task.is_weak_signal) {
    node.classList.add("is-weak-signal-task");
  }
  if (task.task_key && task.task_key === currentSelectedTaskKey) {
    node.classList.add("is-selected-task");
  }

  const badgeSpecs = buildBadgeSpecs(task).slice(0, isHistoryTask ? 1 : 2);
  badgeSpecs.forEach((badge) => {
    badges.appendChild(makeBadge(badge.label, badge.tone));
  });
  badges.hidden = badgeSpecs.length === 0;

  const age = node.querySelector(".age");
  const toolLabel = displayToolLabel(task);
  const ageLabel = formatRelativeAge(task.last_update_age, task.timestamp);
  age.textContent = ageLabel;
  age.title = `${toolLabel}\n${formatAbsoluteTime(task.timestamp)}`.trim();
  const project = node.querySelector(".task-project");
  const projectLabel = displayProjectLabel(task);
  project.textContent = projectLabel;
  project.title = task.project_path || projectLabel;
  const title = node.querySelector(".task-title");
  const headline = displayTaskHeadline(task);
  title.textContent = headline;
  title.title = taskTitleTooltip(task, toolLabel, projectLabel);
  const context = node.querySelector(".task-context");
  const contextText = taskContextCopy(task);
  context.textContent = contextText;
  context.title = contextText;
  context.hidden = !contextText;
  const progress = node.querySelector(".task-progress");
  const progressText = taskStatusCopy(task);
  if (isHistoryTask) {
    node.classList.add("is-brief");
    progress.hidden = true;
  } else if (progressText) {
    node.classList.add("has-progress");
    progress.textContent = progressText;
    progress.title = progressText;
    progress.hidden = false;
  } else {
    node.classList.add("is-brief");
    progress.hidden = true;
  }
  if (hasActivePendingDecision) {
    node.classList.remove("is-brief");
    node.classList.add("has-progress");
    progress.textContent = t().words.waitingChoice;
    progress.title = t().words.waitingChoice;
    progress.hidden = false;
    decisionSection.hidden = false;
    decisionQuestion.textContent = task.pending_decision.question || "";
    decisionQuestion.title = task.pending_decision.question || "";
    renderDecisionOptions(task, decisionOptions);
  } else {
    decisionSection.hidden = true;
  }
  const meta = node.querySelector(".task-meta");
  meta.hidden = true;

  node.dataset.taskKey = task.task_key;
  node.dataset.displayLane = task.display_lane;
  node.tabIndex = 0;
  node.addEventListener("click", (event) => {
    if (event.target instanceof HTMLElement && event.target.closest("button")) {
      return;
    }
    selectTask(task);
  });
  if (task.display_lane !== "DONE" && !hasActivePendingDecision && !task.is_weak_signal) {
    node.draggable = true;
    node.classList.add("is-draggable");
    actionButton.hidden = false;
    actionButton.textContent = t().labels.markEnded;
    actionButton.addEventListener("click", async (event) => {
      event.stopPropagation();
      try {
        await saveTaskLaneOverride(task.task_key, "DONE");
      } catch (error) {
        console.error(error);
      }
    });
    node.addEventListener("dragstart", (event) => {
      draggedTaskKey = task.task_key;
      node.classList.add("is-dragging");
      event.dataTransfer?.setData("text/plain", task.task_key);
      event.dataTransfer.effectAllowed = "move";
    });
    node.addEventListener("dragend", () => {
      draggedTaskKey = null;
      node.classList.remove("is-dragging");
      document.querySelectorAll(".lane-body.is-dragover").forEach((element) => {
        element.classList.remove("is-dragover");
      });
    });
  } else if (hasActivePendingDecision) {
    actionButton.hidden = true;
  } else if (task.manual_lane_override === "DONE") {
    actionButton.hidden = false;
    actionButton.textContent = t().labels.resumeTask;
    actionButton.addEventListener("click", async (event) => {
      event.stopPropagation();
      try {
        await saveTaskLaneOverride(task.task_key, null);
      } catch (error) {
        console.error(error);
      }
    });
  }

  return node;
}

function renderDetailPanel(snapshot) {
  const taskPool = visibleTaskPool(snapshot);
  const grouped = groupTasksByProject(taskPool);
  const selectedTask = taskPool.find((task) => task.task_key === currentSelectedTaskKey) || null;
  const selectedProject = selectedTask?.project_path || currentSelectedProject;
  const group = grouped.find((item) => item.projectPath === selectedProject) || null;

  detailSummary.innerHTML = "";
  detailActivity.innerHTML = "";

  if (!group) {
    currentSelectedProject = null;
    currentSelectedTaskKey = null;
    detailPanel.dataset.empty = "true";
    detailTitle.textContent = t().detail.emptyTitle;
    detailMeta.textContent = t().detail.emptyBody;
    detailClearButton.hidden = true;
    return;
  }

  detailPanel.dataset.empty = "false";
  detailTitle.textContent = group.projectLabel;
  const humanCount = group.tasks.filter((task) => task.owner_type === "human").length;
  const aiCount = group.tasks.filter((task) => task.owner_type !== "human").length;
  const activeCount = group.tasks.filter((task) => task.display_lane !== "DONE").length;
  const parts = [];
  if (isChinese()) {
    parts.push(`${activeCount} 个活跃任务`);
    if (humanCount > 0) {
      parts.push(`${humanCount} 个人工任务`);
    }
    if (aiCount > 0) {
      parts.push(`${aiCount} 个 AI 任务`);
    }
  } else if (isJapanese()) {
    parts.push(`${activeCount} 件のアクティブ`);
    if (humanCount > 0) {
      parts.push(`人 ${humanCount} 件`);
    }
    if (aiCount > 0) {
      parts.push(`AI ${aiCount} 件`);
    }
  } else {
    parts.push(`${activeCount} active`);
    if (humanCount > 0) {
      parts.push(`${humanCount} human`);
    }
    if (aiCount > 0) {
      parts.push(`${aiCount} AI`);
    }
  }
  detailMeta.textContent = parts.join(isJapanese() ? " ・ " : " · ");
  detailClearButton.hidden = false;

  const summaryBadges = [];
  if (humanCount > 0) {
    summaryBadges.push(makeBadge(`${t().words.human} ${humanCount}`, "reason"));
  }
  if (aiCount > 0) {
    summaryBadges.push(makeBadge(`${t().words.ai} ${aiCount}`, "active"));
  }
  const sharedCount = group.tasks.filter((task) => task.collaboration_kind === "shared").length;
  if (sharedCount > 0) {
    summaryBadges.push(makeBadge(`${t().words.shared} ${sharedCount}`, "done"));
  }
  summaryBadges.forEach((badge) => detailSummary.appendChild(badge));

  group.tasks.forEach((task) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "detail-activity-item";
    if (task.task_key === currentSelectedTaskKey) {
      item.classList.add("is-selected");
    }
    item.addEventListener("click", () => {
      selectTask(task);
    });

    const top = document.createElement("div");
    top.className = "detail-activity-top";
    const title = document.createElement("strong");
    title.className = "detail-activity-title";
    title.textContent = displayTaskHeadline(task);
    title.title = task.task_title || "";
    const age = document.createElement("span");
    age.className = "detail-activity-age mono";
    age.textContent = formatRelativeAge(task.last_update_age, task.timestamp);
    age.title = formatAbsoluteTime(task.timestamp);
    top.appendChild(title);
    top.appendChild(age);

    const meta = document.createElement("div");
    meta.className = "detail-activity-meta";
    meta.textContent = [
      laneLabelForTask(task),
      displayToolLabel(task),
      taskContextCopy(task),
    ]
      .filter(Boolean)
      .join(isJapanese() ? " ・ " : " · ");

    const progress = document.createElement("p");
    progress.className = "detail-activity-progress";
    progress.textContent = compactProgressText(task) || t().words.noProgress;
    progress.title = progress.textContent;

    item.appendChild(top);
    item.appendChild(meta);
    item.appendChild(progress);
    detailActivity.appendChild(item);
  });
}

function renderDecisionOptions(task, container) {
  container.innerHTML = "";
  const options = Array.isArray(task.pending_decision?.options) ? task.pending_decision.options : [];
  options.slice(0, 5).forEach((option) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "task-decision-option";
    if (option.recommended) {
      button.classList.add("is-recommended");
    }
    button.textContent = option.recommended
      ? `${option.title} · ${t().labels.recommended}`
      : option.title;
    button.title = [option.summary, option.impact].filter(Boolean).join("\n") || option.title;
    button.addEventListener("click", async (event) => {
      event.stopPropagation();
      const buttons = Array.from(container.querySelectorAll("button"));
      buttons.forEach((item) => {
        item.disabled = true;
      });
      try {
        await saveDecisionResponse(task, option);
      } catch (error) {
        console.error(error);
        buttons.forEach((item) => {
          item.disabled = false;
        });
      }
    });
    container.appendChild(button);
  });
}

function taskStatusCopy(task) {
  if (task.pending_decision && task.display_lane === "VERIFY") {
    return t().words.waitingChoice;
  }
  if (task.resolved_decision && task.display_lane === "READY") {
    return t().words.choiceSelected;
  }
  const progress = compactProgressText(task);
  const laneLabel =
    task.display_lane === "RUNNING"
      ? t().labels.running
      : task.display_lane === "READY"
        ? t().labels.ready
        : task.display_lane === "VERIFY"
          ? t().labels.verify
          : "";

  if (task.display_lane === "RUNNING") {
    if (!progress) {
      return laneLabel;
    }
    return isChinese()
      ? `${laneLabel} · ${progress}`
      : isJapanese()
        ? `${laneLabel} ・ ${progress}`
        : `${laneLabel} · ${progress}`;
  }

  if (task.display_lane === "READY") {
    if (!progress) {
      return laneLabel;
    }
    return isChinese()
      ? `${laneLabel} · ${progress}`
      : isJapanese()
        ? `${laneLabel} ・ ${progress}`
        : `${laneLabel} · ${progress}`;
  }

  if (task.display_lane === "VERIFY") {
    if (!progress) {
      return laneLabel;
    }
    return isChinese()
      ? `${laneLabel} · ${progress}`
      : isJapanese()
        ? `${laneLabel} ・ ${progress}`
        : `${laneLabel} · ${progress}`;
  }

  return progress;
}

function integrationInstallationLabel(status) {
  const labels = t().integration.labels;
  if (status === "installed") {
    return labels.installed;
  }
  if (status === "manifest_only") {
    return labels.manifestOnly;
  }
  return labels.notInstalled;
}

function integrationVerificationLabel(status) {
  const labels = t().integration.labels;
  if (status === "verified") {
    return labels.verified;
  }
  if (status === "failed") {
    return labels.failed;
  }
  if (status === "pending") {
    return labels.pending;
  }
  return labels.notInstalled;
}

function integrationSummaryText(toolStatus) {
  const summary = t().integration.summary;
  if (toolStatus.installation_status === "manifest_only") {
    return summary.manifestOnly;
  }
  if (toolStatus.verification_status === "verified") {
    return summary.installedVerified;
  }
  if (toolStatus.verification_status === "failed") {
    return summary.installedFailed;
  }
  if (toolStatus.installation_status === "installed") {
    return summary.installedPending;
  }
  return summary.notInstalled;
}

function integrationCountText(toolStatus) {
  const labels = t().integration.labels;
  if (isChinese()) {
    return `${toolStatus.managed_group_count} 条${labels.managedEvents}，当前 ${toolStatus.current_hook_group_count} 组${labels.currentHooks}。`;
  }
  if (isJapanese()) {
    return `${labels.managedEvents} ${toolStatus.managed_group_count} 件、${labels.currentHooks} ${toolStatus.current_hook_group_count} 件。`;
  }
  return `${toolStatus.managed_group_count} ${labels.managedEvents}, ${toolStatus.current_hook_group_count} ${labels.currentHooks}.`;
}

function integrationEventText(event) {
  if (!event) {
    return t().integration.labels.none;
  }
  const text = event.progress_text || event.task_title || t().integration.labels.none;
  return `${formatAbsoluteTime(event.timestamp)} · ${text}`;
}

function integrationSmokeText(smoke) {
  if (!smoke) {
    return t().integration.labels.never;
  }
  const status = String(smoke.status || "").toLowerCase();
  const prefix =
    status === "done"
      ? t().integration.labels.verified
      : status === "failed" || status === "error" || status === "blocked"
        ? t().integration.labels.failed
        : t().integration.labels.pending;
  return `${prefix} · ${formatAbsoluteTime(smoke.timestamp)}`;
}

function renderLiveSignalDiagnostics() {
  signalGrid.innerHTML = "";
  const tools = Array.isArray(currentHookStatus?.tools) ? currentHookStatus.tools : [];
  const processScanStatus = currentHookStatus?.summary?.process_scan_status || "ok";
  if (!tools.length) {
    const empty = document.createElement("div");
    empty.className = "empty-card";
    empty.textContent = t().signal.noData;
    signalGrid.appendChild(empty);
    return;
  }

  if (processScanStatus !== "ok") {
    const note = document.createElement("div");
    note.className = "signal-strip-note";
    note.textContent = t().signal.scanUnavailable;
    signalGrid.appendChild(note);
  }

  tools.forEach((toolStatus) => {
    const state = liveSignalState(toolStatus);
    const card = document.createElement("article");
    card.className = `signal-card is-${state}`;

    const top = document.createElement("div");
    top.className = "signal-card-top";
    const name = document.createElement("strong");
    name.className = "signal-name";
    name.textContent = toolStatus.display_name || toolStatus.tool;
    const status = document.createElement("span");
    status.className = "signal-status mono";
    status.textContent = liveSignalStatusLabel(state);
    top.appendChild(name);
    top.appendChild(status);

    const meta = document.createElement("div");
    meta.className = "signal-meta";
    const latestTimestamp = toolStatus?.latest_event?.timestamp || "";
    const processCount = Number(toolStatus?.active_process_count || 0);
    const runtimeCount = Number(toolStatus?.active_runtime_count || 0);
    const processText = processCount > 0 ? ` · ${processCount} local proc` : "";
    const runtimeText = runtimeCount > 0 ? ` · ${runtimeCount} wrapper runtime` : "";
    meta.textContent = latestTimestamp
      ? `${t().signal.latestLive} · ${formatAbsoluteTime(latestTimestamp)} · ${formatRelativeAge("", latestTimestamp)}${processText}${runtimeText}`
      : `${t().signal.latestLive} · ${t().signal.noData}${processText}${runtimeText}`;

    card.appendChild(top);
    card.appendChild(meta);

    if (runtimeCount > 0) {
      const runtime = document.createElement("div");
      runtime.className = "signal-note";
      runtime.textContent = isChinese()
        ? `${t().signal.wrapperLive} ${runtimeCount} 个`
        : isJapanese()
          ? `${t().signal.wrapperLive} ${runtimeCount} 件`
          : `${t().signal.wrapperLive}: ${runtimeCount}`;
      card.appendChild(runtime);
    }

    if (processCount > 0) {
      const proc = document.createElement("div");
      proc.className = "signal-note";
      proc.textContent = isChinese()
        ? `检测到 ${processCount} 个本地相关进程`
        : isJapanese()
          ? `関連するローカルプロセスを ${processCount} 件検出`
          : `Detected ${processCount} local related process${processCount === 1 ? "" : "es"}`;
      card.appendChild(proc);
    }

    if (state !== "healthy" && toolStatus.installation_status === "installed") {
      const note = document.createElement("div");
      note.className = "signal-note";
      note.textContent = t().signal.possibleGap;
      card.appendChild(note);
    }

    signalGrid.appendChild(card);
  });
}

function syncIntegrationPanelLabel() {
  integrationToggleHint.textContent = integrationPanel.open
    ? t().integration.toggle.collapse
    : t().integration.toggle.expand;
}

function restoreIntegrationPanelState() {
  integrationPanel.open = window.localStorage.getItem(INTEGRATION_PANEL_KEY) === "1";
  syncIntegrationPanelLabel();
}

function pickWideLane(lanes) {
  const candidates = [
    { id: "running", count: lanes.running.length, priority: 1 },
    { id: "ready", count: lanes.ready.length, priority: 0 },
  ].filter((candidate) => candidate.count > 5);

  if (!candidates.length) {
    return "none";
  }

  candidates.sort((left, right) => {
    if (left.count !== right.count) {
      return right.count - left.count;
    }
    return right.priority - left.priority;
  });
  return candidates[0].id;
}

function syncAttentionSidebar(attentionCount = 0) {
  attentionSidebar.dataset.open = attentionSidebarOpen ? "true" : "false";
  attentionSidebar.dataset.alert = attentionCount > 0 ? "true" : "false";
  attentionToggle.setAttribute("aria-expanded", attentionSidebarOpen ? "true" : "false");
  attentionPanel.setAttribute("aria-hidden", attentionSidebarOpen ? "false" : "true");
  attentionPanel.inert = !attentionSidebarOpen;
  attentionToggleLabel.textContent = t().labels.attention;
  attentionToggleHint.textContent = attentionSidebarOpen
    ? t().labels.collapseAttention
    : t().labels.expandAttention;
  attentionToggleCount.textContent = laneCountLabel(attentionCount);
  attentionToggleCount.hidden = attentionCount === 0;
}

function setAttentionSidebarOpen(open) {
  attentionSidebarOpen = open;
  window.localStorage.setItem(ATTENTION_SIDEBAR_KEY, attentionSidebarOpen ? "1" : "0");
}

function restoreAttentionSidebarState() {
  attentionSidebarOpen = window.localStorage.getItem(ATTENTION_SIDEBAR_KEY) === "1";
  syncAttentionSidebar(0);
}

function applyBoardLayout(lanes) {
  flowboard.dataset.wideLane = pickWideLane(lanes);
  syncAttentionSidebar(lanes.attention.length);
}

function renderHookStatus(statusPayload) {
  const grid = document.getElementById("integration-grid");
  grid.innerHTML = "";

  if (!statusPayload || !Array.isArray(statusPayload.tools) || statusPayload.tools.length === 0) {
    const empty = document.createElement("div");
    empty.className = "empty-card";
    empty.textContent = t().integration.empty;
    grid.appendChild(empty);
    return;
  }

  statusPayload.tools.forEach((toolStatus) => {
    const card = integrationTemplate.content.firstElementChild.cloneNode(true);
    card.querySelector(".integration-name").textContent = toolStatus.display_name;
    card.querySelector(".integration-scope").textContent = t().integration.labels.scope;
    card.querySelector(".integration-summary").textContent = `${integrationSummaryText(toolStatus)} ${integrationCountText(toolStatus)}`;

    const badges = card.querySelector(".integration-badges");
    const installationTone = toolStatus.installation_status === "installed" ? "active" : "reason";
    const verificationTone =
      toolStatus.verification_status === "verified"
        ? "done"
        : toolStatus.verification_status === "failed"
          ? "attention"
          : "aging";
    badges.appendChild(makeBadge(integrationInstallationLabel(toolStatus.installation_status), installationTone));
    if (toolStatus.installation_status !== "not_installed") {
      badges.appendChild(makeBadge(integrationVerificationLabel(toolStatus.verification_status), verificationTone));
    }
    badges.appendChild(
      makeBadge(
        toolStatus.backup_exists ? t().integration.labels.backupReady : t().integration.labels.backupMissing,
        toolStatus.backup_exists ? "active" : "reason",
      ),
    );
    if (toolStatus.feature_flag?.applicable) {
      badges.appendChild(
        makeBadge(
          toolStatus.feature_flag.enabled ? t().integration.labels.featureOn : t().integration.labels.featureOff,
          toolStatus.feature_flag.enabled ? "done" : "reason",
        ),
      );
    }

    const meta = card.querySelector(".integration-meta");
    meta.appendChild(
      makeMetaRow(
        t().integration.labels.latestEvent,
        integrationEventText(toolStatus.latest_event),
      ),
    );
    meta.appendChild(
      makeMetaRow(
        t().integration.labels.latestSmoke,
        integrationSmokeText(toolStatus.latest_smoke),
      ),
    );
    meta.appendChild(
      makeMetaRow(
        t().integration.labels.config,
        toolStatus.config_path || t().integration.labels.none,
        { path: true, title: toolStatus.config_path || "" },
      ),
    );
    meta.appendChild(
      makeMetaRow(
        t().integration.labels.backup,
        toolStatus.backup_path || t().integration.labels.none,
        { path: true, title: toolStatus.backup_path || "" },
      ),
    );

    grid.appendChild(card);
  });
}

function laneCountLabel(count) {
  return `${count}`;
}

function historyToggleLabel(count, open) {
  if (isChinese()) {
    return `${open ? "收起" : "查看"}另外 ${count} 次会话`;
  }
  if (isJapanese()) {
    return `ほか${count}件のセッションを${open ? "折りたたむ" : "表示"}`;
  }
  return `${open ? "Hide" : "Show"} ${count} more sessions`;
}

function createEmptyState(id, message) {
  const empty = document.createElement("div");
  empty.className = "empty-card";
  if (id !== "in-progress") {
    empty.textContent = message;
    return empty;
  }

  empty.classList.add("empty-card-running");

  const copy = document.createElement("p");
  copy.className = "empty-running-copy";
  copy.textContent = message;

  const visual = document.createElement("div");
  visual.className = "running-empty-visual";
  visual.setAttribute("aria-hidden", "true");

  const pulse = document.createElement("span");
  pulse.className = "running-empty-pulse";

  const line = document.createElement("span");
  line.className = "running-empty-line";

  const lineSecondary = document.createElement("span");
  lineSecondary.className = "running-empty-line is-secondary";

  visual.appendChild(pulse);
  visual.appendChild(line);
  visual.appendChild(lineSecondary);
  empty.appendChild(copy);
  empty.appendChild(visual);
  return empty;
}

function runningSectionTitle(type) {
  if (type === "weak") {
    return t().words.weakSignal;
  }
  return t().words.liveHook;
}

function appendLaneSection(lane, titleText, tasks) {
  const section = document.createElement("section");
  section.className = "lane-subsection";

  const title = document.createElement("div");
  title.className = "lane-subsection-title mono";
  title.textContent = `${titleText} · ${tasks.length}`;

  const body = document.createElement("div");
  body.className = "lane-subsection-body";

  groupTasksByProject(tasks).forEach((group) => {
    const sectionNode = projectGroupTemplate.content.firstElementChild.cloneNode(true);
    sectionNode.open = true;
    if (group.projectPath === currentSelectedProject) {
      sectionNode.classList.add("is-selected-project");
    }

    sectionNode.querySelector(".project-group-title").textContent = group.projectLabel;
    sectionNode.querySelector(".project-group-title").title = group.projectPath;
    sectionNode.querySelector(".project-group-meta").textContent = projectMetaText(group);
    const pathNode = sectionNode.querySelector(".project-group-path");
    pathNode.textContent = compactProjectPath(group.projectPath);
    pathNode.title = group.projectPath;

    const summary = sectionNode.querySelector(".project-group-summary");
    if (group.tasks.length > 1) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${group.tasks.length} 项`
            : isJapanese()
              ? `${group.tasks.length} 件`
              : `${group.tasks.length} ${group.tasks.length === 1 ? t().words.task : t().words.tasks}`,
          "active",
        ),
      );
    }
    const humanCount = group.tasks.filter((task) => task.owner_type === "human").length;
    const aiCount = group.tasks.filter((task) => task.owner_type !== "human").length;
    if (humanCount > 0) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${humanCount} 人工`
            : isJapanese()
              ? `人 ${humanCount}`
              : `${humanCount} Human`,
          "reason",
        ),
      );
    }
    if (aiCount > 0 && humanCount > 0) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${aiCount} AI`
            : isJapanese()
              ? `AI ${aiCount}`
              : `${aiCount} AI`,
          "active",
        ),
      );
    }
    summary.hidden = summary.children.length === 0;

    const stack = sectionNode.querySelector(".project-group-stack");
    const [primaryTask, ...historyTasks] = group.tasks;
    if (primaryTask) {
      stack.appendChild(renderTask(primaryTask));
    }

    const history = sectionNode.querySelector(".project-group-history");
    if (historyTasks.length > 0) {
      history.hidden = false;
      history.open = isExpanded("in-progress", group);
      const historyLabel = sectionNode.querySelector(".project-group-history-label");
      const historyStack = sectionNode.querySelector(".project-group-history-stack");
      historyTasks.forEach((task) => historyStack.appendChild(renderTask(task, { history: true })));
      const syncHistoryLabel = () => {
        historyLabel.textContent = historyToggleLabel(historyTasks.length, history.open);
      };
      syncHistoryLabel();
      history.addEventListener("toggle", () => {
        rememberExpansion("in-progress", group.projectPath, history.open);
        syncHistoryLabel();
      });
    } else {
      history.remove();
    }

    sectionNode.querySelector(".project-group-header").addEventListener("click", (event) => {
      event.preventDefault();
      selectProject(group.projectPath);
    });
    body.appendChild(sectionNode);
  });

  section.appendChild(title);
  section.appendChild(body);
  lane.appendChild(section);
}

function renderLane(id, tasks, emptyMessage) {
  const lane = document.getElementById(id);
  lane.innerHTML = "";
  lane.classList.toggle("is-drop-target", id === DONE_LANE_ID);
  if (!tasks.length) {
    lane.appendChild(createEmptyState(id, emptyMessage));
    return;
  }

  if (id === "in-progress") {
    const liveTasks = tasks.filter((task) => !task.is_weak_signal);
    const weakTasks = tasks.filter((task) => task.is_weak_signal);
    if (liveTasks.length && weakTasks.length) {
      appendLaneSection(lane, runningSectionTitle("live"), liveTasks);
      appendLaneSection(lane, runningSectionTitle("weak"), weakTasks);
      return;
    }
  }

  const groups = groupTasksByProject(tasks);
  groups.forEach((group) => {
    const section = projectGroupTemplate.content.firstElementChild.cloneNode(true);
    section.open = true;
    if (group.projectPath === currentSelectedProject) {
      section.classList.add("is-selected-project");
    }

    section.querySelector(".project-group-title").textContent = group.projectLabel;
    section.querySelector(".project-group-title").title = group.projectPath;
    section.querySelector(".project-group-meta").textContent = projectMetaText(group);
    const pathNode = section.querySelector(".project-group-path");
    pathNode.textContent = compactProjectPath(group.projectPath);
    pathNode.title = group.projectPath;

    const summary = section.querySelector(".project-group-summary");
    if (group.tasks.length > 1) {
    summary.appendChild(
      makeBadge(
        isChinese()
            ? `${group.tasks.length} 项`
            : isJapanese()
              ? `${group.tasks.length} 件`
              : `${group.tasks.length} ${group.tasks.length === 1 ? t().words.task : t().words.tasks}`,
          "active",
        ),
      );
    }
    const humanCount = group.tasks.filter((task) => task.owner_type === "human").length;
    const aiCount = group.tasks.filter((task) => task.owner_type !== "human").length;
    if (humanCount > 0) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${humanCount} 人工`
            : isJapanese()
              ? `人 ${humanCount}`
              : `${humanCount} Human`,
          "reason",
        ),
      );
    }
    if (aiCount > 0 && humanCount > 0) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${aiCount} AI`
            : isJapanese()
              ? `AI ${aiCount}`
              : `${aiCount} AI`,
          "active",
        ),
      );
    }
    if (group.summary.attention > 0) {
      summary.appendChild(
        makeBadge(
          isChinese()
            ? `${group.summary.attention} 异常`
            : isJapanese()
              ? `${group.summary.attention} ${t().words.attention}`
              : `${group.summary.attention} ${t().words.attention}`,
          "attention",
        ),
      );
    }
    summary.hidden = summary.children.length === 0;

    const stack = section.querySelector(".project-group-stack");
    const [primaryTask, ...historyTasks] = group.tasks;
    if (primaryTask) {
      stack.appendChild(renderTask(primaryTask));
    }

    const history = section.querySelector(".project-group-history");
    if (historyTasks.length > 0) {
      history.hidden = false;
      history.open = isExpanded(id, group);
      const historyLabel = section.querySelector(".project-group-history-label");
      const historyStack = section.querySelector(".project-group-history-stack");
      historyTasks.forEach((task) => historyStack.appendChild(renderTask(task, { history: true })));
      const syncHistoryLabel = () => {
        historyLabel.textContent = historyToggleLabel(historyTasks.length, history.open);
      };
      syncHistoryLabel();
      history.addEventListener("toggle", () => {
        rememberExpansion(id, group.projectPath, history.open);
        syncHistoryLabel();
      });
    } else {
      history.remove();
    }

    section.querySelector(".project-group-header").addEventListener("click", (event) => {
      event.preventDefault();
      selectProject(group.projectPath);
    });
    lane.appendChild(section);
  });
}

async function loadLaneOverrides() {
  const response = await fetch("/data/task_lane_overrides.json", { cache: "no-store" });
  if (!response.ok) {
    if (response.status === 404) {
      return {};
    }
    throw new Error(`Failed to fetch lane overrides: ${response.status}`);
  }
  const payload = await response.json();
  return typeof payload === "object" && payload ? payload : {};
}

async function saveTaskLaneOverride(taskKey, displayLane) {
  const response = await fetch(TASK_LANE_OVERRIDE_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      task_key: taskKey,
      display_lane: displayLane,
      updated_at: new Date().toISOString(),
    }),
  });
  if (!response.ok) {
    throw new Error(`Failed to save lane override: ${response.status}`);
  }
  const payload = await response.json();
  if (displayLane === null) {
    delete currentLaneOverrides[taskKey];
  } else if (payload.override) {
    currentLaneOverrides[taskKey] = payload.override;
  }
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
}

async function saveDecisionResponse(task, option) {
  const response = await fetch(DECISION_RESPONSE_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      request_id: task.pending_decision?.request_id,
      task_key: task.task_key,
      selected_option_id: option.id,
      selected_title: option.title,
      updated_at: new Date().toISOString(),
    }),
  });
  if (!response.ok) {
    throw new Error(`Failed to save decision response: ${response.status}`);
  }
  await hydrate();
}

function wireDropTargets() {
  const doneLane = document.getElementById(DONE_LANE_ID);
  if (!doneLane) {
    return;
  }
  doneLane.addEventListener("dragover", (event) => {
    if (!draggedTaskKey) {
      return;
    }
    event.preventDefault();
    doneLane.classList.add("is-dragover");
  });
  doneLane.addEventListener("dragleave", () => {
    doneLane.classList.remove("is-dragover");
  });
  doneLane.addEventListener("drop", async (event) => {
    if (!draggedTaskKey) {
      return;
    }
    event.preventDefault();
    doneLane.classList.remove("is-dragover");
    const taskKey = event.dataTransfer?.getData("text/plain") || draggedTaskKey;
    draggedTaskKey = null;
    if (taskKey) {
      try {
        await saveTaskLaneOverride(taskKey, "DONE");
      } catch (error) {
        console.error(error);
      }
    }
  });
}

function renderSystemStrip(snapshot) {
  const strip = document.getElementById("system-strip");
  strip.className = `system-strip state-${snapshot.system_state}`;
  strip.textContent = t().stateCopy[snapshot.system_state] || t().stateCopy.ready;
}

function renderBoardStatus(snapshot, lanes) {
  const primary = document.getElementById("board-status-primary");
  const detail = document.getElementById("board-status-detail");
  const refreshedAt = formatAbsoluteTime(snapshot.generated_at);
  const newestEventAge = snapshot.board_health?.newest_event_age;
  const oldestAttentionAge = snapshot.board_health?.oldest_attention_age;
  const activeTasks = lanes.attention.length + lanes.ready.length + lanes.running.length + lanes.verify.length;
  const attentionCount = lanes.attention.length;
  const latestLiveHook = newestLiveHookTimestamp();

  primary.textContent = `${t().words.refreshed} ${refreshedAt}`;

  if (snapshot.system_state === "no_tools_connected") {
    detail.textContent = t().words.noEventsYet;
    return;
  }

  if (snapshot.system_state === "no_tasks") {
    detail.textContent = t().words.quietBoard;
    return;
  }

  if (snapshot.system_state === "partial_ingestion") {
    detail.textContent = isChinese()
      ? `${t().words.newestUsableEvent} ${formatRelativeAge(newestEventAge)} · ${t().words.skippedLines}`
      : isJapanese()
        ? `${t().words.newestUsableEvent} ${formatRelativeAge(newestEventAge)} ・ ${t().words.skippedLines}`
        : `${t().words.newestUsableEvent} ${formatRelativeAge(newestEventAge)} · ${t().words.skippedLines}`;
    return;
  }

  if (lanes.running.length === 0 && latestLiveHook) {
    const latestLiveHookAge = Date.now() - timestampValue(latestLiveHook);
    if (latestLiveHookAge > 20 * 60 * 1000) {
      const runtimeCount = activeRuntimeCount();
      const processCount = activeProcessCount();
      detail.textContent =
        runtimeCount > 0
          ? isChinese()
            ? `进行中为空，但检测到 ${runtimeCount} 个 wrapper 活跃会话；说明 live hook 还没跟上。`
            : isJapanese()
              ? `進行中は空ですが、wrapper のアクティブセッションを ${runtimeCount} 件検出しました。live hook が追いついていません。`
              : `Running is empty, but ${runtimeCount} wrapper sessions are still active. Live hooks have not caught up yet.`
          : processCount > 0
            ? processGapMessage(processCount)
          : missingLiveSignalMessage(latestLiveHook);
      return;
    }
  }

  if (lanes.running.length === 0 && !latestLiveHook) {
    const runtimeCount = activeRuntimeCount();
    const processCount = activeProcessCount();
    if (runtimeCount > 0) {
      detail.textContent = isChinese()
        ? `进行中为空，但检测到 ${runtimeCount} 个 wrapper 活跃会话；说明第一条 live hook 还没写进来。`
        : isJapanese()
          ? `進行中は空ですが、wrapper のアクティブセッションを ${runtimeCount} 件検出しました。最初の live hook がまだ書き込まれていません。`
          : `Running is empty, but ${runtimeCount} wrapper sessions are active. The first live hook has not been written yet.`;
      return;
    }
    if (processCount > 0) {
      detail.textContent = processGapMessage(processCount);
      return;
    }
  }

  const freshnessText = newestEventAge
    ? `${t().words.newestEvent} ${formatRelativeAge(newestEventAge)}`
    : t().words.noRecentTimestamp;
  const attentionText = oldestAttentionAge
    ? `${t().words.oldestAttention} ${formatRelativeAge(oldestAttentionAge)}`
    : t().words.noLiveRisk;
  detail.textContent = isChinese()
    ? `${activeTasks} 个活跃任务 · ${attentionCount} 个异常 · ${freshnessText} · ${attentionText}`
    : isJapanese()
      ? `${activeTasks} 件の${t().words.activeTasks} ・ ${attentionCount} 件の${t().words.attention} ・ ${freshnessText} ・ ${attentionText}`
      : `${activeTasks} ${t().words.activeTasks} · ${attentionCount} ${t().words.attention} · ${freshnessText} · ${attentionText}`;
}

function renderSummary(lanes) {
  document.getElementById("lane-count-attention").textContent = laneCountLabel(lanes.attention.length);
  document.getElementById("lane-count-ready").textContent = laneCountLabel(lanes.ready.length);
  document.getElementById("lane-count-running").textContent = laneCountLabel(lanes.running.length);
  document.getElementById("lane-count-verify").textContent = laneCountLabel(lanes.verify.length);
  document.getElementById("lane-count-done").textContent = laneCountLabel(lanes.done.length);
}

function applyStaticCopy() {
  const langCopy = t();
  document.documentElement.lang = langCopy.htmlLang;
  document.title = langCopy.pageTitle;
  document.getElementById("hero-eyebrow").textContent = langCopy.heroEyebrow;
  document.getElementById("hero-title").textContent = langCopy.heroTitle;
  document.getElementById("hero-lede").textContent = langCopy.heroLede;
  document.getElementById("detail-eyebrow").textContent = langCopy.detail.eyebrow;
  detailClearButton.textContent = langCopy.detail.clear;
  document.getElementById("signal-eyebrow").textContent = langCopy.signal.eyebrow;
  document.getElementById("signal-title").textContent = langCopy.signal.title;
  document.getElementById("signal-copy").textContent = langCopy.signal.copy;
  document.getElementById("integration-eyebrow").textContent = langCopy.integration.eyebrow;
  document.getElementById("integration-title").textContent = langCopy.integration.title;
  document.getElementById("integration-lede").textContent = langCopy.integration.lede;
  syncIntegrationPanelLabel();
  document.getElementById("board-status-label").textContent = langCopy.boardStatusLabel;
  document.getElementById("tool-filter-label").textContent = langCopy.labels.tool;
  document.getElementById("project-filter-label").textContent = langCopy.labels.project;
  document.getElementById("risk-only-label").textContent = langCopy.labels.riskOnly;
  expandAttentionButton.textContent = attentionSidebarOpen
    ? langCopy.labels.collapseAttention
    : langCopy.labels.expandAttention;
  collapseDoneButton.textContent = langCopy.labels.collapseDone;
  refreshButton.textContent = langCopy.labels.refresh;
  document.getElementById("lane-title-attention").textContent = langCopy.labels.attention;
  document.getElementById("lane-title-ready").textContent = langCopy.labels.ready;
  document.getElementById("lane-title-running").textContent = langCopy.labels.running;
  document.getElementById("lane-title-verify").textContent = langCopy.labels.verify;
  document.getElementById("lane-title-done").textContent = langCopy.labels.done;
  document.getElementById("lane-copy-attention").textContent = langCopy.laneCopy.attention;
  document.getElementById("lane-copy-ready").textContent = langCopy.laneCopy.ready;
  document.getElementById("lane-copy-running").textContent = langCopy.laneCopy.running;
  document.getElementById("lane-copy-verify").textContent = langCopy.laneCopy.verify;
  document.getElementById("lane-copy-done").textContent = langCopy.laneCopy.done;

  langButtons.forEach((button) => {
    button.classList.toggle("is-active", button.dataset.lang === currentLanguage);
  });
}

function applyTheme(theme) {
  currentTheme = theme;
  document.documentElement.dataset.theme = currentTheme;
  window.localStorage.setItem(THEME_KEY, currentTheme);
  themeButtons.forEach((button) => {
    button.classList.toggle("is-active", button.dataset.theme === currentTheme);
  });
  writeUrlState();
}

function renderSnapshot(snapshot) {
  currentSnapshot = snapshot;
  applyStaticCopy();
  syncToolFilter(snapshot);
  syncProjectFilter(snapshot);
  writeUrlState();

  const lanes = splitBoard(snapshot);
  applyBoardLayout(lanes);
  renderSummary(lanes);
  renderSystemStrip(snapshot);
  renderBoardStatus(snapshot, lanes);
  renderLiveSignalDiagnostics();
  renderHookStatus(currentHookStatus);
  renderDetailPanel(snapshot);

  const empty = currentRiskOnly ? t().empty.riskOnly : null;
  renderLane("needs-attention", lanes.attention, empty || t().empty.attention);
  renderLane("ready-lane", lanes.ready, empty || t().empty.ready);
  renderLane("in-progress", lanes.running, empty || t().empty.running);
  renderLane("verify-lane", lanes.verify, empty || t().empty.verify);
  renderLane("recently-done", lanes.done, empty || t().empty.done);
}

async function loadSnapshot() {
  const response = await fetch("/data/snapshot.json", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Failed to fetch snapshot: ${response.status}`);
  }
  return response.json();
}

async function loadHookStatus() {
  const response = await fetch("/data/hook_status.json", { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Failed to fetch hook status: ${response.status}`);
  }
  return response.json();
}

async function hydrate() {
  const [snapshotResult, hookStatusResult, laneOverrideResult] = await Promise.allSettled([
    loadSnapshot(),
    loadHookStatus(),
    loadLaneOverrides(),
  ]);
  currentHookStatus = hookStatusResult.status === "fulfilled" ? hookStatusResult.value : null;
  currentLaneOverrides = laneOverrideResult.status === "fulfilled" ? laneOverrideResult.value : {};

  if (snapshotResult.status === "fulfilled") {
    renderSnapshot(snapshotResult.value);
    return;
  }

  applyStaticCopy();
  applyBoardLayout({
    attention: [],
    ready: [],
    running: [],
    verify: [],
    done: [],
  });
  renderHookStatus(currentHookStatus);
  renderSystemStrip({ system_state: "snapshot_error_degraded" });
  document.getElementById("board-status-primary").textContent = t().words.snapshotUnavailable;
  document.getElementById("board-status-detail").textContent = t().words.snapshotUnreadable;
  ["needs-attention", "ready-lane", "in-progress", "verify-lane", "recently-done"].forEach((id) =>
    renderLane(id, [], t().words.missingSnapshot),
  );
  console.error(snapshotResult.reason);
  if (hookStatusResult.status === "rejected") {
    console.warn(hookStatusResult.reason);
  }
  if (laneOverrideResult.status === "rejected") {
    console.warn(laneOverrideResult.reason);
  }
}

toolFilter.addEventListener("change", () => {
  currentToolFilter = toolFilter.value || "all";
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
});

projectFilter.addEventListener("change", () => {
  currentProjectFilter = projectFilter.value || "all";
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
});

riskOnlyToggle.addEventListener("change", () => {
  currentRiskOnly = riskOnlyToggle.checked;
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  }
});

refreshButton.addEventListener("click", () => {
  refreshButton.disabled = true;
  refreshButton.textContent = t().labels.refreshing;
  hydrate().finally(() => {
    refreshButton.disabled = false;
    refreshButton.textContent = t().labels.refresh;
  });
});

expandAttentionButton.addEventListener("click", () => {
  setAttentionSidebarOpen(true);
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  } else {
    syncAttentionSidebar(0);
  }
});

collapseDoneButton.addEventListener("click", () => {
  if (!currentSnapshot) {
    return;
  }
  setExpansionForLane("recently-done", splitBoard(currentSnapshot).done, false);
  renderSnapshot(currentSnapshot);
});

detailClearButton.addEventListener("click", () => {
  clearSelection();
});

attentionToggle.addEventListener("click", () => {
  setAttentionSidebarOpen(!attentionSidebarOpen);
  if (currentSnapshot) {
    renderSnapshot(currentSnapshot);
  } else {
    syncAttentionSidebar(0);
  }
});

themeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    applyTheme(button.dataset.theme);
  });
});

langButtons.forEach((button) => {
  button.addEventListener("click", () => {
    currentLanguage = button.dataset.lang;
    window.localStorage.setItem(LANG_KEY, currentLanguage);
    if (currentSnapshot) {
      renderSnapshot(currentSnapshot);
    } else {
      applyStaticCopy();
      renderLiveSignalDiagnostics();
      renderHookStatus(currentHookStatus);
      writeUrlState();
    }
  });
});

integrationPanel.addEventListener("toggle", () => {
  window.localStorage.setItem(INTEGRATION_PANEL_KEY, integrationPanel.open ? "1" : "0");
  syncIntegrationPanelLabel();
});

applyUrlState();
applyTheme(currentTheme);
restoreIntegrationPanelState();
restoreAttentionSidebarState();
applyStaticCopy();
wireDropTargets();
hydrate();
setInterval(hydrate, 15000);
