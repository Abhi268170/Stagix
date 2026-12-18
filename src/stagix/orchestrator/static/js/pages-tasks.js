// Tasks: the list, the form that starts one, and the page for a single task.
import {
  html, useState, useEffect, api, get, useLoad, useAction, money, count, when, duration, isActive,
  Card, Badge, StatusBadge, Meter, Empty, ErrorLine, Modal, go,
} from "/static/js/lib.js";

const SOURCES = [
  { id: "typed", label: "Type it" },
  { id: "github_issue", label: "GitHub issue" },
  { id: "document", label: "Document" },
];
const SOURCE_NAME = { typed: "Typed request", github_issue: "GitHub issue", document: "Document" };

function PrLink({ task }) {
  if (!task.pr_url) return "–";
  return html`<a href=${task.pr_url} target="_blank" rel="noopener">Draft #${task.pr_url.split("/").pop()}</a>`;
}

export function TasksPage({ me }) {
  const [tasks, reload] = useLoad(() => get("/api/tasks"), []);
  const [creating, setCreating] = useState(false);
  const anyActive = (tasks || []).some(isActive);
  useEffect(() => {
    const timer = setInterval(reload, anyActive ? 4000 : 20000);
    return () => clearInterval(timer);
  }, [anyActive]);
  const canStart = me.member_of.length > 0;

  return html`
    <div class="page-head">
      <h1>Tasks</h1>
      <div class="page-actions">
        ${canStart
          ? html`<button class="button" onClick=${() => setCreating(true)}>New task</button>`
          : html`<span class="muted">You can start tasks once a Project Manager adds you to a project.</span>`}
      </div>
    </div>
    <${Card}>
      ${tasks === null ? html`<${Empty}>Loading…<//>` : tasks.length === 0 ? html`<${Empty}>No tasks yet.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Status</th><th>Task</th><th>Project</th><th>Requested by</th><th>Started</th>
            <th class="num">Duration</th><th class="num">Cost</th><th>Pull request</th></tr></thead>
          <tbody>
            ${tasks.map((task) => html`
              <tr key=${task.id}>
                <td><${StatusBadge} task=${task} /></td>
                <td class="title">${task.can_view_content
                  ? html`<a href=${`#/tasks/${task.id}`}>${task.title}</a>${task.issue_number && html`<span class="muted"> #${task.issue_number}</span>`}`
                  : html`<a href=${`#/tasks/${task.id}`} class="muted">Numbers only</a>`}</td>
                <td>${task.project_name || html`<span class="muted">Before projects</span>`}</td>
                <td>${task.created_by}</td>
                <td>${when(task.started_at || task.created_at)}</td>
                <td class="num">${duration(task)}</td>
                <td class="num">${money(task.cost_usd)}</td>
                <td><${PrLink} task=${task} /></td>
              </tr>`)}
          </tbody>
        </table></div>`}
    <//>
    ${creating && html`<${NewTask} onClose=${() => setCreating(false)} />`}`;
}

function NewTask({ onClose }) {
  const [projects] = useLoad(async () => (await get("/api/projects")).filter((p) => p.my_role), []);
  const [projectId, setProjectId] = useState("");
  const [project] = useLoad(() => (projectId ? get(`/api/projects/${projectId}`) : Promise.resolve(null)), [projectId]);
  const [source, setSource] = useState("typed");
  const [form, setForm] = useState({ repo: "", request: "", issue: "", model: "" });
  const [file, setFile] = useState(null);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });

  useEffect(() => { if (projects && projects.length && !projectId) setProjectId(projects[0].id); }, [projects]);
  useEffect(() => { if (project) setForm((old) => ({ ...old, repo: project.repos[0]?.id || "", model: "" })); }, [project]);

  const mine = project?.mine;
  const models = (mine?.access || []).filter((a) => a.kind === "model" && a.open);
  const tools = (mine?.access || []).filter((a) => a.kind === "tool" && a.chosen);

  const [start, busy, error] = useAction(async () => {
    const data = new FormData();
    data.set("project_id", projectId);
    data.set("repo_id", form.repo);
    data.set("source", source);
    data.set("request", form.request);
    if (source === "github_issue") data.set("issue_number", form.issue);
    if (source === "document" && file) data.set("document", file);
    if (form.model) data.set("model", form.model);
    return (await api("/api/tasks", { method: "POST", body: data })).json();
  }, (task) => { onClose(); go(`#/tasks/${task.id}`); });

  return html`
    <${Modal} title="New task" onClose=${onClose}>
      ${projects === null ? html`<${Empty}>Loading…<//>` : html`
        <form class="stack" onSubmit=${(event) => { event.preventDefault(); start(); }}>
          <div class="grid-2">
            <label>Project
              <select value=${projectId} onChange=${(event) => setProjectId(event.target.value)} required>
                ${projects.map((p) => html`<option value=${p.id}>${p.name} · ${p.bu_name}</option>`)}
              </select>
            </label>
            <label>Repository
              <select value=${form.repo} onChange=${set("repo")} required>
                ${(project?.repos || []).map((r) => html`<option value=${r.id}>${r.full_name}</option>`)}
              </select>
            </label>
          </div>
          ${project && project.repos.length === 0 && html`<p class="notice warn">This project has no repo yet. Its Project Manager connects one on the project page.</p>`}

          <div>
            <div class="label">Where the request comes from</div>
            <div class="segmented" role="tablist">
              ${SOURCES.map((s) => html`
                <button type="button" role="tab" aria-selected=${source === s.id ? "true" : "false"} class=${source === s.id ? "on" : ""}
                  onClick=${() => setSource(s.id)}>${s.label}</button>`)}
            </div>
          </div>

          ${source === "github_issue" && html`
            <label>Issue number
              <input type="number" min="1" inputmode="numeric" value=${form.issue} onInput=${set("issue")} required />
            </label>`}
          ${source === "document" && html`
            <label>Document <span class="hint">Markdown, text, PDF or Word, up to 5 MB</span>
              <input type="file" accept=".md,.txt,.pdf,.docx" required onChange=${(event) => setFile(event.target.files[0] || null)} />
            </label>`}
          <label>${source === "typed" ? "Request" : "Anything to add"} ${source !== "typed" && html`<span class="hint">optional</span>`}
            <textarea rows="4" value=${form.request} onInput=${set("request")} required=${source === "typed"}
              placeholder=${source === "typed" ? "What should the agent do?" : "Extra instructions for the agent"}></textarea>
          </label>

          <div class="grid-2">
            <label>Model
              <select value=${form.model} onChange=${set("model")}>
                <option value="">Your usual choice</option>
                ${models.map((m) => html`<option value=${m.item}>${m.item}</option>`)}
              </select>
            </label>
            <div>
              <div class="label">Tools for this task</div>
              <div class="chips">
                ${tools.length ? tools.map((t) => html`<${Badge} tone="soft">${t.item}<//>`) : html`<span class="muted">None switched on</span>`}
              </div>
              ${projectId && html`<a class="hint" href=${`#/projects/${projectId}`} onClick=${onClose}>Change on the project page</a>`}
            </div>
          </div>

          ${mine && html`
            <div class="quiet-box">
              <div class="label">Your money on this project</div>
              <${Meter} used=${mine.used_usd} limit=${mine.limit_usd} period=${project.limit_period} />
              <p class="hint">A task sets aside up to $2.00 and is stopped if it reaches that. What it does not spend comes back to you.</p>
            </div>`}

          <div class="actions">
            <button class="button" disabled=${busy || !form.repo}>${busy ? "Starting…" : "Start task"}</button>
            <${ErrorLine} error=${error} />
          </div>
        </form>`}
    <//>`;
}

// ---- One task ---------------------------------------------------------------

const clip = (text, limit = 6000) => (text.length > limit ? `${text.slice(0, limit)}\n… (${count(text.length - limit)} more characters not shown)` : text);

function blockText(content) {
  if (typeof content === "string") return content;
  if (Array.isArray(content)) return content.map((part) => (typeof part.text === "string" ? part.text : JSON.stringify(part))).join("\n");
  return content === null || content === undefined ? "" : JSON.stringify(content, null, 2);
}

function Diff({ text }) {
  const lines = text.split("\n");
  const shown = lines.slice(0, 4000);
  const kind = (line) => line.startsWith("diff --git") ? "file" : line.startsWith("@@") ? "hunk"
    : line.startsWith("+") && !line.startsWith("+++") ? "add" : line.startsWith("-") && !line.startsWith("---") ? "del" : "";
  return html`<pre class="diff">${shown.map((line) => html`<span class=${kind(line)}>${line || " "}</span>`)}
    ${lines.length > shown.length && html`<span class="hunk">… ${lines.length - shown.length} more lines not shown</span>`}</pre>`;
}

function Transcript({ text }) {
  const entries = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) continue;
    let message;
    try { message = JSON.parse(line); } catch { continue; }
    const type = message._type;
    if (type === "SystemMessage" && message.subtype === "init") {
      const data = message.data || {};
      const servers = (data.mcp_servers || []).map((s) => `${s.name} (${s.status})`).join(", ");
      entries.push(html`<div class="entry note">Session started with ${data.model}. Tool servers: ${servers || "none"}.</div>`);
    } else if (type === "AssistantMessage") {
      for (const block of message.content || []) {
        if (block._type === "TextBlock" && block.text.trim()) entries.push(html`<div class="entry"><p class="prose">${block.text}</p></div>`);
        else if (block._type === "ToolUseBlock") {
          const input = block.input || {};
          const hint = input.command || input.file_path || input.pattern || input.url || input.query || input.libraryName || "";
          entries.push(html`<div class="entry"><details>
            <summary><span class="tool">${block.name}</span>${hint ? `  ${String(hint).split("\n")[0].slice(0, 160)}` : ""}</summary>
            <pre>${clip(JSON.stringify(input, null, 2))}</pre></details></div>`);
        }
      }
    } else if (type === "UserMessage") {
      if (typeof message.content === "string") {
        entries.push(html`<div class="entry"><details><summary>Task request</summary><pre>${clip(message.content)}</pre></details></div>`);
        continue;
      }
      for (const block of message.content || []) {
        if (block._type !== "ToolResultBlock") continue;
        const failed = block.is_error === true;
        entries.push(html`<div class=${`entry ${failed ? "err" : ""}`}><details>
          <summary>${failed ? "Result (error)" : "Result"}</summary><pre>${clip(blockText(block.content))}</pre></details></div>`);
      }
    } else if (type === "ResultMessage") {
      entries.push(html`<div class="entry note">Ended after ${message.num_turns} turns: ${message.subtype}.</div>`);
    } else if (type === "HarnessError") {
      entries.push(html`<div class="entry err">${message.error}</div>`);
    }
  }
  return html`<div class="transcript">${entries}</div>`;
}

const optional = async (path, read) => {
  try { return await read(await api(path)); } catch (failure) { if (failure.status) return null; throw failure; }
};

function Results({ id }) {
  const [parts] = useLoad(async () => {
    const [result, diff, calls, transcript] = await Promise.all([
      optional(`/api/tasks/${id}/result`, (r) => r.json()),
      optional(`/api/tasks/${id}/diff`, (r) => r.text()),
      optional(`/api/tasks/${id}/tool-calls`, (r) => r.json()),
      optional(`/api/tasks/${id}/transcript`, (r) => r.text()),
    ]);
    return { result, diff, calls, transcript };
  }, [id]);
  if (!parts) return html`<${Empty}>Loading the results…<//>`;
  const { result, diff, calls, transcript } = parts;
  return html`
    <${Card} title="Summary from the agent">
      <p class="prose">${(result && (result.summary || result.error)) || "No summary was produced."}</p>
    <//>
    <${Card} title="Changes">${diff && diff.trim() ? html`<${Diff} text=${diff} />` : html`<${Empty}>No changes.<//>`}<//>
    ${calls && calls.length > 0 && html`
      <${Card} title="Calls through the tool gateway">
        <div class="table-wrap"><table>
          <thead><tr><th>Server</th><th>Tool</th><th>Arguments</th><th>Result</th><th class="num">Time</th></tr></thead>
          <tbody>${calls.map((call) => html`<tr><td>${call.server}</td><td>${call.tool}</td><td class="wrap">${call.arguments.slice(0, 300)}</td>
            <td>${call.ok ? "OK" : "Failed"}</td><td class="num">${call.duration_ms} ms</td></tr>`)}</tbody>
        </table></div>
      <//>`}
    <${Card} title="Transcript">${transcript ? html`<${Transcript} text=${transcript} />` : html`<${Empty}>No transcript was saved.<//>`}<//>`;
}

export function TaskPage({ id }) {
  const [task, reload, error] = useLoad(() => get(`/api/tasks/${id}`), [id]);
  const active = task ? isActive(task) : false;
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(reload, 3000);
    return () => clearInterval(timer);
  }, [active]);
  if (error) return html`<a class="back" href="#/tasks">← All tasks</a><${Card}><${ErrorLine} error=${error} /><//>`;
  if (!task) return html`<${Empty}>Loading…<//>`;
  const fact = (label, value) => html`<div><dt>${label}</dt><dd>${value}</dd></div>`;
  return html`
    <a class="back" href="#/tasks">← All tasks</a>
    <div class="page-head">
      <h1>${task.can_view_content ? task.title : "Task"}</h1>
      <${StatusBadge} task=${task} />
    </div>
    <${Card}>
      <dl class="facts">
        ${fact("Project", task.project_name || "Before projects")}
        ${fact("Repository", task.repo)}
        ${fact("Requested by", task.created_by)}
        ${fact("Source", task.can_view_content
          ? `${SOURCE_NAME[task.source] || task.source}${task.issue_number ? ` #${task.issue_number}` : ""}${task.document_name ? `: ${task.document_name}` : ""}`
          : SOURCE_NAME[task.source] || task.source)}
        ${fact("Model", task.model || "default")}
        ${fact("Tools", task.tools.length ? task.tools.join(", ") : "none")}
        ${fact("Started", when(task.started_at))}
        ${fact("Duration", duration(task))}
        ${fact("Cost (estimate)", money(task.cost_usd))}
        ${fact("Set aside", Number(task.reserved_usd) ? money(task.reserved_usd) : "–")}
        ${fact("Model calls", count(task.model_calls))}
        ${fact("Pull request", html`<${PrLink} task=${task} />`)}
      </dl>
      ${task.error && html`<p class="notice bad">${task.error}</p>`}
    <//>
    ${!task.can_view_content
      ? html`<${Card}><${Empty}>You can see this task's numbers. Its request, changes and transcript are visible only to the person who ran it and the Project Manager.<//><//>`
      : active
        ? html`<${Card}><${Empty}>The agent is working. The summary, changes and transcript appear here when it finishes.<//><//>`
        : html`<${Results} id=${id} key=${`${id}-${task.status}`} />`}`;
}
