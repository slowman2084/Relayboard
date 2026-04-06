import { copy } from "./i18n.js";
import { buildQueryString, parseViewState } from "./url_state.js";

const projectGroupTemplate = document.getElementById("project-group-template");
const taskTemplate = document.getElementById("task-card-template");
const integrationTemplate = document.getElementById("integration-card-template");
const integrationPanel = document.getElementById("integration-panel");
const integrationToggleHint = document.getElementById("integration-toggle-hint");
const toolFilter = document.getElementById("tool-filter");
const projectFilter = document.getElementById("project-filter");
const riskOnlyToggle = document.getElementById("risk-only");
const refreshButton = document.getElementById("refresh-button");
const expandAttentionButton = document.getElementById("expand-attention-button");
const collapseDoneButton = document.getElementById("collapse-done-button");
const themeButtons = Array.from(document.querySelectorAll("[data-theme]"));
const langButtons = Array.from(document.querySelectorAll("[data-lang]"));

const EXPANSION_STATE_KEY = "agents-whiteboard:expansion-state";
const THEME_KEY = "agents-whiteboard:theme";
const LANG_KEY = "agents-whiteboard:lang";
const INTEGRATION_PANEL_KEY = "agents-whiteboard:integration-panel-open";
const TASK_LANE_OVERRIDE_ENDPOINT = "/api/task-lane-overrides";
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

function optionLabel(value) {
  const parts = value.split("/");
  return parts[parts.length - 1] || value;
}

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

function taskHasLiveSignalToday(task) {
  return Boolean(task.has_live_event_today);
}

function taskSourceIsDerived(task) {
  return !["hook", "wrapper", "direct"].includes(String(task.source_kind || "direct"));
}

function appendTaskContextBadges(task, badges) {
  if (task.display_lane === "VERIFY" && taskHasLiveSignalToday(task)) {
    badges.appendChild(makeBadge(t().words.hookToday, "active"));
  } else if (task.display_lane === "READY" && !taskHasLiveSignalToday(task)) {
    badges.appendChild(makeBadge(t().words.noHookToday, "aging"));
  }

  if (task.display_lane !== "DONE" && taskSourceIsDerived(task)) {
    badges.appendChild(makeBadge(t().words.logBackfill, "reason"));
  }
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
  const taskPool = allTasks(snapshot).map(applyLaneOverrideToTask);
  if (snapshot.workflow_lanes) {
    return {
      attention: filterTasks(taskPool.filter((task) => task.display_lane === "ATTENTION")),
      ready: filterTasks(taskPool.filter((task) => task.display_lane === "READY")),
      running: filterTasks(taskPool.filter((task) => task.display_lane === "RUNNING")),
      verify: filterTasks(taskPool.filter((task) => task.display_lane === "VERIFY")),
      done: filterTasks(taskPool.filter((task) => task.display_lane === "DONE")),
    };
  }

  const filteredAttention = filterTasks(taskPool.filter((task) => task.display_lane === "ATTENTION"));
  const filteredDone = filterTasks(taskPool.filter((task) => task.display_lane === "DONE"));
  const inProgressBuckets = classifyInProgressTasks(
    filterTasks(taskPool.filter((task) => task.display_lane !== "ATTENTION" && task.display_lane !== "DONE")),
  );
  return {
    attention: filteredAttention,
    ready: inProgressBuckets.ready,
    running: inProgressBuckets.running,
    verify: inProgressBuckets.verify,
    done: filteredDone,
  };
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
  if (laneId === "needs-attention") {
    return true;
  }
  if (laneId === "recently-done") {
    return false;
  }
  return group.summary.attention > 0 || group.tasks.length <= 2;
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

  const normalized = normalizeText(text).replace(/\s+/g, " ");
  const genericStates = new Set([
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
  if (genericStates.has(normalized)) {
    return "";
  }

  if (normalized === normalizeText(task.task_title)) {
    return "";
  }

  return text;
}

function renderTask(task) {
  const node = taskTemplate.content.firstElementChild.cloneNode(true);
  const badges = node.querySelector(".badges");
  const actionButton = node.querySelector(".task-action");

  if (task.display_lane === "RUNNING") {
    node.classList.add("is-running-task");
  }

  if (task.done_reason === "manual") {
    badges.appendChild(makeBadge(t().words.manualEnded, "done"));
  } else if (task.done_reason === "inactive") {
    badges.appendChild(makeBadge(t().words.quietEnded, "done"));
  } else {
    task.risk_badges.forEach((badge) => {
      badges.appendChild(makeBadge(translateBadgeLabel(badge), badge));
    });
  }

  if (
    task.risk_badges.length === 0 &&
    !task.done_reason &&
    task.freshness === "aging"
  ) {
    badges.appendChild(makeBadge(translateBadgeLabel("aging"), "aging"));
  }

  if (task.attention_reason) {
    badges.appendChild(makeBadge(translateBadgeLabel(task.attention_reason), "reason"));
  }

  appendTaskContextBadges(task, badges);

  node.querySelector(".age").textContent = formatRelativeAge(task.last_update_age, task.timestamp);
  const title = node.querySelector(".task-title");
  title.textContent = task.task_title;
  title.title = task.task_title;
  const progress = node.querySelector(".task-progress");
  const progressText = compactProgressText(task);
  if (progressText) {
    node.classList.add("has-progress");
    progress.textContent = progressText;
    progress.title = progressText;
    progress.hidden = false;
  } else {
    node.classList.add("is-brief");
    progress.hidden = true;
  }
  node.querySelector(".tool").textContent = task.tool;
  const timestamp = node.querySelector(".timestamp");
  timestamp.textContent = formatAbsoluteTime(task.timestamp);
  timestamp.title = task.timestamp || "";

  node.dataset.taskKey = task.task_key;
  node.dataset.displayLane = task.display_lane;
  if (task.display_lane !== "DONE") {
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

function syncIntegrationPanelLabel() {
  integrationToggleHint.textContent = integrationPanel.open
    ? t().integration.toggle.collapse
    : t().integration.toggle.expand;
}

function restoreIntegrationPanelState() {
  integrationPanel.open = window.localStorage.getItem(INTEGRATION_PANEL_KEY) === "1";
  syncIntegrationPanelLabel();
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

function renderLane(id, tasks, emptyMessage) {
  const lane = document.getElementById(id);
  lane.innerHTML = "";
  lane.classList.toggle("is-drop-target", id === DONE_LANE_ID);
  if (!tasks.length) {
    lane.appendChild(createEmptyState(id, emptyMessage));
    return;
  }

  const groups = groupTasksByProject(tasks);
  groups.forEach((group) => {
    const section = projectGroupTemplate.content.firstElementChild.cloneNode(true);
    section.open = true;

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
    group.tasks.forEach((task) => stack.appendChild(renderTask(task)));
    section.querySelector(".project-group-header").addEventListener("click", (event) => {
      event.preventDefault();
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
  document.getElementById("integration-eyebrow").textContent = langCopy.integration.eyebrow;
  document.getElementById("integration-title").textContent = langCopy.integration.title;
  document.getElementById("integration-lede").textContent = langCopy.integration.lede;
  syncIntegrationPanelLabel();
  document.getElementById("board-status-label").textContent = langCopy.boardStatusLabel;
  document.getElementById("tool-filter-label").textContent = langCopy.labels.tool;
  document.getElementById("project-filter-label").textContent = langCopy.labels.project;
  document.getElementById("risk-only-label").textContent = langCopy.labels.riskOnly;
  expandAttentionButton.textContent = langCopy.labels.expandAttention;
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
  renderSummary(lanes);
  renderSystemStrip(snapshot);
  renderBoardStatus(snapshot, lanes);
  renderHookStatus(currentHookStatus);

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
  if (!currentSnapshot) {
    return;
  }
  setExpansionForLane("needs-attention", splitBoard(currentSnapshot).attention, true);
  renderSnapshot(currentSnapshot);
});

collapseDoneButton.addEventListener("click", () => {
  if (!currentSnapshot) {
    return;
  }
  setExpansionForLane("recently-done", splitBoard(currentSnapshot).done, false);
  renderSnapshot(currentSnapshot);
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
applyStaticCopy();
wireDropTargets();
hydrate();
setInterval(hydrate, 15000);
