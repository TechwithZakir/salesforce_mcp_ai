(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const csrfToken = document.querySelector('meta[name="frappe-csrf-token"]')?.content || "";
  const debugEnabled = document.querySelector('meta[name="salesforce-debug-enabled"]')?.content === "1";
  if (window.frappe && csrfToken) frappe.csrf_token = csrfToken;
  let connected = false;
  let hasConnection = false;
  let pendingConfirmation = null;
  let agentBusy = false;
  const debugEntries = [];

  const methodLabels = {
    "salesforce_mcp_ai.api.auth.get_connection_status": "Check connection status",
    "salesforce_mcp_ai.api.auth.start_salesforce_oauth": "Start Salesforce OAuth",
    "salesforce_mcp_ai.api.auth.disconnect_salesforce": "Remove Salesforce connection",
    "salesforce_mcp_ai.api.mcp.get_mcp_tools": "Discover MCP tools",
    "salesforce_mcp_ai.api.agent.ask_salesforce": "Run AI agent",
    "salesforce_mcp_ai.api.agent.confirm_salesforce_action": "Execute confirmed action",
    "salesforce_mcp_ai.api.agent.cancel_salesforce_action": "Cancel proposed action",
  };

  function escapeHtml(value) {
    const node = document.createElement("div"); node.textContent = value == null ? "" : String(value); return node.innerHTML;
  }
  function sanitizeDebug(value) {
    return String(value || "")
      .replace(/(bearer\s+)[^\s]+/gi, "$1[REDACTED]")
      .replace(/(access_token|refresh_token|client_secret|api[_ -]?key)(\s*[:=]\s*)[^\s,}]+/gi, "$1$2[REDACTED]")
      .slice(0, 500);
  }
  function debugStep(message, status = "info", detail = "") {
    if (!debugEnabled) return;
    const entry = { time: new Date().toLocaleTimeString(), status, message: sanitizeDebug(message), detail: sanitizeDebug(detail) };
    debugEntries.push(entry);
    if (debugEntries.length > 100) debugEntries.shift();
    const list = $("debug-steps");
    if (!list) return;
    list.innerHTML = debugEntries.map((item) => `<li class="debug-step ${escapeHtml(item.status)}"><span class="debug-time">${escapeHtml(item.time)}</span><span class="debug-status">${escapeHtml(item.status)}</span><span>${escapeHtml(item.message)}${item.detail ? `<span class="debug-detail">${escapeHtml(item.detail)}</span>` : ""}</span></li>`).join("");
    list.scrollTop = list.scrollHeight;
  }
  function appendTraceDebug(trace = []) {
    trace.forEach((item) => debugStep(`MCP tool: ${item.tool}`, item.status === "Success" ? "success" : "error", `${item.status} · ${Number(item.duration || 0)}ms`));
  }
  function appendLLMDebug(entries = []) {
    entries.forEach((item) => debugStep(`LLM: ${item.step}`, item.status || "info", item.detail || ""));
  }
  function startWaiting(label) {
    const empty = $("messages").querySelector(".empty-state"); if (empty) empty.remove();
    const started = performance.now();
    const wrapper = document.createElement("div");
    wrapper.className = "message assistant waiting-message";
    wrapper.innerHTML = `<div class="bubble waiting-bubble"><span class="waiting-spinner" aria-hidden="true"></span><span><strong>${escapeHtml(label)} is working</strong><small class="waiting-status">Waiting for the server response · 0s</small></span></div>`;
    $("messages").appendChild(wrapper);
    wrapper.scrollIntoView({ behavior: "smooth", block: "end" });
    debugStep(`${label} started`, "pending", "Client waiting event");
    let lastHeartbeat = 0;
    const timer = window.setInterval(() => {
      const elapsed = Math.floor((performance.now() - started) / 1000);
      const stages = [
        "Waiting for the server response",
        "The request is still running",
        "Waiting for Salesforce MCP and the AI provider",
        "Processing may take longer for multi-tool requests",
      ];
      const stage = stages[Math.min(Math.floor(elapsed / 10), stages.length - 1)];
      const status = wrapper.querySelector(".waiting-status");
      if (status) status.textContent = `${stage} · ${elapsed}s`;
      if (elapsed >= 5 && elapsed - lastHeartbeat >= 5) {
        lastHeartbeat = elapsed;
        debugStep(`${label} still running`, "pending", `${elapsed}s elapsed · client heartbeat`);
      }
    }, 1000);
    return { wrapper, timer, started, label };
  }
  function stopWaiting(waiting, status = "success") {
    if (!waiting) return;
    window.clearInterval(waiting.timer);
    waiting.wrapper.remove();
    const elapsed = Math.round(performance.now() - waiting.started);
    debugStep(`${waiting.label} finished`, status, `${elapsed}ms elapsed`);
  }
  function safeMarkdown(value) {
    return escapeHtml(value)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/^### (.+)$/gm, "<h4>$1</h4>")
      .replace(/^## (.+)$/gm, "<h3>$1</h3>")
      .replace(/^# (.+)$/gm, "<h2>$1</h2>")
      .replace(/\n/g, "<br>");
  }
  function renderPresentation(presentation, exportId) {
    if (!presentation) return "";
    const metrics = presentation.metrics || [];
    const table = presentation.table;
    const charts = presentation.charts || [];
    let html = metrics.length ? `<div class="metric-grid">${metrics.map((metric) => `<div class="metric-card"><strong>${escapeHtml(metric.value)}</strong><span>${escapeHtml(metric.label)}</span></div>`).join("")}</div>` : "";
    charts.forEach((chart) => {
      const maximum = Math.max(...chart.values, 1);
      html += `<section class="response-chart"><h4>${escapeHtml(chart.title)}</h4>${chart.labels.map((label, index) => `<div class="chart-row"><span>${escapeHtml(label)}</span><div class="chart-track"><i style="width:${Math.max(4, (Number(chart.values[index]) / maximum) * 100)}%"></i></div><b>${Number(chart.values[index])}</b></div>`).join("")}</section>`;
    });
    if (table) {
      html += `<div class="response-table-wrap"><table class="response-table"><thead><tr>${table.columns.map((column) => `<th>${escapeHtml(column)}</th>`).join("")}</tr></thead><tbody>${table.rows.map((row) => `<tr>${row.map((value, index) => `<td>${formatTableCell(value, table.column_types?.[table.columns[index]])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    }
    if (exportId) {
      const base = `/api/method/salesforce_mcp_ai.api.exports.download_response?export_id=${encodeURIComponent(exportId)}&format=`;
      html += `<div class="export-actions"><button class="sf-button export-button" data-export-url="${base}pdf" type="button">View PDF</button>${table ? `<button class="sf-button secondary export-button" data-export-url="${base}csv" type="button">Export CSV</button>` : ""}</div>`;
    }
    return html ? `<div class="response-presentation">${html}</div>` : "";
  }
  function formatTableCell(value, type) {
    const text = value == null ? "" : String(value);
    if (type === "email" && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text)) {
      return `<a href="mailto:${encodeURIComponent(text)}">${escapeHtml(text)}</a>`;
    }
    if (type === "url" && (/^https?:\/\//i.test(text) || /^(?:www\.)?[a-z0-9.-]+\.[a-z]{2,}(?:[/?#].*)?$/i.test(text))) {
      const href = /^https?:\/\//i.test(text) ? text : `https://${text}`;
      return `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(text)}</a>`;
    }
    return escapeHtml(text);
  }
  function call(method, args = {}) {
    const label = methodLabels[method] || "Frappe API request";
    const started = performance.now();
    debugStep(label, "pending");
    return frappe.call({
      method,
      args,
      headers: csrfToken ? { "X-Frappe-CSRF-Token": csrfToken } : {},
    }).then((response) => {
      debugStep(label, "success", `${Math.round(performance.now() - started)}ms`);
      return response.message;
    }).catch((error) => {
      debugStep(label, "error", errorText(error));
      throw error;
    });
  }
  function notice(text, isError = false) {
    $("notice").textContent = text; $("notice").className = `sf-notice${isError ? " error" : ""}`; $("notice").hidden = false;
  }
  function errorText(error) {
    try { const messages = JSON.parse(error._server_messages || "[]"); if (messages.length) return JSON.parse(messages[0]).message; } catch (_) { /* fallback */ }
    return error.message || "The request could not be completed.";
  }
  async function loadStatus() {
    try {
      const status = await call("salesforce_mcp_ai.api.auth.get_connection_status");
      connected = status.connected; hasConnection = status.has_connection; $("connection-badge").textContent = status.connected ? "● Salesforce Connected" : "● Salesforce Disconnected";
      debugStep("Connection state loaded", "info", status.connected ? "Connected" : (status.has_connection ? "Saved connection requires reset" : "Not connected"));
      $("connection-badge").className = `sf-badge ${status.connected ? "connected" : "disconnected"}`;
      $("connection-detail").textContent = status.connected ? (status.salesforce_username || status.instance_url || "Your Salesforce account is connected.") : "Connect your account using OAuth 2.0 with PKCE.";
      $("mode").textContent = status.mode; $("provider").textContent = `${status.ai_provider} · ${status.ai_model || "default model"}`; $("connection-button").textContent = status.connected ? "Disconnect Salesforce" : (status.has_connection ? "Reset Salesforce Connection" : "Connect Salesforce");
      if (status.connected) loadTools(); else $("tool-list").innerHTML = '<span class="muted">Connect to discover tools.</span>';
    } catch (error) { notice(errorText(error), true); }
  }
  async function loadTools() {
    $("tool-list").innerHTML = '<span class="muted">Discovering…</span>';
    try {
      const tools = await call("salesforce_mcp_ai.api.mcp.get_mcp_tools");
      debugStep("MCP tool list received", "info", `${tools.length} allowed tool(s)`);
      $("tool-list").innerHTML = tools.length ? tools.map((tool) => `<span class="tool-pill" title="${escapeHtml(tool.description)}">${escapeHtml(tool.name)}</span>`).join("") : '<span class="muted">No allowed tools found.</span>';
    } catch (error) { $("tool-list").innerHTML = `<span class="error">${escapeHtml(errorText(error))}</span>`; }
  }
  function addMessage(role, text, trace = [], presentation = null, exportId = null) {
    const empty = $("messages").querySelector(".empty-state"); if (empty) empty.remove();
    const wrapper = document.createElement("div"); wrapper.className = `message ${role}`;
    let traceHtml = "";
    if (trace.length) traceHtml = `<details class="trace"><summary>MCP Execution Trace (${trace.length})</summary>${trace.map((item) => `<div class="trace-row ${item.status === "Success" ? "ok" : "error"}">${item.status === "Success" ? "✓" : "•"} ${escapeHtml(item.tool)} · ${escapeHtml(item.status)} · ${Number(item.duration || 0)}ms</div>`).join("")}</details>`;
    wrapper.innerHTML = `<div class="bubble">${safeMarkdown(text)}</div>${renderPresentation(presentation, exportId)}${traceHtml}`; $("messages").appendChild(wrapper);
    wrapper.querySelectorAll(".export-button").forEach((button) => button.addEventListener("click", () => { debugStep(`Export requested: ${button.textContent.replace("Export ", "")}`, "info"); window.open(button.dataset.exportUrl, "_blank"); }));
    wrapper.scrollIntoView({ behavior: "smooth", block: "end" });
  }
  function showConfirmation(confirmation) {
    pendingConfirmation = confirmation.id; $("confirmation").hidden = false;
    $("confirmation").innerHTML = `<strong>Proposed Salesforce Action</strong><p>The AI requested <b>${escapeHtml(confirmation.tool)}</b>. Confirm to execute once.</p><pre>${escapeHtml(JSON.stringify(confirmation.arguments, null, 2))}</pre><button id="confirm-action" class="sf-button" type="button">Confirm & Execute</button><button id="cancel-action" class="sf-button secondary" type="button">Cancel</button>`;
    $("confirm-action").onclick = confirmAction; $("cancel-action").onclick = cancelAction;
  }
  function setBusy(value) { agentBusy = value; $("busy").hidden = !value; $("ask-form").querySelector("button").disabled = value; $("message").disabled = value; $("suggestions").querySelectorAll("button").forEach((button) => { button.disabled = value; }); $("confirmation").querySelectorAll("button").forEach((button) => { button.disabled = value; }); }
  async function ask(message) {
    if (agentBusy) return;
    if (!connected) return notice("Connect Salesforce before asking a question.", true);
    addMessage("user", message); setBusy(true); const waiting = startWaiting("AI agent"); let waitingStatus = "success";
    try { const result = await call("salesforce_mcp_ai.api.agent.ask_salesforce", { message }); appendLLMDebug(result.debug); appendTraceDebug(result.trace); if (result.presentation?.table) debugStep("Structured analytics rendered", "success", `${result.presentation.table.total_rows} row(s) · ${result.presentation.charts.length} chart(s)`); addMessage("assistant", result.answer, result.trace || [], result.presentation, result.export_id); if (result.confirmation) { debugStep("Write action awaiting confirmation", "pending"); showConfirmation(result.confirmation); } }
    catch (error) { waitingStatus = "error"; addMessage("assistant", errorText(error)); }
    finally { stopWaiting(waiting, waitingStatus); setBusy(false); }
  }
  async function confirmAction() {
    if (!pendingConfirmation || agentBusy) return; setBusy(true); const waiting = startWaiting("Confirmed Salesforce action"); let waitingStatus = "success";
    try { const result = await call("salesforce_mcp_ai.api.agent.confirm_salesforce_action", { confirmation_id: pendingConfirmation }); appendTraceDebug(result.trace); addMessage("assistant", result.answer, result.trace || []); $("confirmation").hidden = true; pendingConfirmation = null; }
    catch (error) { waitingStatus = "error"; notice(errorText(error), true); } finally { stopWaiting(waiting, waitingStatus); setBusy(false); }
  }
  async function cancelAction() { if (agentBusy) return; if (pendingConfirmation) await call("salesforce_mcp_ai.api.agent.cancel_salesforce_action", { confirmation_id: pendingConfirmation }); pendingConfirmation = null; $("confirmation").hidden = true; debugStep("Proposed write action cancelled", "info"); addMessage("assistant", "The proposed Salesforce action was cancelled."); }
  $("connection-button").addEventListener("click", async () => { try { if (connected || hasConnection) { await call("salesforce_mcp_ai.api.auth.disconnect_salesforce"); notice("The saved Salesforce connection was removed. You can connect again."); await loadStatus(); } else { const result = await call("salesforce_mcp_ai.api.auth.start_salesforce_oauth"); window.location.assign(result.authorization_url); } } catch (error) { notice(errorText(error), true); } });
  $("refresh-tools").addEventListener("click", loadTools);
  $("clear-debug")?.addEventListener("click", () => { debugEntries.length = 0; $("debug-steps").innerHTML = ""; debugStep("Debug log cleared", "info"); });
  $("copy-debug")?.addEventListener("click", async () => { const text = debugEntries.map((item) => `[${item.time}] ${item.status.toUpperCase()} ${item.message}${item.detail ? ` — ${item.detail}` : ""}`).join("\n"); try { await navigator.clipboard.writeText(text); debugStep("Debug log copied", "success"); } catch (_) { debugStep("Could not copy debug log", "error", "Clipboard permission denied"); } });
  $("ask-form").addEventListener("submit", (event) => { event.preventDefault(); const message = $("message").value.trim(); if (message) { $("message").value = ""; ask(message); } });
  $("suggestions").addEventListener("click", (event) => { if (event.target.tagName === "BUTTON") { $("message").value = event.target.textContent; ask(event.target.textContent); } });
  debugStep("Salesforce MCP AI page loaded", "success", csrfToken ? "CSRF token available" : "CSRF token missing");
  const query = new URLSearchParams(window.location.search); if (query.get("salesforce_connected")) { debugStep("Salesforce OAuth callback completed", "success"); notice("Salesforce Connected Successfully"); } if (query.get("salesforce_error")) { debugStep("Salesforce OAuth callback failed", "error", query.get("salesforce_error")); notice(query.get("salesforce_error"), true); }
  loadStatus();
})();
