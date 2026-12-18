// The page shell: sign-in state, the top navigation, and which page to show.
import { html, render, useState, useEffect, api, get, send, useAction, SignedOut, Card, ErrorLine, Modal } from "/static/js/lib.js";
import { TasksPage, TaskPage } from "/static/js/pages-tasks.js";
import { SetupPage, OverviewPage, ProjectsPage, ProjectPage, SpendPage, RequestsPage, OrganisationPage } from "/static/js/pages-org.js";

function useHash() {
  const [hash, setHash] = useState(location.hash || "#/");
  useEffect(() => {
    const onChange = () => { setHash(location.hash || "#/"); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return hash;
}

const Logo = () => html`
  <a class="brand" href="#/">
    <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18"><path d="M5 5h14v5H10v4h9v5H5v-5h9v-4H5z" fill="currentColor"/></svg></span>
    stagix
  </a>`;

const passwordHint = "At least 10 characters.";

function SignIn({ onDone }) {
  const [state, setState] = useState(null);
  const [form, setForm] = useState({ username: "", name: "", password: "" });
  useEffect(() => { fetch("/auth/state").then((r) => r.json()).then(setState, () => setState({ has_accounts: true })); }, []);
  const first = state && !state.has_accounts;
  const [submit, busy, error] = useAction(
    () => (first
      ? send("POST", "/auth/first-account", { username: form.username, name: form.name || null, password: form.password })
      : send("POST", "/auth/sign-in", { username: form.username, password: form.password })), onDone);
  const set = (key) => (event) => setForm({ ...form, [key]: event.target.value });
  return html`
    <div class="topbar"><${Logo} /></div>
    <main>
      <${Card} class="narrow" title=${first ? "Create the first account" : "Sign in to stagix"}>
        <p class="muted">${first
          ? "Nobody has an account yet. The first account sets up the organisation and becomes its admin. Everyone after that joins by invite."
          : "Hand a task to a coding agent and get a draft pull request back, inside the limits your organisation has set."}</p>
        ${state && html`
          <form class="stack" onSubmit=${(event) => { event.preventDefault(); submit(); }}>
            <label>Sign-in name<input value=${form.username} required autocomplete="username" autocapitalize="none" onInput=${set("username")} /></label>
            ${first && html`<label>Your name <span class="hint">optional</span><input value=${form.name} autocomplete="name" onInput=${set("name")} /></label>`}
            <label>Password ${first && html`<span class="hint">${passwordHint}</span>`}
              <input type="password" value=${form.password} required minlength=${first ? 10 : 1}
                autocomplete=${first ? "new-password" : "current-password"} onInput=${set("password")} /></label>
            <div class="actions"><button class="button" disabled=${busy}>${first ? "Create account" : "Sign in"}</button></div>
            <${ErrorLine} error=${error} />
            ${!first && html`<p class="hint">No account? You need an invite link from an admin or a Project Manager. Forgot your password? An admin can send you a new link.</p>`}
          </form>`}
      <//>
    </main>`;
}

function InvitePage({ token, onDone }) {
  const [info, setInfo] = useState(undefined);
  const [form, setForm] = useState({ name: "", password: "" });
  useEffect(() => { get(`/auth/invite/${encodeURIComponent(token)}`).then(setInfo, () => setInfo(null)); }, [token]);
  const [accept, busy, error] = useAction(
    () => send("POST", "/auth/invite", { token, password: form.password, name: form.name || null }), onDone);
  return html`
    <div class="topbar"><${Logo} /></div>
    <main>
      ${info === undefined ? html`<p class="empty">Loading…</p>` : info === null ? html`
        <${Card} class="narrow" title="This link is not valid any more">
          <p>Invite links work once and expire after a week. Ask the person who invited you for a new one.</p>
          <a class="button ghost" href="#/">Go to sign-in</a>
        <//>` : html`
        <${Card} class="narrow" title=${info.is_reset ? "Choose a new password" : "Welcome to stagix"}>
          <p class="muted">${info.is_reset ? "This sets a new password for" : `${info.invited_by || "Someone"} invited you. Your sign-in name is`} <strong>${info.login}</strong>.</p>
          <form class="stack" onSubmit=${(event) => { event.preventDefault(); accept(); }}>
            ${!info.is_reset && html`<label>Your name <span class="hint">optional</span>
              <input value=${form.name} autocomplete="name" onInput=${(event) => setForm({ ...form, name: event.target.value })} /></label>`}
            <label>Password <span class="hint">${passwordHint}</span>
              <input type="password" value=${form.password} required minlength="10" autocomplete="new-password"
                onInput=${(event) => setForm({ ...form, password: event.target.value })} /></label>
            <div class="actions"><button class="button" disabled=${busy}>${info.is_reset ? "Save password" : "Create my account"}</button></div>
            <${ErrorLine} error=${error} />
          </form>
        <//>`}
    </main>`;
}

function ChangePassword({ onClose }) {
  const [form, setForm] = useState({ current: "", new: "" });
  const [done, setDone] = useState(false);
  const [save, busy, error] = useAction(() => api("/auth/password", { method: "POST", json: form }), () => setDone(true));
  return html`
    <${Modal} title="Change your password" onClose=${onClose}>
      ${done ? html`<p>Your password is changed.</p><button class="button" onClick=${onClose}>Close</button>` : html`
        <form class="stack" onSubmit=${(event) => { event.preventDefault(); save(); }}>
          <label>Current password<input type="password" required autocomplete="current-password" value=${form.current}
            onInput=${(event) => setForm({ ...form, current: event.target.value })} /></label>
          <label>New password <span class="hint">${passwordHint}</span><input type="password" required minlength="10" autocomplete="new-password"
            value=${form.new} onInput=${(event) => setForm({ ...form, new: event.target.value })} /></label>
          <div class="actions"><button class="button" disabled=${busy}>Save</button><${ErrorLine} error=${error} /></div>
        </form>`}
    <//>`;
}

function App() {
  const hash = useHash();
  const [me, setMe] = useState(undefined);   // undefined: loading, null: signed out
  const [waiting, setWaiting] = useState(0);
  const [changing, setChanging] = useState(false);
  const loadMe = () => get("/api/me").then(setMe, (error) => setMe(error instanceof SignedOut ? null : undefined));

  useEffect(() => {
    loadMe();
    const signedOut = () => setMe(null);
    window.addEventListener("stagix:signed-out", signedOut);
    return () => window.removeEventListener("stagix:signed-out", signedOut);
  }, []);
  useEffect(() => {
    if (!me || !me.organisation) return undefined;
    const check = () => get("/api/requests").then((requests) => setWaiting(requests.filter((r) => r.can_decide).length), () => {});
    check();
    const timer = setInterval(check, 30000);
    return () => clearInterval(timer);
  }, [me, hash]);

  const entered = () => { location.hash = "#/"; loadMe(); };
  const invite = hash.match(/^#\/invite\/([A-Za-z0-9_-]{20,})$/);
  if (invite) return html`<${InvitePage} token=${invite[1]} onDone=${entered} />`;
  if (me === undefined) return html`<div class="topbar"><${Logo} /></div><main><p class="empty">Loading…</p></main>`;
  if (me === null) return html`<${SignIn} onDone=${entered} />`;

  const signOut = async () => { await fetch("/auth/logout", { method: "POST" }); location.hash = "#/"; setMe(null); };
  const account = html`
    <div class="account">
      <span title=${me.login}>${me.name || me.login}</span>
      <button class="link" onClick=${() => setChanging(true)}>Password</button>
      <button class="link" onClick=${signOut}>Sign out</button>
      ${changing && html`<${ChangePassword} onClose=${() => setChanging(false)} />`}
    </div>`;

  if (!me.organisation) {
    return html`<div class="topbar"><${Logo} />${account}</div><main><${SetupPage} onDone=${loadMe} /></main>`;
  }

  const manages = me.is_org_admin || me.bu_head_of.length > 0;
  const tabs = [
    ["#/", "Overview"], ["#/tasks", "Tasks"], ["#/projects", "Projects"], ["#/spend", "Spend"], ["#/requests", "Requests"],
    ...(manages ? [["#/organisation", "Organisation"]] : []),
  ];
  const section = hash.startsWith("#/tasks") ? "#/tasks" : hash.startsWith("#/projects") ? "#/projects" : hash;
  const task = hash.match(/^#\/tasks\/([0-9a-f-]{36})$/);
  const project = hash.match(/^#\/projects\/([0-9a-f-]{36})$/);

  let page;
  if (task) page = html`<${TaskPage} id=${task[1]} key=${task[1]} />`;
  else if (project) page = html`<${ProjectPage} id=${project[1]} key=${project[1]} />`;
  else if (hash === "#/tasks") page = html`<${TasksPage} me=${me} />`;
  else if (hash === "#/projects") page = html`<${ProjectsPage} />`;
  else if (hash === "#/spend") page = html`<${SpendPage} />`;
  else if (hash === "#/requests") page = html`<${RequestsPage} />`;
  else if (hash === "#/organisation" && manages) page = html`<${OrganisationPage} me=${me} />`;
  else page = html`<${OverviewPage} me=${me} />`;

  return html`
    <div class="topbar">
      <${Logo} />
      <nav class="tabs" aria-label="Sections">
        ${tabs.map(([href, label]) => html`
          <a href=${href} class=${section === href ? "on" : ""} aria-current=${section === href ? "page" : null}>${label}
            ${href === "#/requests" && waiting > 0 && html`<span class="dot" aria-label=${`${waiting} waiting`}>${waiting}</span>`}</a>`)}
      </nav>
      ${account}
    </div>
    <main>${page}</main>`;
}

render(html`<${App} />`, document.getElementById("app"));
