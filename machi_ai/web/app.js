const historyEl = document.getElementById("history");
const messagesEl = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("chat-input");
const errorEl = document.getElementById("error");
const tasksEl = document.getElementById("tasks");
const permissionsEl = document.getElementById("permissions");
const previewsEl = document.getElementById("previews");
const languageSelect = document.getElementById("chat-language");
let conversationId = null;
let humanModeLoaded = false;

function createSseParser(onEvent) {
  let buffer = "";
  function processBlock(block) {
    const data = block.split("\n")
      .filter(line => line.startsWith("data:"))
      .map(line => line.slice(5).replace(/^ /, ""))
      .join("\n");
    if (!data) return;
    if (data === "[DONE]") {
      onEvent({done: true});
      return;
    }
    onEvent(JSON.parse(data));
  }
  return {
    push(chunk) {
      buffer += chunk;
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        processBlock(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
      }
    },
    finish() {
      if (buffer.trim()) processBlock(buffer);
      buffer = "";
    }
  };
}

window.MachiSseParser = {create: createSseParser};

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({error: response.statusText}));
    throw new Error(body.error || `HTTP ${response.status}`);
  }

  return response;
}

function setCoreState(state) {
  const core = document.getElementById("ai-core");
  if (!core) return;
  core.dataset.state = state;
  core.setAttribute("aria-label", `Machi AI ${state}`);
}

async function activateHumanMode() {
  if (!humanModeLoaded) {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "/human.css";
    document.head.appendChild(css);
    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/human.js";
      script.onload = resolve;
      script.onerror = reject;
      document.body.appendChild(script);
    });
    humanModeLoaded = true;
  }
  window.MachiHumanMode.activate();
}

async function refreshStatus() {
  const response = await api("/api/status");
  const status = await response.json();
  languageSelect.value = status.language || "tanglish";
  const model = status.inference.models[0];
  document.getElementById("provider-status").textContent =
    status.inference.available ? `OLLAMA · ${model || "NO MODEL"}` : "OLLAMA · UNAVAILABLE";
  document.getElementById("hardware-status").textContent =
    `${status.hardware.cpu_count} CPUs · ${Math.round(status.usage.ram_used_percent)}% RAM USED`;
  document.getElementById("system-badges").innerHTML =
    `<span class="badge">${status.hardware.mode.toUpperCase()}</span>` +
    `<span class="badge">${status.agents.available} AGENTS</span>` +
    `<span class="badge">${status.counts.tasks} TASKS</span>`;
}

async function refreshHistory() {
  const response = await api("/api/conversations");
  const {conversations} = await response.json();
  historyEl.innerHTML = "";
  conversations.forEach(item => {
    const button = document.createElement("button");
    button.className = "history-item";
    button.textContent = item.title;
    button.onclick = () => loadConversation(item.id);
    historyEl.appendChild(button);
  });
}

async function refreshTasks() {
  const response = await api("/api/tasks");
  const {tasks} = await response.json();
  tasksEl.innerHTML = "";
  tasks.slice(0, 8).forEach(item => {
    const div = document.createElement("div");
    div.className = "task-item";
    div.innerHTML = `<span>${item.status}</span>${item.request}`;
    tasksEl.appendChild(div);
  });
}

async function refreshPermissions() {
  const response = await api("/api/permissions");
  const {permissions} = await response.json();
  permissionsEl.innerHTML = "";
  permissions.filter(item => item.status === "pending").forEach(item => {
    const div = document.createElement("div");
    div.className = "permission-item";
    div.textContent = item.action.action;
    const button = document.createElement("button");
    button.textContent = "Approve";
    button.onclick = async () => {
      try {
        const approved = await api(`/api/permissions/${item.id}/approve`, {method:"POST"});
        const result = await approved.json();
        addMessage("assistant", formatToolResult(result));
        await refreshTasks();
        await refreshPermissions();
      } catch (error) {
        setCoreState("error");
        errorEl.textContent = error.message;
        errorEl.hidden = false;
      }
    };
    div.appendChild(button);
    permissionsEl.appendChild(div);
  });
}

async function refreshPreviews() {
