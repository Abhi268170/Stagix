// Shared pieces for the stagix web UI: the API client, formatting, and small components.
//
// Everything that comes from a task or from another person (requests, model
// output, diffs, names) is untrusted. It is only ever passed to the template
// as a value, which inserts it as text, never as markup.
import { html, render, useState, useEffect, useLayoutEffect, useRef, useMemo, useCallback } from "/static/vendor/htm-preact.js";

export { html, render, useState, useEffect, useRef, useMemo, useCallback };

// The width of an element in pixels, kept up to date as the layout changes.
export function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    if (!ref.current) return undefined;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

export class SignedOut extends Error {}

export async function api(path, options = {}) {
  const init = { ...options };
  if (init.json !== undefined) {
    init.body = JSON.stringify(init.json);
    init.headers = { "content-type": "application/json", ...init.headers };
    delete init.json;
  }
  const response = await fetch(path, init);
  if (response.status === 401) throw new SignedOut();
  if (!response.ok) {
    let message = `Something went wrong (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = `Check what you entered: ${body.detail[0].msg}.`;
    } catch { /* keep the default message */ }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return response;
}
export const get = async (path) => (await api(path)).json();
export const send = async (method, path, json) => (await api(path, { method, json })).json();

// Loads data when the component appears and whenever `deps` change. Returns [data, reload, error].
export function useLoad(loader, deps = [], refreshMs = 0) {
  const [state, setState] = useState({ data: null, error: null });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((n) => n + 1), []);
  useEffect(() => {
    let alive = true;
    loader().then(
      (data) => alive && setState({ data, error: null }),
      (error) => {
        if (error instanceof SignedOut) window.dispatchEvent(new Event("stagix:signed-out"));
        else if (alive) setState((old) => ({ data: old.data, error }));
      });
    return () => { alive = false; };
  }, [...deps, tick]);
  useEffect(() => {
    if (!refreshMs) return undefined;
    const timer = setInterval(reload, refreshMs);
    return () => clearInterval(timer);
  }, [refreshMs]);
  return [state.data, reload, state.error];
}

// ---- Formatting -------------------------------------------------------------

export function money(value, { exact = false } = {}) {
  const amount = Number(value || 0);
  if (exact) return `$${amount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  if (amount === 0) return "$0";
  if (amount < 0.01) return "< $0.01";
  if (amount >= 10000) return `$${(amount / 1000).toFixed(1)}K`;
  return `$${amount.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
export const count = (value) => Number(value || 0).toLocaleString();
export const when = (iso) => (iso ? new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "–");
export function duration(task) {
  if (!task.started_at) return "–";
  const end = task.finished_at ? new Date(task.finished_at) : new Date();
  const seconds = Math.max(0, Math.round((end - new Date(task.started_at)) / 1000));
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}
export const periodWord = (period) => (period === "fixed" ? "in total" : "a month");

export const STATUS = {
  queued: "Queued", running: "Running", succeeded: "Finished", failed: "Failed",
  limit_exceeded: "Stopped at a limit", cancelled: "Cancelled",
};
export const isActive = (task) => task.status === "queued" || task.status === "running";
export function statusText(task) {
  if (task.status === "succeeded" && task.can_view_content && !task.pr_url) return "Finished, no changes";
  return STATUS[task.status] || task.status;
}

// ---- Components -------------------------------------------------------------

export const Card = ({ title, action, children, class: extra = "" }) => html`
  <section class=${`card ${extra}`}>
    ${(title || action) && html`<header class="card-head"><h2>${title}</h2>${action}</header>`}
    ${children}
  </section>`;

export const Badge = ({ tone = "idle", children }) => html`<span class=${`badge ${tone}`}>${children}</span>`;
export const StatusBadge = ({ task }) => html`<${Badge} tone=${task.status}>${statusText(task)}<//>`;

export const Stat = ({ label, value, hint, hero = false }) => html`
  <div class=${`stat ${hero ? "hero" : ""}`}>
    <div class="stat-label">${label}</div>
    <div class="stat-value">${value}</div>
    ${hint && html`<div class="stat-hint">${hint}</div>`}
  </div>`;

// How much of a limit is used. The fill changes with severity and the words say the same thing,
// so the state never depends on colour alone.
// `plain` is for amounts that are handed out, not spent: giving all of a limit away is not a problem.
export function Meter({ used, limit, period, compact = false, plain = false }) {
  const usedNumber = Number(used || 0);
  const limitNumber = Number(limit || 0);
  const share = limitNumber > 0 ? usedNumber / limitNumber : usedNumber > 0 ? 1 : 0;
  const level = plain ? "ok" : share >= 1 ? "full" : share >= 0.8 ? "high" : "ok";
  const note = limitNumber === 0 ? "No limit set yet" : level === "full" ? "Limit reached" : level === "high" ? "Nearly used" : null;
  return html`
    <div class=${`meter ${level}`}>
      <div class="meter-track" role="img" aria-label=${`${money(used)} of ${money(limit)} used`}>
        <div class="meter-fill" style=${`width:${Math.min(100, Math.round(share * 100))}%`}></div>
      </div>
      <div class="meter-text">
        <span><strong>${money(used)}</strong> of ${money(limit)}${period && !compact ? ` ${periodWord(period)}` : ""}</span>
        ${note && html`<span class="meter-note">${note}</span>`}
      </div>
    </div>`;
}

export const Empty = ({ children }) => html`<p class="empty">${children}</p>`;
export const ErrorLine = ({ error }) => (error ? html`<p class="error" role="alert">${error.message || String(error)}</p>` : null);

export function Modal({ title, onClose, children }) {
  useEffect(() => {
    const onKey = (event) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return html`
    <div class="overlay" onClick=${(event) => event.target === event.currentTarget && onClose()}>
      <div class="modal" role="dialog" aria-modal="true" aria-label=${title}>
        <header class="card-head"><h2>${title}</h2><button class="icon" onClick=${onClose} aria-label="Close">×</button></header>
        ${children}
      </div>
    </div>`;
}

// A form that runs an action, shows its error in place, and reports success.
export function useAction(action, onDone) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const run = async (...args) => {
    setBusy(true);
    setError(null);
    try {
      const result = await action(...args);
      onDone && onDone(result);
      return result;
    } catch (failure) {
      if (failure instanceof SignedOut) window.dispatchEvent(new Event("stagix:signed-out"));
      else setError(failure);
      return undefined;
    } finally {
      setBusy(false);
    }
  };
  return [run, busy, error];
}

// An amount that can be edited in place: shows the number, and a small form on "Change".
export function EditAmount({ value, onSave, label = "Change" }) {
  const [editing, setEditing] = useState(false);
  const [amount, setAmount] = useState(String(Number(value)));
  const [save, busy, error] = useAction(async () => onSave(amount), () => setEditing(false));
  if (!editing) {
    return html`<span class="inline-edit">${money(value, { exact: true })}
      <button class="link" onClick=${() => { setAmount(String(Number(value))); setEditing(true); }}>${label}</button></span>`;
  }
  return html`
    <form class="inline-form" onSubmit=${(event) => { event.preventDefault(); save(); }}>
      <span class="money-input"><span>$</span><input type="number" min="0" step="0.01" value=${amount} required
        onInput=${(event) => setAmount(event.target.value)} aria-label="Amount in dollars" /></span>
      <button class="button small" disabled=${busy}>Save</button>
      <button type="button" class="link" onClick=${() => setEditing(false)}>Cancel</button>
      <${ErrorLine} error=${error} />
    </form>`;
}

export function Toggle({ on, disabled, onChange, label }) {
  return html`
    <button type="button" role="switch" aria-checked=${on ? "true" : "false"} aria-label=${label}
      class=${`toggle ${on ? "on" : ""}`} disabled=${disabled} onClick=${() => onChange(!on)}><span></span></button>`;
}

export const go = (hash) => { location.hash = hash; };
