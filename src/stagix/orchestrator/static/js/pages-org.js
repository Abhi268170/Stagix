// The organisation side: overview, projects, spend, requests, and managing the chain.
import {
  html, useState, get, send, useLoad, useAction, money, count, when, periodWord,
  Card, Badge, Stat, Meter, Empty, ErrorLine, Modal, EditAmount, Toggle,
} from "/static/js/lib.js";
import { BarList, DayColumns } from "/static/js/charts.js";

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const sum = (rows, key) => rows.reduce((total, row) => total + Number(row[key] || 0), 0);
function groupBy(rows, idKey, labelKey) {
  const groups = new Map();
  for (const row of rows) {
    const group = groups.get(row[idKey]) || { id: row[idKey], label: row[labelKey], rows: [] };
    group.rows.push(row);
    groups.set(row[idKey], group);
  }
  return [...groups.values()].map((g) => ({ ...g, cost: sum(g.rows, "cost_usd"), tasks: sum(g.rows, "tasks"), prs: sum(g.rows, "pull_requests") }))
    .sort((a, b) => b.cost - a.cost);
}
const WHY_CLOSED = {
  org: "Switched off for the whole organisation",
  bu: "Switched off for this business unit",
  project: "Not on this project's list",
  manager: "Switched off for you by the Project Manager",
};
const KIND = { model: "Model", tool: "Tool" };

// ---- First-time setup ---------------------------------------------------------------

export function SetupPage({ onDone }) {
  const [form, setForm] = useState({ name: "", limit: "1000" });
  const [create, busy, error] = useAction(
    () => send("POST", "/api/setup", { name: form.name, monthly_limit_usd: form.limit }), onDone);
  return html`
    <${Card} class="narrow" title="Set up your organisation">
      <p class="muted">You are the first person here, so you become the organisation admin. You can add other admins afterwards.</p>
      <form class="stack" onSubmit=${(event) => { event.preventDefault(); create(); }}>
        <label>Organisation name
          <input value=${form.name} required maxlength="200" onInput=${(event) => setForm({ ...form, name: event.target.value })} />
        </label>
        <label>Money for agents each month <span class="hint">the pot that every limit is handed down from</span>
          <span class="money-input"><span>$</span><input type="number" min="0" step="0.01" required value=${form.limit}
            onInput=${(event) => setForm({ ...form, limit: event.target.value })} /></span>
        </label>
        <div class="actions"><button class="button" disabled=${busy}>Create</button><${ErrorLine} error=${error} /></div>
      </form>
    <//>`;
}

// ---- Overview --------------------------------------------------------------------------

export function OverviewPage({ me }) {
  const [spend] = useLoad(() => get("/api/spend"), []);
  const [projects] = useLoad(() => get("/api/projects"), []);
  const [requests] = useLoad(() => get("/api/requests"), []);
  if (!spend || !projects || !requests) return html`<${Empty}>Loading…<//>`;
  const rows = spend.rows;
  const total = sum(rows, "cost_usd");
  const tasks = sum(rows, "tasks");
  const prs = sum(rows, "pull_requests");
  const waiting = requests.filter((r) => r.can_decide).length;
  const scope = me.is_org_admin ? "across the organisation" : me.bu_head_of.length ? "in your business units" : me.manager_of.length ? "on your projects" : "by you";
  const monthName = new Date(`${spend.month}-01T00:00:00`).toLocaleDateString([], { month: "long", year: "numeric" });
  const mine = projects.filter((p) => p.my_role);

  return html`
    <div class="page-head"><h1>Overview</h1><span class="muted">${monthName}</span></div>
    <${Card} class="stats">
      <${Stat} hero label=${`Spent this month ${scope}`} value=${money(total, { exact: true })}
        hint=${spend.organisation_limit_usd !== null && html`<${Meter} used=${total} limit=${spend.organisation_limit_usd} period="monthly" />`} />
      <${Stat} label="Tasks run" value=${count(tasks)} />
      <${Stat} label="Pull requests opened" value=${count(prs)} />
      <${Stat} label="Average cost of a task" value=${tasks ? money(total / tasks) : "–"} />
      <${Stat} label="Requests waiting for you" value=${count(waiting)}
        hint=${waiting > 0 && html`<a href="#/requests">Review them</a>`} />
    <//>
    <div class="grid-2">
      <${Card} title="Spend by business unit"><${BarList} rows=${groupBy(rows, "bu_id", "bu").map((g) => ({ label: g.label, value: g.cost }))} /><//>
      <${Card} title="Spend by project"><${BarList} rows=${groupBy(rows, "project_id", "project").map((g) => ({ label: g.label, value: g.cost, sub: g.rows[0].bu }))} /><//>
    </div>
    <${Card} title="Spend by day"><${DayColumns} days=${spend.days} month=${spend.month} /><//>
    ${mine.length > 0 && html`
      <${Card} title="Your projects">
        <div class="tiles">
          ${mine.map((p) => html`
            <a class="tile" href=${`#/projects/${p.id}`}>
              <div class="tile-title">${p.name}</div>
              <div class="muted">${p.bu_name} · ${p.my_role === "manager" ? "Project Manager" : "Member"}</div>
              <${Meter} used=${p.used_usd} limit=${p.limit_usd} period=${p.limit_period} />
            </a>`)}
        </div>
      <//>`}`;
}

// ---- Projects ----------------------------------------------------------------------------

export function ProjectsPage() {
  const [projects] = useLoad(() => get("/api/projects"), []);
  if (!projects) return html`<${Empty}>Loading…<//>`;
  return html`
    <div class="page-head"><h1>Projects</h1></div>
    <${Card}>
      ${projects.length === 0 ? html`<${Empty}>You are not on any project yet. A Project Manager adds members; the head of a business unit creates projects.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Project</th><th>Business unit</th><th>Your role</th><th class="num">Members</th><th style="width:34%">Used of its limit</th></tr></thead>
          <tbody>${projects.map((p) => html`
            <tr>
              <td class="title"><a href=${`#/projects/${p.id}`}>${p.name}</a></td>
              <td>${p.bu_name}</td>
              <td>${p.my_role === "manager" ? "Project Manager" : p.my_role === "member" ? "Member" : html`<span class="muted">Numbers only</span>`}</td>
              <td class="num">${p.member_count}</td>
              <td><${Meter} used=${p.used_usd} limit=${p.limit_usd} period=${p.limit_period} compact /></td>
            </tr>`)}</tbody>
        </table></div>`}
    <//>`;
}

function AskForMore({ target, targetId, what, onDone }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ amount: "", note: "" });
  const [ask, busy, error] = useAction(
    () => send("POST", "/api/requests", { kind: "budget", target, target_id: targetId, amount_usd: form.amount, note: form.note || null }),
    () => { setOpen(false); onDone && onDone(); });
  return html`
    <button class="link" onClick=${() => setOpen(true)}>Ask for more</button>
    ${open && html`
      <${Modal} title=${`Ask for more for ${what}`} onClose=${() => setOpen(false)}>
        <form class="stack" onSubmit=${(event) => { event.preventDefault(); ask(); }}>
          <label>How much more
            <span class="money-input"><span>$</span><input type="number" min="0.01" step="0.01" required value=${form.amount}
              onInput=${(event) => setForm({ ...form, amount: event.target.value })} /></span>
          </label>
          <label>Why <span class="hint">optional</span>
            <textarea rows="2" maxlength="1000" value=${form.note} onInput=${(event) => setForm({ ...form, note: event.target.value })}></textarea>
          </label>
          <p class="hint">The request goes to the level above, which can only give what it still has spare.</p>
          <div class="actions"><button class="button" disabled=${busy}>Send request</button><${ErrorLine} error=${error} /></div>
        </form>
      <//>`}`;
}

function restrict(scope, scopeId, entry, off) {
  return send("PUT", "/api/restrictions", { scope, scope_id: scopeId, kind: entry.kind, item: entry.item, off });
}

function MyPlace({ project, reload }) {
  const mine = project.mine;
  const [act, busy, error] = useAction(async (work) => work(), reload);
  const tools = mine.access.filter((a) => a.kind === "tool");
  const models = mine.access.filter((a) => a.kind === "model");
  const offTools = tools.filter((t) => t.open && !t.chosen).map((t) => t.item);
  const setTool = (tool, on) => act(() => send("PATCH", `/api/memberships/${mine.membership_id}/choices`,
    { tools_off: on ? offTools.filter((t) => t !== tool) : [...offTools, tool] }));
  const request = (entry) => act(() => send("POST", "/api/requests",
    { kind: entry.kind, target: "membership", target_id: mine.membership_id, item: entry.item }));
  const row = (entry, control) => html`
    <div class="switch-row">
      <div><div class="switch-name">${entry.item}</div>
        <div class="hint">${entry.open ? entry.about : WHY_CLOSED[entry.blocked_by]}${entry.granted ? " · approved for you" : ""}</div></div>
      ${entry.open ? control : html`<button class="button small ghost" disabled=${busy} onClick=${() => request(entry)}>Request</button>`}
    </div>`;
  return html`
    <${Card} title="Your place on this project">
      <div class="grid-2">
        <div>
          <div class="label">Your money${mine.designation ? ` · ${mine.designation}` : ""}</div>
          <${Meter} used=${mine.used_usd} limit=${mine.limit_usd} period=${project.limit_period} />
          <p class="hint">You can start tasks worth ${money(mine.remaining_usd)} more.
            <${AskForMore} target="membership" targetId=${mine.membership_id} what="yourself" onDone=${reload} /></p>
        </div>
        <label>Your usual model
          <select value=${mine.preferred_model || ""} disabled=${busy}
            onChange=${(event) => act(() => send("PATCH", `/api/memberships/${mine.membership_id}/choices`, { preferred_model: event.target.value }))}>
            <option value="">The organisation's default</option>
            ${models.filter((m) => m.open).map((m) => html`<option value=${m.item}>${m.item}</option>`)}
          </select>
        </label>
      </div>
      <div class="label spaced">Tools you use</div>
      <div class="switches">
        ${tools.map((tool) => row(tool, html`<${Toggle} on=${tool.chosen} disabled=${busy} label=${`Use ${tool.item}`} onChange=${(on) => setTool(tool.item, on)} />`))}
      </div>
      ${models.some((m) => !m.open) && html`
        <div class="label spaced">Models not open to you</div>
        <div class="switches">${models.filter((m) => !m.open).map((model) => row(model, null))}</div>`}
      <${ErrorLine} error=${error} />
    <//>`;
}

function Members({ project, reload }) {
  const [form, setForm] = useState({ login: "", designation: "", limit: "0", role: "member" });
  const [open, setOpen] = useState(null);
  const [add, busy, error] = useAction(
    () => send("POST", `/api/projects/${project.id}/members`,
      { login: form.login.trim(), designation: form.designation || null, limit_usd: form.limit || "0", role: form.role }),
    (added) => { setForm({ login: "", designation: "", limit: "0", role: "member" }); if (added?.invite_link) setInvite(added); reload(); });
  const [invite, setInvite] = useState(null);
  const [act, acting, actError] = useAction(async (work) => work(), reload);
  const canManage = project.can_manage_members;
  return html`
    <${Card} title="Members" action=${html`<span class="muted">${money(project.handed_out_usd, { exact: true })} of ${money(project.limit_usd, { exact: true })} handed out</span>`}>
      <div class="table-wrap"><table>
        <thead><tr><th>Person</th><th>Role</th><th>Designation</th><th>Limit</th><th style="width:26%">Used</th><th></th></tr></thead>
        <tbody>
          ${project.members.map((m) => html`
            <tr>
              <td class="title">${m.login}${m.pending && html` <span class="pending">not signed in yet</span>`}</td>
              <td>${m.role === "manager" ? "Project Manager" : "Member"}</td>
              <td>${m.designation || html`<span class="muted">–</span>`}</td>
              <td>${canManage
                ? html`<${EditAmount} value=${m.limit_usd} onSave=${async (amount) => { await send("PATCH", `/api/memberships/${m.id}`, { limit_usd: amount }); reload(); }} />`
                : money(m.limit_usd, { exact: true })}</td>
              <td><${Meter} used=${m.used_usd} limit=${m.limit_usd} compact /></td>
              <td><div class="row-actions">
                ${project.member_access && html`<button class="link" onClick=${() => setOpen(open === m.id ? null : m.id)}>${open === m.id ? "Hide" : "What they can use"}</button>`}
                ${canManage && m.pending && html`<${FreshLink} login=${m.login} />`}
                ${canManage && html`<button class="link danger" disabled=${acting} onClick=${() => act(() => send("DELETE", `/api/memberships/${m.id}`))}>Remove</button>`}
              </div></td>
            </tr>
            ${open === m.id && html`
              <tr class="sub"><td colspan="6">
                <div class="switches">
                  ${project.member_access[m.id].map((entry) => {
                    const fixed = ["org", "bu", "project"].includes(entry.blocked_by);
                    return html`
                      <div class="switch-row">
                        <div><div class="switch-name">${KIND[entry.kind]}: ${entry.item}</div>
                          <div class="hint">${fixed ? WHY_CLOSED[entry.blocked_by] : entry.blocked_by === "manager" ? "Switched off for this person" : "Open to this person"}${entry.granted ? " · approved for them" : ""}</div></div>
                        <${Toggle} on=${entry.open} disabled=${fixed || acting} label=${`Allow ${entry.item} for ${m.login}`}
                          onChange=${(on) => act(() => restrict("membership", m.id, entry, !on))} />
                      </div>`;
                  })}
                </div>
              </td></tr>`}`)}
        </tbody>
      </table></div>
      <${ErrorLine} error=${actError} />
      ${canManage && html`
        <form class="inline-add" onSubmit=${(event) => { event.preventDefault(); add(); }}>
          <label>Sign-in name<input autocapitalize="none" value=${form.login} required onInput=${(event) => setForm({ ...form, login: event.target.value })} /></label>
          <label>Designation<input value=${form.designation} placeholder="Tester, DevOps…" onInput=${(event) => setForm({ ...form, designation: event.target.value })} /></label>
          <label>Limit<span class="money-input"><span>$</span><input type="number" min="0" step="0.01" value=${form.limit}
            onInput=${(event) => setForm({ ...form, limit: event.target.value })} /></span></label>
          ${project.can_set_limit && html`
            <label>Role<select value=${form.role} onChange=${(event) => setForm({ ...form, role: event.target.value })}>
              <option value="member">Member</option><option value="manager">Project Manager</option></select></label>`}
          <button class="button" disabled=${busy}>Add member</button>
        </form>
        <p class="hint">Adding a new person gives you an invite link to send them. They choose their own password.</p>
        <${ErrorLine} error=${error} />`}
      ${invite && html`<${InviteLink} invite=${invite} onClose=${() => setInvite(null)} />`}
    <//>`;
}

function Repos({ project, reload }) {
  const [images] = useLoad(() => (project.can_manage_project ? get("/api/sandbox-images") : Promise.resolve([])), [project.id]);
  const [form, setForm] = useState({ name: "", image: "", client: false, agreed: false });
  const [connect, busy, error] = useAction(
    () => send("POST", `/api/projects/${project.id}/repos`,
      { full_name: form.name.trim(), sandbox_image: form.image || (images || [])[0] || "", is_client: form.client, client_agreed: form.agreed }),
    () => { setForm({ name: "", image: "", client: false, agreed: false }); reload(); });
  const [act, acting, actError] = useAction(async (work) => work(), reload);
  return html`
    <${Card} title="Repositories">
      ${project.repos.length === 0 ? html`<${Empty}>No repo is connected yet.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Repository</th><th>Sandbox image</th><th>Client code</th><th></th></tr></thead>
          <tbody>${project.repos.map((r) => html`
            <tr>
              <td class="title">${r.full_name}</td>
              <td class="mono">${r.sandbox_image}</td>
              <td>${r.is_client ? html`<${Badge} tone="soft">Client agreed<//> <span class="hint">confirmed by ${r.consent_by}, ${when(r.consent_at)}</span>` : "No"}</td>
              <td><div class="row-actions">${project.can_manage_project && html`<button class="link danger" disabled=${acting} onClick=${() => act(() => send("DELETE", `/api/repos/${r.id}`))}>Disconnect</button>`}</div></td>
            </tr>`)}</tbody>
        </table></div>`}
      <${ErrorLine} error=${actError} />
      ${project.can_manage_project && html`
        <form class="inline-add" onSubmit=${(event) => { event.preventDefault(); connect(); }}>
          <label>Repository on GitHub<input value=${form.name} required placeholder="owner/name" onInput=${(event) => setForm({ ...form, name: event.target.value })} /></label>
          <label>Sandbox image
            <select value=${form.image || (images || [])[0] || ""} onChange=${(event) => setForm({ ...form, image: event.target.value })}>
              ${(images || []).map((image) => html`<option value=${image}>${image}</option>`)}
            </select>
          </label>
          <label class="check"><input type="checkbox" checked=${form.client} onChange=${(event) => setForm({ ...form, client: event.target.checked, agreed: false })} /> Client's code</label>
          <button class="button" disabled=${busy}>Connect repo</button>
        </form>
        ${form.client && html`
          <label class="check consent"><input type="checkbox" checked=${form.agreed} onChange=${(event) => setForm({ ...form, agreed: event.target.checked })} />
            I confirm the client has agreed to this code being processed by the model provider. My name and the time are recorded.</label>`}
        <p class="hint">The stagix GitHub App must be installed on the repo, and the repo needs a sandbox image with its dependencies built on this machine.</p>
        <${ErrorLine} error=${error} />`}
    <//>`;
}

function ProjectList({ project, reload }) {
  const [act, busy, error] = useAction(async (work) => work(), reload);
  return html`
    <${Card} title="Models and tools on this project">
      <div class="switches">
        ${project.access.map((entry) => {
          const above = entry.blocked_by === "org" || entry.blocked_by === "bu";
          return html`
            <div class="switch-row">
              <div><div class="switch-name">${KIND[entry.kind]}: ${entry.item}</div>
                <div class="hint">${above ? WHY_CLOSED[entry.blocked_by] : entry.blocked_by ? "Off for this project" : entry.about || "Open to every member, unless switched off for them"}</div></div>
              ${project.can_manage_project
                ? html`<${Toggle} on=${!entry.blocked_by} disabled=${above || busy} label=${`Allow ${entry.item} on this project`}
                    onChange=${(on) => act(() => restrict("project", project.id, entry, !on))} />`
                : html`<${Badge} tone=${entry.blocked_by ? "idle" : "succeeded"}>${entry.blocked_by ? "Off" : "On"}<//>`}
            </div>`;
        })}
      </div>
      <${ErrorLine} error=${error} />
    <//>`;
}

export function ProjectPage({ id }) {
  const [project, reload, error] = useLoad(() => get(`/api/projects/${id}`), [id]);
  if (error) return html`<a class="back" href="#/projects">← All projects</a><${Card}><${ErrorLine} error=${error} /><//>`;
  if (!project) return html`<${Empty}>Loading…<//>`;
  return html`
    <a class="back" href="#/projects">← All projects</a>
    <div class="page-head">
      <h1>${project.name}</h1>
      <span class="muted">${project.bu_name}</span>
      ${project.my_role && html`<${Badge} tone="soft">${project.my_role === "manager" ? "Project Manager" : "Member"}<//>`}
    </div>
    <${Card} title="Project money">
      <${Meter} used=${project.used_usd} limit=${project.limit_usd} period=${project.limit_period} />
      <p class="hint">
        ${project.limit_period === "fixed" ? "A fixed total for the life of the project; it does not refill." : "Refills on the first of each month."}
        ${" "}${project.can_set_limit && html`<${EditAmount} value=${project.limit_usd} label="Change the limit"
          onSave=${async (amount) => { await send("PATCH", `/api/projects/${project.id}`, { limit_usd: amount }); reload(); }} />`}
        ${project.can_manage_project && html`<${AskForMore} target="project" targetId=${project.id} what="this project" onDone=${reload} />`}
      </p>
    <//>
    ${project.mine && html`<${MyPlace} project=${project} reload=${reload} />`}
    ${project.members && html`<${Members} project=${project} reload=${reload} />`}
    <${Repos} project=${project} reload=${reload} />
    <${ProjectList} project=${project} reload=${reload} />`;
}

// ---- Spend ---------------------------------------------------------------------------------

export function SpendPage() {
  const now = new Date();
  const [month, setMonth] = useState(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`);
  const [spend, , error] = useLoad(() => get(`/api/spend?month=${month}`), [month]);
  const table = (title, groups, first) => html`
    <${Card} title=${title}>
      ${groups.length === 0 ? html`<${Empty}>Nothing in this month.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>${first}</th><th class="num">Tasks</th><th class="num">Pull requests</th><th class="num">Cost</th><th class="num">Per task</th></tr></thead>
          <tbody>${groups.map((g) => html`
            <tr><td class="title">${g.label}${g.sub && html`<span class="muted"> · ${g.sub}</span>`}</td><td class="num">${count(g.tasks)}</td>
              <td class="num">${count(g.prs)}</td><td class="num">${money(g.cost, { exact: true })}</td>
              <td class="num">${g.tasks ? money(g.cost / g.tasks) : "–"}</td></tr>`)}</tbody>
        </table></div>`}
    <//>`;
  const rows = spend?.rows || [];
  const people = groupBy(rows.map((r) => ({ ...r, key: r.login })), "key", "login");
  const projects = groupBy(rows, "project_id", "project").map((g) => ({ ...g, sub: g.rows[0].bu }));
  return html`
    <div class="page-head">
      <h1>Spend</h1>
      <div class="page-actions"><label class="inline">Month
        <input type="month" value=${month} onInput=${(event) => event.target.value && setMonth(event.target.value)} /></label></div>
    </div>
    <${ErrorLine} error=${error} />
    ${!spend ? html`<${Empty}>Loading…<//>` : html`
      <${Card} class="stats">
        <${Stat} hero label="Total for the month" value=${money(sum(rows, "cost_usd"), { exact: true })}
          hint=${spend.organisation_limit_usd !== null && html`<${Meter} used=${sum(rows, "cost_usd")} limit=${spend.organisation_limit_usd} period="monthly" />`} />
        <${Stat} label="Tasks run" value=${count(sum(rows, "tasks"))} />
        <${Stat} label="Pull requests opened" value=${count(sum(rows, "pull_requests"))} />
        <${Stat} label="People who ran tasks" value=${count(people.length)} />
      <//>
      <${Card} title="Spend by day"><${DayColumns} days=${spend.days} month=${spend.month} /><//>
      ${table("By business unit", groupBy(rows, "bu_id", "bu"), "Business unit")}
      ${table("By project", projects, "Project")}
      ${table("By person", people, "Person")}
      <p class="hint">You see the levels you are responsible for. Costs are estimates from token counts; the provider's invoice is the final figure.</p>`}`;
}

// ---- Requests --------------------------------------------------------------------------------

const SENT_TO = { project: "the Project Manager", bu: "the head of the business unit", org: "an organisation admin" };
function requestText(r) {
  if (r.kind === "budget") {
    const what = r.target === "membership" ? `on their limit for ${r.where}` : r.target === "project" ? `for the project ${r.where}` : `for the business unit ${r.where}`;
    return `${money(r.amount_usd, { exact: true })} more ${what}`;
  }
  return `the ${r.kind} ${r.item} on ${r.where}`;
}

export function RequestsPage() {
  const [requests, reload] = useLoad(() => get("/api/requests"), []);
  const [decide, busy, error] = useAction(
    (request, approve, wholeProject = true) => send("POST", `/api/requests/${request.id}/decision`, { approve, for_whole_project: wholeProject }), reload);
  if (!requests) return html`<${Empty}>Loading…<//>`;
  const waiting = requests.filter((r) => r.can_decide);
  const mine = requests.filter((r) => r.mine);
  const decided = requests.filter((r) => !r.mine && !r.can_decide);
  const state = (r) => html`<${Badge} tone=${r.status === "approved" ? "succeeded" : r.status === "declined" ? "failed" : "running"}>${r.status === "open" ? "Waiting" : r.status === "approved" ? "Approved" : "Declined"}<//>`;
  return html`
    <div class="page-head"><h1>Requests</h1></div>
    <${Card} title="Waiting for you">
      ${waiting.length === 0 ? html`<${Empty}>Nothing is waiting for your decision.<//>` : html`
        <div class="request-list">${waiting.map((r) => html`
          <div class="request">
            <div><div class="switch-name">${r.requester} asks for ${requestText(r)}</div>
              <div class="hint">${when(r.created_at)}${r.note ? ` · “${r.note}”` : ""}</div></div>
            <div class="row-actions">
              ${r.kind !== "budget" && r.sent_to === "project" ? html`
                <button class="button small" disabled=${busy} onClick=${() => decide(r, true, true)}>Approve for the project</button>
                <button class="button small ghost" disabled=${busy} onClick=${() => decide(r, true, false)}>Only for ${r.requester}</button>`
                : html`<button class="button small" disabled=${busy} onClick=${() => decide(r, true)}>Approve</button>`}
              <button class="button small ghost" disabled=${busy} onClick=${() => decide(r, false)}>Decline</button>
            </div>
          </div>`)}</div>`}
      <${ErrorLine} error=${error} />
    <//>
    <${Card} title="Your requests">
      ${mine.length === 0 ? html`<${Empty}>You have not asked for anything. You can ask for a higher limit, a model or a tool from a project's page.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Request</th><th>Sent to</th><th>Asked</th><th>Status</th></tr></thead>
          <tbody>${mine.map((r) => html`<tr><td class="title">${capital(requestText(r).replace("their limit", "your limit"))}</td><td>${SENT_TO[r.sent_to]}</td>
            <td>${when(r.created_at)}</td><td>${state(r)}${r.decided_by && html`<span class="hint"> by ${r.decided_by}</span>`}</td></tr>`)}</tbody>
        </table></div>`}
    <//>
    ${decided.length > 0 && html`
      <${Card} title="Decided by you">
        <div class="table-wrap"><table>
          <thead><tr><th>Request</th><th>From</th><th>Decided</th><th>Status</th></tr></thead>
          <tbody>${decided.map((r) => html`<tr><td class="title">${capital(requestText(r))}</td><td>${r.requester}</td><td>${when(r.decided_at)}</td><td>${state(r)}</td></tr>`)}</tbody>
        </table></div>
      <//>`}`;
}

// ---- Organisation: the admin's and the unit heads' side of the chain ---------------------------

// The one-time link a new person uses to choose their password. It is shown once, to whoever added them.
export function InviteLink({ invite, onClose }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(invite.invite_link); setCopied(true); } catch { /* select and copy by hand */ } };
  return html`
    <${Modal} title=${invite.is_reset ? `New password link for ${invite.login}` : `Invite link for ${invite.login}`} onClose=${onClose}>
      <p>${invite.is_reset ? "Send this link to them. It lets them choose a new password." : "Send this link to them. They open it, choose a password, and they are in."}
        ${" "}It works once and expires in a week. It is not shown again, but you can make a new one.</p>
      <input readonly value=${invite.invite_link} onFocus=${(event) => event.target.select()} aria-label="Invite link" />
      <div class="actions" style="margin-top:1rem">
        <button class="button" onClick=${copy}>${copied ? "Copied" : "Copy link"}</button>
        <button class="button ghost" onClick=${onClose}>Done</button>
      </div>
    <//>`;
}

// Makes a fresh link for someone who has not signed in yet, or (for admins) to reset a password.
function FreshLink({ login, label = "Invite link" }) {
  const [invite, setInvite] = useState(null);
  const [make, busy, error] = useAction(() => send("POST", `/api/accounts/${encodeURIComponent(login)}/invite`), setInvite);
  return html`<button class="link" disabled=${busy} onClick=${() => make()} title=${error ? error.message : ""}>${label}</button>
    ${invite && html`<${InviteLink} invite=${invite} onClose=${() => setInvite(null)} />`}`;
}

function People({ people, onAdd, onRemove, placeholder }) {
  const [login, setLogin] = useState("");
  const [invite, setInvite] = useState(null);
  const [act, busy, error] = useAction(async (work) => work());
  return html`
    <div class="chips">
      ${people.map((person) => html`<span class="chip">${person.login}
        ${person.pending && html`<span class="pending">not signed in yet</span><${FreshLink} login=${person.login} label="link" />`}
        ${onRemove && html`<button class="icon" aria-label=${`Remove ${person.login}`} disabled=${busy} onClick=${() => act(() => onRemove(person.login))}>×</button>`}</span>`)}
      <form class="chip-add" onSubmit=${(event) => { event.preventDefault(); act(async () => { const added = await onAdd(login.trim()); setLogin(""); if (added?.invite_link) setInvite(added); }); }}>
        <input value=${login} placeholder=${placeholder} required autocapitalize="none" onInput=${(event) => setLogin(event.target.value)} aria-label=${placeholder} />
        <button class="link" disabled=${busy}>Add</button>
      </form>
    </div>
    <${ErrorLine} error=${error} />
    ${invite && html`<${InviteLink} invite=${invite} onClose=${() => setInvite(null)} />`}`;
}

function Catalog({ entries, scope, scopeId, reload, note }) {
  const [act, busy, error] = useAction(async (work) => work(), reload);
  return html`
    <div class="switches">
      ${entries.map((entry) => html`
        <div class="switch-row">
          <div><div class="switch-name">${KIND[entry.kind]}: ${entry.item}</div>
            <div class="hint">${entry.off_above ? "Switched off for the whole organisation" : entry.about || note}</div></div>
          <${Toggle} on=${!entry.off && !entry.off_above} disabled=${busy || entry.off_above} label=${`Allow ${entry.item}`}
            onChange=${(on) => act(() => restrict(scope, scopeId, entry, !on))} />
        </div>`)}
    </div>
    <${ErrorLine} error=${error} />`;
}

function AdminSection({ reload: reloadAll }) {
  const [org, reloadOrg] = useLoad(() => get("/api/org"), []);
  const reload = () => { reloadOrg(); reloadAll(); };
  const [form, setForm] = useState({ name: "", limit: "0" });
  const [add, busy, error] = useAction(
    () => send("POST", "/api/business-units", { name: form.name, monthly_limit_usd: form.limit || "0" }),
    () => { setForm({ name: "", limit: "0" }); reload(); });
  if (!org) return html`<${Empty}>Loading…<//>`;
  return html`
    <${Card} title=${`${org.name}: the pot`}>
      <div class="grid-2">
        <div>
          <div class="label">Handed out to business units</div>
          <${Meter} used=${org.handed_out_usd} limit=${org.monthly_limit_usd} period="monthly" plain />
          <p class="hint">The organisation's limit: <${EditAmount} value=${org.monthly_limit_usd} label="Change"
            onSave=${async (amount) => { await send("PATCH", "/api/org", { monthly_limit_usd: amount }); reload(); }} /></p>
        </div>
        <div>
          <div class="label">Spent this month</div>
          <${Meter} used=${org.spent_this_month} limit=${org.monthly_limit_usd} period="monthly" />
        </div>
      </div>
    <//>
    <${Card} title="Business units">
      ${org.business_units.length === 0 ? html`<${Empty}>No business units yet. Create the first one below.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Unit</th><th>Monthly limit</th><th style="width:24%">Spent this month</th><th class="num">Projects</th><th>Heads</th></tr></thead>
          <tbody>${org.business_units.map((bu) => html`
            <tr>
              <td class="title">${bu.name}</td>
              <td><${EditAmount} value=${bu.monthly_limit_usd}
                onSave=${async (amount) => { await send("PATCH", `/api/business-units/${bu.id}`, { monthly_limit_usd: amount }); reload(); }} /></td>
              <td><${Meter} used=${bu.spent_this_month} limit=${bu.monthly_limit_usd} compact /></td>
              <td class="num">${bu.projects}</td>
              <td><${People} people=${bu.heads} placeholder="Sign-in name"
                onAdd=${async (login) => { const added = await send("PUT", `/api/business-units/${bu.id}/heads/${encodeURIComponent(login)}`); reload(); return added; }}
                onRemove=${async (login) => { await send("DELETE", `/api/business-units/${bu.id}/heads/${encodeURIComponent(login)}`); reload(); }} /></td>
            </tr>`)}</tbody>
        </table></div>`}
      <form class="inline-add" onSubmit=${(event) => { event.preventDefault(); add(); }}>
        <label>New business unit<input value=${form.name} required maxlength="200" onInput=${(event) => setForm({ ...form, name: event.target.value })} /></label>
        <label>Monthly limit<span class="money-input"><span>$</span><input type="number" min="0" step="0.01" value=${form.limit}
          onInput=${(event) => setForm({ ...form, limit: event.target.value })} /></span></label>
        <button class="button" disabled=${busy}>Create unit</button>
      </form>
      <${ErrorLine} error=${error} />
    <//>
    <div class="grid-2">
      <${Card} title="Organisation admins">
        <${People} people=${org.admins} placeholder="Sign-in name"
          onAdd=${async (login) => { const added = await send("PUT", `/api/org/admins/${encodeURIComponent(login)}`); reload(); return added; }}
          onRemove=${async (login) => { await send("DELETE", `/api/org/admins/${encodeURIComponent(login)}`); reload(); }} />
        <p class="hint">Adding a new person anywhere gives you an invite link to send them. They choose their own password.</p>
      <//>
      <${Card} title="Models and tools the organisation allows">
        <${Catalog} entries=${org.catalog} scope="org" scopeId=${org.id} reload=${reload} note="Available to every business unit" />
      <//>
    </div>`;
}

function UnitSection({ unit, reload }) {
  const [form, setForm] = useState({ name: "", period: "monthly", limit: "0", manager: "" });
  const [add, busy, error] = useAction(
    () => send("POST", `/api/business-units/${unit.id}/projects`,
      { name: form.name, limit_period: form.period, limit_usd: form.limit || "0", manager: form.manager.trim() }),
    (created) => { setForm({ name: "", period: "monthly", limit: "0", manager: "" }); if (created?.invite_link) setInvite(created); reload(); });
  const [invite, setInvite] = useState(null);
  return html`
    <${Card} title=${`Business unit: ${unit.name}`}>
      ${invite && html`<${InviteLink} invite=${invite} onClose=${() => setInvite(null)} />`}
      <div class="grid-2">
        <div>
          <div class="label">Handed out to monthly projects</div>
          <${Meter} used=${unit.handed_out_usd} limit=${unit.monthly_limit_usd} period="monthly" plain />
          ${unit.is_head && html`<p class="hint">Need a higher limit for the unit? <${AskForMore} target="bu" targetId=${unit.id} what=${unit.name} onDone=${reload} /></p>`}
        </div>
        <div>
          <div class="label">Spent this month</div>
          <${Meter} used=${unit.spent_this_month} limit=${unit.monthly_limit_usd} period="monthly" />
        </div>
      </div>
      <div class="label spaced">Projects</div>
      ${unit.projects.length === 0 ? html`<${Empty}>No projects in this unit yet.<//>` : html`
        <div class="table-wrap"><table>
          <thead><tr><th>Project</th><th>Limit</th><th style="width:30%">Used</th><th class="num">Members</th></tr></thead>
          <tbody>${unit.projects.map((p) => html`
            <tr>
              <td class="title"><a href=${`#/projects/${p.id}`}>${p.name}</a></td>
              <td>${unit.is_head
                ? html`<${EditAmount} value=${p.limit_usd} onSave=${async (amount) => { await send("PATCH", `/api/projects/${p.id}`, { limit_usd: amount }); reload(); }} />`
                : money(p.limit_usd, { exact: true })} <span class="hint">${periodWord(p.limit_period)}</span></td>
              <td><${Meter} used=${p.used_usd} limit=${p.limit_usd} compact /></td>
              <td class="num">${p.member_count}</td>
            </tr>`)}</tbody>
        </table></div>`}
      ${unit.is_head && html`
        <form class="inline-add" onSubmit=${(event) => { event.preventDefault(); add(); }}>
          <label>New project<input value=${form.name} required maxlength="200" onInput=${(event) => setForm({ ...form, name: event.target.value })} /></label>
          <label>Limit is<select value=${form.period} onChange=${(event) => setForm({ ...form, period: event.target.value })}>
            <option value="monthly">Monthly</option><option value="fixed">A fixed total</option></select></label>
          <label>Limit<span class="money-input"><span>$</span><input type="number" min="0" step="0.01" value=${form.limit}
            onInput=${(event) => setForm({ ...form, limit: event.target.value })} /></span></label>
          <label>Project Manager<input value=${form.manager} required autocapitalize="none" placeholder="Sign-in name" onInput=${(event) => setForm({ ...form, manager: event.target.value })} /></label>
          <button class="button" disabled=${busy}>Create project</button>
        </form>
        <${ErrorLine} error=${error} />
        <div class="label spaced">Models and tools this unit allows</div>
        <${Catalog} entries=${unit.catalog} scope="bu" scopeId=${unit.id} reload=${reload} note="Available to every project in this unit" />`}
    <//>`;
}

export function OrganisationPage({ me }) {
  const [units, reload] = useLoad(() => get("/api/business-units"), []);
  return html`
    <div class="page-head"><h1>Organisation</h1></div>
    ${me.is_org_admin && html`<${AdminSection} reload=${reload} />`}
    ${units === null ? html`<${Empty}>Loading…<//>` : units.filter((u) => u.is_head || !me.is_org_admin).map((unit) => html`<${UnitSection} unit=${unit} reload=${reload} key=${unit.id} />`)}
    ${units && me.is_org_admin && units.some((u) => !u.is_head) && html`
      <p class="hint">Projects are created by the head of each business unit. Add yourself as a head above to create projects in a unit.</p>`}`;
}
