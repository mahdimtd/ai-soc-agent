const connectBtn = document.getElementById("connect-btn");
const disconnectBtn = document.getElementById("disconnect-btn");
const clearBtn = document.getElementById("clear-btn");
const dot = document.getElementById("dot");
const connectionState = document.getElementById("connection-state");
const statusText = document.getElementById("status-text");
const alertsContainer = document.getElementById("alerts-container");
const alertTemplate = document.getElementById("alert-template");
const alertCount = document.getElementById("alert-count");
const doneCount = document.getElementById("done-count");

if (
  !connectBtn ||
  !disconnectBtn ||
  !clearBtn ||
  !dot ||
  !connectionState ||
  !statusText ||
  !alertsContainer ||
  !alertTemplate ||
  !alertCount ||
  !doneCount
) {
  throw new Error("UI initialization failed: required DOM elements are missing.");
}

let source = null;
const cards = new Map();
let completed = 0;

if (window.marked && typeof window.marked.setOptions === "function") {
  window.marked.setOptions({
    gfm: true,
    breaks: true,
  });
}

function preprocessMarkdown(text) {
  if (!text) {
    return "";
  }
  // Models often wrap markdown itself inside ```markdown ... ``` fences.
  // Unwrap those so tables/headings render as markdown instead of code blocks.
  return text.replace(/```(?:markdown|md)\s*([\s\S]*?)```/gi, "$1");
}

function renderMarkdown(text) {
  const input = preprocessMarkdown(text);
  if (!window.marked || typeof window.marked.parse !== "function") {
    return null;
  }
  const rendered = window.marked.parse(input);
  if (window.DOMPurify && typeof window.DOMPurify.sanitize === "function") {
    return window.DOMPurify.sanitize(rendered);
  }
  return rendered;
}

function applyDirectionalFormatting(reportElement) {
  reportElement.setAttribute("dir", "auto");

  const blockNodes = reportElement.querySelectorAll(
    "p, li, h1, h2, h3, h4, h5, h6, blockquote, td, th"
  );
  blockNodes.forEach((node) => {
    if (!node.hasAttribute("dir")) {
      node.setAttribute("dir", "auto");
    }
  });

  const ltrNodes = reportElement.querySelectorAll("code, pre, kbd, samp");
  ltrNodes.forEach((node) => node.setAttribute("dir", "ltr"));
}

function updateReport(card) {
  const rendered = renderMarkdown(buildReportContent(card));
  if (rendered === null) {
    card.report.textContent = buildReportContent(card);
  } else {
    card.report.innerHTML = rendered;
  }
  applyDirectionalFormatting(card.report);
  card.report.scrollTop = card.report.scrollHeight;
}

function setConnection(connected) {
  dot.classList.toggle("dot-on", connected);
  dot.classList.toggle("dot-off", !connected);
  connectionState.textContent = connected ? "Connected" : "Disconnected";
  connectBtn.disabled = connected;
  disconnectBtn.disabled = !connected;
}

function updateStatus(text) {
  statusText.textContent = text;
}

function updateCounters() {
  alertCount.textContent = String(cards.size);
  doneCount.textContent = String(completed);
}

function buildReportContent(card) {
  let content = card.reportBuffer || "";
  if (card.chatLines.length > 0) {
    const chatSection = card.chatLines.join("\n");
    content = content ? `${content}\n\n---\n${chatSection}` : chatSection;
  }
  return content;
}

function buildInlineChatRow() {
  const form = document.createElement("form");
  form.className = "report-chat-form";
  form.innerHTML = `
    <input class="report-chat-input" type="text" placeholder="سوال خود را بپرسید..." />
    <button type="submit" class="btn report-chat-send" aria-label="ارسال">
      <span aria-hidden="true">➤</span>
    </button>
  `;
  return form;
}

function setChatPending(card, pending) {
  card.asking = pending;
  card.chatInput.disabled = pending;
  card.chatSendBtn.disabled = pending;
}

function appendInlineChatLine(card, role, text) {
  const normalized = String(text || "").trim();
  if (!normalized) {
    return;
  }

  if (role === "user") {
    card.chatLines.push(`**کاربر:** ${normalized}`);
  } else {
    card.chatLines.push(`**پاسخ:** ${normalized}`);
  }
  updateReport(card);
}

function askQuestion(alertId) {
  const card = cards.get(alertId);
  if (!card || card.asking) {
    return;
  }

  const question = card.chatInput.value.trim();
  if (!question) {
    return;
  }

  card.chatInput.value = "";
  appendInlineChatLine(card, "user", question);
  setChatPending(card, true);
  setChatPending(card, false);
  card.chatInput.focus();
}

function addAgentReply(alertId, replyText) {
  const card = cards.get(alertId);
  if (!card) {
    return;
  }
  appendInlineChatLine(card, "assistant", replyText);
}

function createCard(data) {
  const node = alertTemplate.content.firstElementChild.cloneNode(true);
  const title = node.querySelector(".alert-title");
  const meta = node.querySelector(".alert-meta");
  const report = node.querySelector(".report");
  const reportWrap = node.querySelector(".report-wrap");
  const raw = node.querySelector(".raw");
  const badge = node.querySelector(".badge");
  let chatForm = node.querySelector(".report-chat-form");
  let chatInput = node.querySelector(".report-chat-input");
  let chatSendBtn = node.querySelector(".report-chat-send");

  if ((!chatForm || !chatInput || !chatSendBtn) && reportWrap) {
    reportWrap.appendChild(buildInlineChatRow());
    chatForm = node.querySelector(".report-chat-form");
    chatInput = node.querySelector(".report-chat-input");
    chatSendBtn = node.querySelector(".report-chat-send");
  }

  if (!report || !chatForm || !chatInput || !chatSendBtn) {
    throw new Error("Unable to initialize per-alert chat box.");
  }

  title.textContent = `Alert ${data.uuid || "unknown"}`;
  if (data.received_at) {
    const receivedAt = new Date(data.received_at);
    const dateValue = receivedAt.toLocaleDateString("en-US");
    const timeValue = receivedAt.toLocaleTimeString("en-US");
    meta.innerHTML = `<span class="meta-line">Date: ${dateValue}</span><span class="meta-line">Time: ${timeValue}</span>`;
  } else {
    meta.innerHTML = '<span class="meta-line">Date: Unknown</span><span class="meta-line">Time: Unknown</span>';
  }
  raw.textContent = data.raw_alert;
  report.textContent = "";

  cards.set(data.id, {
    node,
    report,
    badge,
    reportBuffer: "",
    chatLines: [],
    chatInput,
    chatSendBtn,
    asking: false,
  });

  chatForm.addEventListener("submit", (event) => {
    event.preventDefault();
    askQuestion(data.id);
  });

  chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      askQuestion(data.id);
    }
  });

  alertsContainer.prepend(node);
  updateCounters();
}

function appendToken(data) {
  const card = cards.get(data.id);
  if (!card) {
    return;
  }
  card.reportBuffer += data.token;
  updateReport(card);
}

function markDone(data) {
  const card = cards.get(data.id);
  if (!card) {
    return;
  }
  card.badge.textContent = "بررسی شد";
  card.badge.classList.add("done");
  completed += 1;
  updateCounters();
}

function markError(data) {
  if (data.id && cards.has(data.id)) {
    const card = cards.get(data.id);
    card.badge.textContent = "خطا";
    card.badge.classList.add("error");
    card.reportBuffer += `\n\n[Error] ${data.message}`;
    updateReport(card);
  }
  updateStatus(data.message || "An error occurred.");
}

function clearAlerts() {
  cards.clear();
  completed = 0;
  alertsContainer.innerHTML = "";
  updateCounters();
  updateStatus("Alerts panel cleared.");
}

function disconnect() {
  if (source) {
    source.close();
    source = null;
  }
  setConnection(false);
  updateStatus("Disconnected from stream.");
}

function connect() {
  if (typeof EventSource === "undefined") {
    updateStatus("This browser does not support EventSource (SSE).");
    return;
  }

  if (source) {
    source.close();
  }

  source = new EventSource("/api/stream");
  setConnection(true);
  updateStatus("Connecting to live stream...");

  source.addEventListener("status", (event) => {
    const data = JSON.parse(event.data);
    updateStatus(data.message || "Connected");
  });

  source.addEventListener("alert", (event) => {
    const data = JSON.parse(event.data);
    createCard(data);
    updateStatus(`New alert received (${data.uuid || "unknown"}).`);
  });

  source.addEventListener("token", (event) => {
    const data = JSON.parse(event.data);
    appendToken(data);
  });

  source.addEventListener("done", (event) => {
    const data = JSON.parse(event.data);
    markDone(data);
    updateStatus(data.message || "Analysis complete.");
  });

  source.addEventListener("ping", () => {
    // keep-alive event; no UI action needed
  });

  source.addEventListener("app_error", (event) => {
    try {
      const data = JSON.parse(event.data);
      markError(data);
    } catch (_err) {
      updateStatus("Stream connection error.");
    }
  });

  source.onerror = () => {
    if (source) {
      source.close();
      source = null;
    }
    setConnection(false);
    updateStatus("Stream disconnected. Press Connect to retry.");
  };
}

connectBtn.addEventListener("click", connect);
disconnectBtn.addEventListener("click", disconnect);
clearBtn.addEventListener("click", clearAlerts);

updateCounters();
window.addEventListener("error", (event) => {
  const message = event?.message || "Client-side error";
  updateStatus(`UI error: ${message}`);
});

window.addEventListener("load", () => {
  connect();
});

// Helper for future backend integration:
// call `window.addAgentReply(alertId, "answer text")` to append response in same alert box.
window.addAgentReply = addAgentReply;
