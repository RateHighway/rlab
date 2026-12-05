'use strict';
// Fleet Outlook: RLAB-PAGE-0.5 reference page for saved page settings (capability
// com.ratehighway.rlab.page-settings 1.0.0). Synthetic data only.
//
// Opened directly, as a captured preview or as a sample, it runs visit-only: the controls work and
// nothing is saved anywhere. In a host session that supports saved settings it loads the viewer's
// view ONCE before the first settings-dependent render or query, then autosaves through the SDK.
// The settings declaration ships beside this file (assets/page-settings.json, the same bytes as
// rlab-page.json pageSettings). Values stay in memory: never in storage, the URL or the console.
const pageId = 'com.example.fleet-outlook';
const pageVersion = '1.0.0';
const S = window.RlabPageSettings;

const $ = id => document.getElementById(id);
const statusNode = $('settings-status');
const retryButton = $('settings-retry');
const form = $('settings');
const summary = $('outlook-summary');
const table = $('outlook');
const leaveDialog = $('leave-dialog');

// Counters only, for verification. Never a setting value.
const stats = { queries: 0, queriesBeforeLoad: 0, firstQueryAfterLoad: null, renders: 0 };
window.__fleetOutlookStats = stats;

let settings = null; let bridge = null; let loaded = false; let renderers = [];
let declaration = null; let declarationSha256 = null;

// ---------- synthetic data "query" (the settings-dependent request) ----------
const CLASSES = ['Economy', 'Compact', 'Midsize', 'SUV'];
const LOCATIONS = ['Sample Airport', 'Sample Downtown', 'Sample North'];
function query(values) {
  stats.queries++;
  if (!loaded) stats.queriesBeforeLoad++;
  if (stats.firstQueryAfterLoad === null) stats.firstQueryAfterLoad = loaded;
  const groups = values.groupBy === 'location' ? LOCATIONS : CLASSES;
  return groups.map((name, i) => {
    const fleet = 40 + i * 7;
    const onRent = Math.min(fleet, Math.round(fleet * (0.55 + (values.daysAhead % 10) / 50 + i / 40)));
    const inShop = 2 + (i % 3);
    return { name, onRent, available: Math.max(0, fleet - onRent - inShop), inShop, utilization: Math.round(onRent / fleet * 1000) / 10 };
  });
}
const LABELS = { onRent: 'On rent', available: 'Available', inShop: 'In shop', utilization: 'Utilization (%)' };
function renderData(values) {
  stats.renders++;
  const rows = query(values);
  const cols = values.columns;
  table.replaceChildren();
  const cap = document.createElement('caption'); cap.className = 'visually-hidden'; cap.textContent = 'Sample outlook';
  const head = document.createElement('tr');
  for (const t of [values.groupBy === 'location' ? 'Location' : 'Vehicle class', ...cols.map(c => LABELS[c])]) { const th = document.createElement('th'); th.scope = 'col'; th.textContent = t; head.appendChild(th); }
  table.append(cap, head);
  for (const r of rows) { const tr = document.createElement('tr'); for (const v of [r.name, ...cols.map(c => r[c])]) { const td = document.createElement('td'); td.textContent = String(v); tr.appendChild(td); } table.appendChild(tr); }
  if (values.showTotals && cols.length) {
    const tr = document.createElement('tr'); const th = document.createElement('th'); th.scope = 'row'; th.textContent = 'Total'; tr.appendChild(th);
    for (const c of cols) { const td = document.createElement('td'); td.textContent = c === 'utilization' ? '—' : String(rows.reduce((n, r) => n + r[c], 0)); tr.appendChild(td); }
    table.appendChild(tr);
  }
  const below = rows.filter(r => r.utilization < values.utilizationTarget).length;
  summary.textContent = `Next ${values.daysAhead} days. ${below} of ${rows.length} groups are below the ${values.utilizationTarget}% target.`;
}

// ---------- view ----------
function onView(v) {
  const enabled = v.state === 'ready' || v.state === 'visit-only';
  for (const r of renderers) r(v.values, enabled);
  $('days-ahead-value').textContent = String(v.values.daysAhead);
  for (const node of document.querySelectorAll('[data-origin-for]')) {
    const k = node.dataset.originFor;
    node.textContent = v.state === 'visit-only' ? 'For this visit' : v.personalKeys.includes(k) ? 'Your choice' : 'Publisher default';
  }
  for (const b of document.querySelectorAll('[data-default-for]')) b.disabled = !enabled || (v.state === 'ready' && !v.personalKeys.includes(b.dataset.defaultFor));
  $('use-defaults').disabled = !enabled;
  for (const box of document.querySelectorAll('[data-conflict-for]')) renderConflict(box, v.conflicts.includes(box.dataset.conflictFor));
  // The data waits for the loaded view: no settings-dependent query before it.
  if (enabled && loaded) renderData(v.values);
  else if (!enabled) { table.replaceChildren(); summary.textContent = ''; }
}
function renderConflict(box, open) {
  if (!open) { box.hidden = true; box.replaceChildren(); return; }
  if (!box.hidden) return;
  const key = box.dataset.conflictFor;
  const p = document.createElement('p'); p.textContent = key === '*' ? 'Your settings were changed somewhere else before they could be reset.' : S.COPY.conflict;
  const actions = document.createElement('div'); actions.className = 'actions';
  const saved = document.createElement('button'); saved.type = 'button'; saved.textContent = S.COPY.useSaved;
  const mine = document.createElement('button'); mine.type = 'button'; mine.textContent = S.COPY.keepMine;
  saved.addEventListener('click', () => { settings.resolveConflict(key, 'saved'); focusField(key); });
  mine.addEventListener('click', () => { settings.resolveConflict(key, 'keep'); focusField(key); });
  actions.append(saved, mine); box.replaceChildren(p, actions); box.hidden = false;
}
function focusField(key) { const f = form.querySelector(`[data-key="${key}"] input, [data-key="${key}"] select`) || $('use-defaults'); if (f) f.focus(); }
function onStatus(s) {
  // Announced through role=status without moving focus.
  statusNode.textContent = s.state === 'loaded' ? '' : s.text;
  retryButton.hidden = !s.retry;
  if (s.state === 'visit-only' || s.state === 'loaded') { loaded = true; }
}

function bindAll() {
  renderers = [
    S.bindControl(settings, 'daysAhead', $('days-ahead'), { kind: 'range' }),
    S.bindControl(settings, 'groupBy', $('group-by'), { kind: 'radio-group' }),
    S.bindControl(settings, 'showTotals', $('show-totals'), { kind: 'checkbox' }),
    S.bindControl(settings, 'utilizationTarget', $('utilization-target'), { kind: 'number' }),
    S.bindControl(settings, 'columns', $('columns'), { kind: 'checkbox-group' })
  ];
}
for (const b of document.querySelectorAll('[data-default-for]')) b.addEventListener('click', () => settings && settings.useDefault(b.dataset.defaultFor));
$('use-defaults').addEventListener('click', () => settings && settings.useDefaults());
retryButton.addEventListener('click', () => settings && settings.retry());
form.addEventListener('submit', e => e.preventDefault());

function startSettings(send) {
  if (settings) settings.dispose();
  loaded = false;
  settings = S.createSettings({ declaration, declarationSha256, send, onView, onStatus });
  bindAll();
  settings.start(); // the SDK renders the first view through onView once it is loaded
  return settings.ready();
}

// ---------- flush on blur and in-app navigation, with a wait or leave choice ----------
window.addEventListener('blur', () => settings && settings.flushNow());
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && settings) settings.flushNow(); });
window.addEventListener('beforeunload', e => { if (settings && settings.hasUnsaved()) { settings.flushNow(); e.preventDefault(); e.returnValue = ''; } });
async function leaveGuard() {
  if (!settings || !settings.hasUnsaved()) return true;
  if (await settings.whenSaved(3000)) return true;
  return new Promise(resolve => {
    const done = go => { leaveDialog.close(); $('leave-wait').onclick = null; $('leave-go').onclick = null; resolve(go); };
    $('leave-wait').onclick = async () => { $('leave-wait').disabled = true; const ok = await settings.whenSaved(5000); $('leave-wait').disabled = false; if (ok) done(true); };
    $('leave-go').onclick = () => done(true);
    leaveDialog.addEventListener('cancel', () => done(false), { once: true });
    leaveDialog.showModal(); $('leave-wait').focus();
  });
}
$('open-detail').addEventListener('click', async e => {
  e.preventDefault();
  if (await leaveGuard()) { if (settings) settings.dispose(); summary.textContent = 'Fleet detail view (sample). Reopen Fleet Outlook to continue.'; form.hidden = true; }
});

// ---------- host session ----------
function onSession(p) {
  const keys = Object.keys(p || {});
  if (!p || !keys.every(k => ['grantedPermissions', 'contextVersion', 'context', 'services', 'theme', 'auth'].includes(k)) ||
      !Array.isArray(p.grantedPermissions) || !p.grantedPermissions.includes('context.read') || !Number.isSafeInteger(p.contextVersion) ||
      !p.context || typeof p.context.environment !== 'string') return null;
  return { contextVersion: p.contextVersion };
}

function connect() {
  return Promise.all([
    fetch('assets/page-settings.json', { credentials: 'omit', cache: 'no-store' }).then(r => r.json()),
    fetch('/__rlab/host-config.json', { credentials: 'omit', cache: 'no-store', redirect: 'error' }).then(r => (r.ok ? r.json() : null)).catch(() => null)
  ]).then(async ([decl, config]) => {
    declaration = decl; declarationSha256 = await S.digest(decl);
    const validConfig = config && Array.isArray(config.allowedHostOrigins) && config.pageId === pageId && config.pageVersion === pageVersion &&
      config.allowedHostOrigins.length > 0 && config.allowedHostOrigins.every(o => { try { const u = new URL(o); return u.protocol === 'https:' && u.origin === o && o !== location.origin; } catch (_) { return false; } });
    // Top-level previews are explicitly visit-only. A required page in a host frame must
    // reopen the handshake if its trusted host configuration could not be loaded.
    if (!validConfig) {
      if (window.self !== window.top && decl.required) {
        form.querySelectorAll('input,button').forEach(i => { i.disabled = true; });
        statusNode.textContent = S.COPY.loadFailed;
        retryButton.hidden = false;
        retryButton.addEventListener('click', () => { retryButton.hidden = true; connect(); }, { once: true });
      } else startSettings(null);
      return;
    }
    statusNode.textContent = 'Connecting to the host…';
    form.querySelectorAll('input,button').forEach(i => { i.disabled = true; });
    bridge = S.createHostBridge({
      pageId, pageVersion, allowedHostOrigins: config.allowedHostOrigins,
      onSession: p => { const ok = onSession(p); if (ok) setTimeout(() => startSettings((type, payload) => bridge.send(type, payload)), 0); return ok; },
      onSettings: (type, payload) => settings && settings.receive(type, payload),
      onShutdown: () => { if (settings) settings.dispose(); settings = null; form.querySelectorAll('input,button').forEach(i => { i.disabled = true; }); statusNode.textContent = 'Host session ended. Reopen this page to continue.'; retryButton.hidden = true; }
    });
    setTimeout(() => { if (bridge.state() === 'waiting' || bridge.state() === 'ready') { bridge.close('timeout'); statusNode.textContent = 'Host connection timed out. Reopen this page.'; } }, 10000);
  }).catch(() => { statusNode.textContent = 'This sample could not start. Reload the page.'; });
}
connect();
