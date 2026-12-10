// The stagix web UI. Everything that comes from a task (requests, model output,
// diffs, tool results) is untrusted, so it is only ever inserted as text.
"use strict";

const $ = (selector) => document.querySelector(selector);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

class SignedOut extends Error {}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { ...(options.body ? { "content-type": "application/json" } : {}), ...options.headers },
  });
  if (response.status === 401) throw new SignedOut();
  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch { /* keep the default message */ }
    throw new Error(message);
  }
  return response;
}

const STATUS = {
  queued: "Queued",
  running: "Running",
  succeeded: "Finished",
  failed: "Failed",
  limit_exceeded: "Stopped at a limit",
  cancelled: "Cancelled",
};
const isActive = (task) => task.status === "queued" || task.status === "running";

function statusText(task) {
  if (task.status === "succeeded" && !task.pr_url) return "Finished, no changes";
  return STATUS[task.status] || task.status;
}
const badge = (task) => el("span", { class: `badge ${task.status}`, text: statusText(task) });

function money(value) {
  const amount = Number(value);
  if (!amount) return "–";
  return amount < 0.01 ? "< $0.01" : `$${amount.toFixed(2)}`;
}
function duration(task) {
  if (!task.started_at) return "–";
  const end = task.finished_at ? new Date(task.finished_at) : new Date();
  const seconds = Math.max(0, Math.round((end - new Date(task.started_at)) / 1000));
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}
const when = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "–");
const number = (value) => Number(value).toLocaleString();

function prLink(task) {
  if (!task.pr_url) return "–";
  const label = "#" + task.pr_url.split("/").pop();
  return el("a", { href: task.pr_url, target: "_blank", rel: "noopener", text: `Draft ${label}` });
}

let timer = null;
function schedule(fn, ms) {
  clearTimeout(timer);
  timer = setTimeout(fn, ms);
}

function show(id) {
  for (const section of ["signin", "list", "detail"]) $(`#${section}`).hidden = section !== id;
}

// ---- Task list -------------------------------------------------------------

async function renderList() {
  show("list");
  const tasks = await (await api("/api/tasks")).json();
  const body = $("#tasks tbody");
  body.replaceChildren(
    ...tasks.map((task) =>
      el("tr", {},
        el("td", {}, badge(task)),
        el("td", { class: "title" },
          el("a", { href: `#/tasks/${task.id}`, text: task.title }),
          task.issue_number ? el("span", { class: "muted", text: `  #${task.issue_number}` }) : null),
        el("td", { text: task.created_by }),
        el("td", { text: when(task.started_at || task.created_at) }),
        el("td", { class: "num", text: duration(task) }),
        el("td", { class: "num", text: money(task.cost_usd) }),
        el("td", {}, prLink(task)))));
  $("#tasks").hidden = tasks.length === 0;
  $("#no-tasks").hidden = tasks.length !== 0;
  schedule(route, tasks.some(isActive) ? 4000 : 20000);
}

async function setUpForm() {
  const config = await (await api("/api/config")).json();
  const form = $("#new-task");
  form.repo.replaceChildren(...config.repos.map((repo) => el("option", { value: repo, text: repo })));
  form.model.replaceChildren(
    el("option", { value: "", text: `Default (${config.default_model})` }),
    ...config.models.map((model) => el("option", { value: model, text: model })));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = $("#form-error");
    const button = form.querySelector("button[type=submit]");
    error.textContent = "";
    button.disabled = true;
    try {
      const response = await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({
          repo: form.repo.value,
          request: form.request.value,
          issue_number: form.issue_number.value ? Number(form.issue_number.value) : null,
          model: form.model.value || null,
        }),
      });
      const task = await response.json();
      form.request.value = "";
      form.issue_number.value = "";
      location.hash = `#/tasks/${task.id}`;
    } catch (failure) {
      if (failure instanceof SignedOut) return route();
      error.textContent = failure.message;
    } finally {
      button.disabled = false;
    }
  });
}

// ---- Task detail -----------------------------------------------------------

const optional = async (path, read) => {
  try {
    return await read(await api(path));
  } catch (failure) {
    if (failure instanceof SignedOut) throw failure;
    return null;
  }
};

function fact(label, value) {
  return el("div", {}, el("dt", { text: label }), el("dd", {}, value));
}

function renderDiff(text) {
  const lines = text.split("\n");
  const shown = lines.slice(0, 4000);
  const pre = el("pre", { class: "diff" });
  for (const line of shown) {
    let kind = null;
    if (line.startsWith("diff --git")) kind = "file";
    else if (line.startsWith("@@")) kind = "hunk";
    else if (line.startsWith("+") && !line.startsWith("+++")) kind = "add";
    else if (line.startsWith("-") && !line.startsWith("---")) kind = "del";
    pre.append(el("span", { class: kind, text: line || " " }));
  }
  if (lines.length > shown.length) pre.append(el("span", { class: "hunk", text: `… ${lines.length - shown.length} more lines not shown` }));
  return pre;
}

const clip = (text, limit = 6000) => (text.length > limit ? `${text.slice(0, limit)}\n… (${number(text.length - limit)} more characters not shown)` : text);

function blockText(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) return content.map((part) => (typeof part.text === "string" ? part.text : JSON.stringify(part))).join("\n");
  return content === null || content === undefined ? "" : JSON.stringify(content, null, 2);
}

function toolLine(block) {
  const input = block.input || {};
  const hint = input.command || input.file_path || input.pattern || input.url || input.query || input.libraryName || "";
  return el("summary", {}, el("span", { class: "tool", text: block.name }), hint ? `  ${String(hint).split("\n")[0].slice(0, 160)}` : "");
}

function renderTranscript(text) {
  const box = el("div", { class: "transcript" });
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    let message;
    try { message = JSON.parse(line); } catch { continue; }
    const type = message._type;
    if (type === "SystemMessage" && message.subtype === "init") {
      const data = message.data || {};
      const servers = (data.mcp_servers || []).map((server) => `${server.name} (${server.status})`).join(", ");
      box.append(el("div", { class: "entry note", text: `Session started with ${data.model}. Tool servers: ${servers || "none"}.` }));
    } else if (type === "AssistantMessage") {
      for (const block of message.content || []) {
        if (block._type === "TextBlock" && block.text.trim()) {
          box.append(el("div", { class: "entry" }, el("p", { class: "prose", text: block.text })));
        } else if (block._type === "ToolUseBlock") {
          box.append(el("div", { class: "entry" }, el("details", {}, toolLine(block), el("pre", { text: clip(JSON.stringify(block.input, null, 2)) }))));
        }
      }
    } else if (type === "UserMessage") {
      if (typeof message.content === "string") {
        box.append(el("div", { class: "entry" }, el("details", {}, el("summary", { text: "Task request" }), el("pre", { text: clip(message.content) }))));
        continue;
      }
      for (const block of message.content || []) {
        if (block._type !== "ToolResultBlock") continue;
        const failed = block.is_error === true;
        box.append(el("div", { class: `entry${failed ? " err" : ""}` },
          el("details", {}, el("summary", { text: failed ? "Result (error)" : "Result" }), el("pre", { text: clip(blockText(block.content)) }))));
      }
    } else if (type === "ResultMessage") {
      box.append(el("div", { class: "entry note", text: `Ended after ${message.num_turns} turns: ${message.subtype}.` }));
    } else if (type === "HarnessError") {
      box.append(el("div", { class: "entry err", text: message.error }));
    }
  }
  return box;
}

let loadedArtifactsFor = null;

async function renderDetail(id) {
  const task = await (await api(`/api/tasks/${id}`)).json();
  const root = $("#detail");
  const header = el("div", { id: "task-head" },
    el("a", { class: "back", href: "#/", text: "← All tasks" }),
    el("div", { class: "head" }, el("h1", { text: task.title }), badge(task)),
    el("div", { class: "card" },
      el("dl", { class: "facts" },
        fact("Repository", task.repo),
        fact("Issue", task.issue_number ? `#${task.issue_number}` : "–"),
        fact("Requested by", task.created_by),
        fact("Model", task.model || "default"),
        fact("Started", when(task.started_at)),
        fact("Duration", duration(task)),
        fact("Cost (estimate)", money(task.cost_usd)),
        fact("Tokens", `${number(task.tokens_used)} of ${number(task.max_tokens)}`),
        fact("Model calls", number(task.model_calls)),
        fact("Pull request", prLink(task))),
      task.error ? el("p", { class: "notice", text: task.error }) : null));

  const stale = root.dataset.task !== id;
  if (stale) {
    root.replaceChildren(header, el("div", { id: "task-body" }));
    root.dataset.task = id;
    loadedArtifactsFor = null;
  } else {
    $("#task-head").replaceWith(header);
  }
  show("detail");

  if (isActive(task)) {
    $("#task-body").replaceChildren(el("p", { class: "muted", text: "The agent is working. The summary, changes and transcript appear here when it finishes." }));
    return schedule(route, 3000);
  }
  if (loadedArtifactsFor === id) return;
  loadedArtifactsFor = id;

  const [result, diff, calls, transcript] = await Promise.all([
    optional(`/api/tasks/${id}/result`, (r) => r.json()),
    optional(`/api/tasks/${id}/diff`, (r) => r.text()),
    optional(`/api/tasks/${id}/tool-calls`, (r) => r.json()),
    optional(`/api/tasks/${id}/transcript`, (r) => r.text()),
  ]);
  const body = [];
  body.push(el("h2", { text: "Summary from the agent" }),
    el("div", { class: "card" }, el("p", { class: "prose", text: (result && (result.summary || result.error)) || "No summary was produced." })));
  body.push(el("h2", { text: "Changes" }), diff && diff.trim() ? renderDiff(diff) : el("p", { class: "muted", text: "No changes." }));
  if (calls && calls.length) {
    body.push(el("h2", { text: "Calls through the tool gateway" }),
      el("div", { class: "table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, el("th", { text: "Server" }), el("th", { text: "Tool" }), el("th", { text: "Arguments" }), el("th", { text: "Result" }), el("th", { class: "num", text: "Time" }))),
        el("tbody", {}, calls.map((call) => el("tr", {},
          el("td", { text: call.server }), el("td", { text: call.tool }), el("td", { text: call.arguments.slice(0, 300) }),
          el("td", { text: call.ok ? "OK" : "Failed" }), el("td", { class: "num", text: `${call.duration_ms} ms` })))))));
  }
  body.push(el("h2", { text: "Transcript" }), transcript ? renderTranscript(transcript) : el("p", { class: "muted", text: "No transcript was saved." }));
  $("#task-body").replaceChildren(...body);
}

// ---- Start-up ----------------------------------------------------------------

let ready = false;

async function route() {
  clearTimeout(timer);
  try {
    if (!ready) {
      const me = await (await api("/api/me")).json();
      $("#login").textContent = me.login;
      if (me.avatar_url) { $("#avatar").src = me.avatar_url; $("#avatar").hidden = false; }
      $("#who").hidden = false;
      await setUpForm();
      ready = true;
    }
    const match = location.hash.match(/^#\/tasks\/([0-9a-f-]{36})$/);
    if (match) await renderDetail(match[1]);
    else await renderList();
  } catch (failure) {
    if (failure instanceof SignedOut) {
      ready = false;
      $("#who").hidden = true;
      return show("signin");
    }
    schedule(route, 5000);  // the server may be restarting; try again shortly
  }
}

$("#signout").addEventListener("click", async () => {
  await fetch("/auth/logout", { method: "POST" });
  location.hash = "#/";
  route();
});
window.addEventListener("hashchange", route);
route();
