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
  const response = await api("/api/previews");
  const {previews} = await response.json();
  previewsEl.innerHTML = "";
  previews.forEach(item => {
    const div = document.createElement("div");
    div.className = "preview-item";
    const link = document.createElement("a");
    link.href = item.url;
    link.target = "_blank";
    link.textContent = item.id;
    const button = document.createElement("button");
    button.textContent = "Stop";
    button.onclick = async () => {
      await api(`/api/previews/${item.id}/stop`, {method:"POST"});
      await refreshPreviews();
    };
    div.append(link, button);
    previewsEl.appendChild(div);
  });
}

function formatToolResult(result) {
  const data = result.data || {};
  if (typeof data.content === "string") return `${result.message}\n${data.content}`;
  if (typeof data.output === "string") return `${result.message}\n${data.output}`;
  if (typeof data.preview_url === "string") {
    return `${result.message}\nPreview: ${data.preview_url}\nProject: ${data.project_path}`;
  }
  if (Array.isArray(data.entries)) {
    return `${result.message}\n${data.entries.map(item => `${item.type}: ${item.name}`).join("\n")}`;
  }
  if (Array.isArray(data.matches)) {
    return `${result.message}\n${data.matches.map(item => `${item.path}:${item.line}: ${item.text}`).join("\n")}`;
  }
  return result.message;
}

async function loadConversation(id) {
  conversationId = id;
  const response = await api(`/api/conversations/${id}/messages`);
  const {messages} = await response.json();
  messagesEl.innerHTML = "";
  messages.forEach(item => addMessage(item.role, item.content));
}

function addMessage(role, content) {
  const div = document.createElement("div");
  div.className = `message ${role}`;
  div.textContent = content;
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

async function createConversation() {
  const response = await api("/api/conversations", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({title:"New conversation"})
  });
  const body = await response.json();
  conversationId = body.conversation_id;
  messagesEl.innerHTML = "";
  await refreshHistory();
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (!conversationId) await createConversation();
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  errorEl.hidden = true;
  addMessage("user", message);
  const assistant = addMessage("assistant", "");
  setCoreState("thinking");
  try {
    const response = await api("/api/chat", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({
        conversation_id:conversationId,
        message,
        language:languageSelect.value
      })
    });
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let completed = false;
    const parser = createSseParser(data => {
      if (data.done) {
        completed = true;
        setCoreState("completed");
        window.setTimeout(() => setCoreState("idle"), 900);
        return;
      }
      if (data.error) throw new Error(data.error);
      if (data.status) {
        assistant.remove();
        if (data.status === "approval_required") {
          setCoreState("error");
          addMessage("assistant", data.message);
          refreshPermissions();
        } else if (data.status === "completed") {
          setCoreState("completed");
          addMessage("assistant", formatToolResult(data));
        } else {
          errorEl.textContent = data.message;
          errorEl.hidden = false;
        }
        return;
      }
      if (data.content) {
        setCoreState("generating");
        assistant.textContent += data.content;
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    });
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      parser.push(decoder.decode(value, {stream:true}));
      if (completed) break;
    }
    parser.push(decoder.decode());
    parser.finish();
    if (!completed) throw new Error("Incomplete SSE response");
  } catch (error) {
    errorEl.textContent = error.message;
    errorEl.hidden = false;
    assistant.remove();
  }
  await refreshHistory();
  await refreshStatus();
  await refreshTasks();
  await refreshPermissions();
  await refreshPreviews();
});

document.getElementById("new-chat").onclick = createConversation;
document.getElementById("human-mode-button").onclick = activateHumanMode;
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});
refreshStatus();
refreshHistory();
refreshTasks();
refreshPermissions();
refreshPreviews();
