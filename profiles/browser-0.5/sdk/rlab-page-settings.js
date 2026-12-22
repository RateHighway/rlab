/*
 * RevenueLab page settings SDK for RLAB-PAGE-0.5, capability com.ratehighway.rlab.page-settings 1.0.0.
 * Draft Standard reference. Apache-2.0. Ship this file inside the page's source and package
 * (for example app/assets/rlab-page-settings.js); it loads nothing from the network.
 *
 * What it does for a page author:
 *   createHostBridge(...)   the 0.5 host handshake with the envelope checks of the profile: exact
 *                           event.source, exact origin, current session, a sequence that only goes up.
 *   createSettings(...)     load once, then autosave: toggles and selections commit at once,
 *                           continuous inputs after 400 ms idle or on completion, one save at a time,
 *                           a lost acknowledgement is retried with the identical payload, newer edits
 *                           are kept, conflicts are re-read and disjoint edits re-applied, overlapping
 *                           ones offered as "Use saved value" / "Keep my change".
 *   bindControl(...)        wires an <input>, <select> or checkbox group to one declared field.
 *   createCatalogReader(...) pages an approved server-owned catalog for a dynamicList setting
 *                           (contract 1.1.0, section 8). The host filters every answer to the viewer.
 *   selection               pure helpers for an ordered dynamicList choice: toggle, move up/down,
 *                           "8 of your 10" summary. They hold no state and send nothing.
 *
 * Privacy rules this file keeps: values live in memory only. Nothing is written to localStorage,
 * sessionStorage, IndexedDB, cookies, the URL, the console or any statistics object. The page names
 * no organization, site, page instance, viewer or permission: the host takes them from the launch.
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.RlabPageSettings = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const CAPABILITY = 'com.ratehighway.rlab.page-settings';
  const CONTRACT_VERSION = '1.0.0';
  const DEBOUNCE_MS = 400;
  const ACK_TIMEOUT_MS = 8000;
  const READ_TIMEOUT_MS = 8000;
  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  const KEY = /^[a-z][A-Za-z0-9]{0,39}$/;
  const SHA = /^sha256:[0-9a-f]{64}$/;

  // The exact status copy of order CLAUDE-2026-12-04-03. Shown as text, announced politely.
  const COPY = Object.freeze({
    loading: 'Loading your settings…',
    saving: 'Saving…',
    saved: 'Saved',
    unsaved: 'Changes haven’t been saved',
    retry: 'Retry',
    loadFailed: 'Couldn’t load your settings. Retry.',
    visitOnly: 'Changes last for this visit.',
    conflict: 'This setting was changed somewhere else.',
    useSaved: 'Use saved value',
    keepMine: 'Keep my change',
    useDefault: 'Use publisher default',
    useDefaults: 'Use publisher defaults for this page',
    leaveTitle: 'Your latest change hasn’t been saved yet.',
    wait: 'Wait for saving',
    leave: 'Leave without saving'
  });

  const exactKeys = (o, keys) => !!o && typeof o === 'object' && !Array.isArray(o) &&
    Object.keys(o).length === keys.length && keys.every(k => Object.prototype.hasOwnProperty.call(o, k));
  const isObj = o => !!o && typeof o === 'object' && !Array.isArray(o);
  // Text the host can encode as UTF-8: no lone surrogate. The host refuses anything else (settings.malformed).
  const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?:^|[^\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  const wellFormed = s => typeof s === 'string' &&
    (typeof s.isWellFormed === 'function' ? s.isWellFormed() : !LONE_SURROGATE.test(s));

  // ---------- canonical JSON and digest (contract section 4) ----------
  function canonical(v) {
    if (v === null || typeof v === 'boolean') return JSON.stringify(v);
    if (typeof v === 'number') { if (!Number.isFinite(v)) throw new Error('settings.malformed'); return JSON.stringify(v); }
    if (typeof v === 'string') return JSON.stringify(v);
    if (Array.isArray(v)) return '[' + v.map(canonical).join(',') + ']';
    if (isObj(v)) {
      const keys = Object.keys(v).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
      return '{' + keys.map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}';
    }
    throw new Error('settings.malformed');
  }
  const byteLength = s => new TextEncoder().encode(s).length;
  async function digest(declaration) {
    const bytes = new TextEncoder().encode(canonical(declaration));
    let hex;
    if (typeof crypto !== 'undefined' && crypto.subtle) {
      const d = await crypto.subtle.digest('SHA-256', bytes);
      hex = Array.from(new Uint8Array(d)).map(b => b.toString(16).padStart(2, '0')).join('');
    } else {
      hex = require('node:crypto').createHash('sha256').update(bytes).digest('hex');
    }
    return 'sha256:' + hex;
  }

  // ---------- field values (contract section 2) ----------
  const DYNAMIC_ID = /^[\x21-\x7e]{1,40}$/;
  // The approved catalogs (catalogs/dynamic-list-catalogs-1.0.json; a test keeps the two identical).
  // A page accepts an id, and a catalog reply, only under the version and id rule listed here.
  const CATALOGS = Object.freeze({
    'com.ratehighway.utilization4.car-classes': Object.freeze({ version: '1.0.0', idPattern: /^[A-Z0-9]{1,8}$/ })
  });
  const catalogOf = field => (field && Object.prototype.hasOwnProperty.call(CATALOGS, field.catalog) ? CATALOGS[field.catalog] : null);
  const catalogId = (field, x) => {
    const c = catalogOf(field);
    return typeof x === 'string' && DYNAMIC_ID.test(x) && !!c && c.idPattern.test(x);
  };
  // Runtime refusal codes (contract section 5 and 8). A refusal with any other code is malformed.
  const REFUSAL_CODES = new Set(['settings.stale-revision', 'settings.invalid-value', 'settings.unknown-key',
    'settings.too-large', 'settings.not-permitted', 'settings.session-mismatch', 'settings.malformed',
    'settings.choice-unavailable', 'settings.cursor-invalid', 'settings.catalog-unavailable']);
  // dynamicList (1.1.0). view=false: a value the page saves ({mode:'all'} or {mode:'selected', ids,
  // keepWithheld?}). view=true: the effective value a host returns ({mode:'all'} or
  // {mode:'selected', ids, withheld}). The host checks each id against the viewer's access; the page
  // checks the shape and the approved catalog's id rule (CATALOGS).
  function dynamicAllowed(field, v, view) {
    if (!isObj(v)) return false;
    if (v.mode === 'all') return exactKeys(v, ['mode']);
    if (v.mode !== 'selected' || !Array.isArray(v.ids)) return false;
    if (view) {
      if (!exactKeys(v, ['mode', 'ids', 'withheld']) || !Number.isSafeInteger(v.withheld) || v.withheld < 0) return false;
      if (v.ids.length + v.withheld > field.maxItems) return false;
    } else {
      const keys = Object.keys(v);
      if (!keys.every(k => ['mode', 'ids', 'keepWithheld'].includes(k))) return false;
      if (v.keepWithheld !== undefined && typeof v.keepWithheld !== 'boolean') return false;
      if (v.ids.length < 1) return false;
    }
    if (v.ids.length > field.maxItems || new Set(v.ids).size !== v.ids.length) return false;
    return v.ids.every(x => catalogId(field, x));
  }
  function allowed(field, v, view) {
    switch (field.type) {
      case 'dynamicList': return dynamicAllowed(field, v, !!view);
      case 'boolean': return typeof v === 'boolean';
      case 'integer': return Number.isSafeInteger(v) && v >= field.minimum && v <= field.maximum;
      case 'number': return typeof v === 'number' && Number.isFinite(v) && v >= field.minimum && v <= field.maximum && (v === 0 || (Math.abs(v) >= 0.0001 && Math.abs(v) <= 1e15));
      case 'enum': return typeof v === 'string' && field.options.some(o => o.value === v);
      case 'enumList': {
        if (!Array.isArray(v) || new Set(v).size !== v.length) return false;
        if (v.length < (field.minItems || 0) || v.length > field.maxItems) return false;
        return v.every(x => typeof x === 'string' && field.options.some(o => o.value === x));
      }
      default: return false;
    }
  }
  const same = (a, b) => canonical(a) === canonical(b);
  // The personal part of a server view, revision excluded: what a reset-all was based on.
  const viewKey = s => canonical({ revision: s.revision, personal: Object.fromEntries(
    [...s.personalKeys].sort().map(key => [key, s.values[key]])
  ) });
  const clone = v => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
  function initialValues(declaration) { const out = {}; for (const f of declaration.fields) out[f.key] = clone(f.initial); return out; }

  // Checks a hydrate/ack payload against the declaration: every declared key, allowed values,
  // personalKeys a unique subset, a whole revision. Anything else is malformed and ignored.
  function validView(declaration, digestValue, p, ack) {
    const keys = ack ? ['requestId', 'declarationSha256', 'revision', 'values', 'personalKeys'] : ['declarationSha256', 'revision', 'values', 'personalKeys'];
    if (!exactKeys(p, keys) || p.declarationSha256 !== digestValue || !Number.isSafeInteger(p.revision) || p.revision < 0) return false;
    if (ack && !UUID.test(p.requestId)) return false;
    if (!isObj(p.values) || Object.keys(p.values).length !== declaration.fields.length) return false;
    for (const f of declaration.fields) if (!Object.prototype.hasOwnProperty.call(p.values, f.key) || !allowed(f, p.values[f.key], true)) return false;
    if (!Array.isArray(p.personalKeys) || new Set(p.personalKeys).size !== p.personalKeys.length) return false;
    const declared = new Set(declaration.fields.map(f => f.key));
    if (!p.personalKeys.every(k => typeof k === 'string' && declared.has(k))) return false;
    try { if (byteLength(canonical(p.values)) > 65536) return false; } catch (_) { return false; }
    return true;
  }
  function validRefusal(p) {
    if (!isObj(p)) return false;
    const keys = Object.keys(p);
    if (!['code', 'message', 'nextStep'].every(k => wellFormed(p[k]) && p[k].length > 0)) return false;
    if (!REFUSAL_CODES.has(p.code)) return false;
    if (!keys.every(k => ['code', 'message', 'nextStep', 'requestId', 'revision'].includes(k))) return false;
    if (p.requestId !== undefined && !UUID.test(p.requestId)) return false;
    if (p.revision !== undefined && !(Number.isSafeInteger(p.revision) && p.revision >= 0)) return false;
    return true;
  }

  // ---------- the host bridge (0.5 envelope, unchanged for undeclared pages) ----------
  // options: { pageId, pageVersion, allowedHostOrigins, window, onSession(payload), onShutdown(reason),
  //            onSettings(type, payload), onContext(payload), acceptHostApi }
  function createHostBridge(options) {
    const win = options.window || window;
    const acceptHostApi = options.acceptHostApi || /^0\.5\.(0|[1-9][0-9]*)$/;
    let mode = 'waiting'; let session = null; let hostOrigin = null; let incoming = -1; let outgoing = 0;
    let windowStart = Date.now(); let count = 0;
    const send = (type, payload) => {
      if (!session || mode === 'closed') return null;
      const id = (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : require('node:crypto').randomUUID();
      win.parent.postMessage({ protocolVersion: '0.2', type, id, timestamp: new Date().toISOString(), sessionId: session, sequence: ++outgoing, payload }, hostOrigin);
      return id;
    };
    const close = reason => { if (mode === 'closed') return; mode = 'closed'; session = null; if (options.onShutdown) options.onShutdown(reason); };
    const listener = event => {
      if (mode === 'closed' || event.source !== win.parent || !options.allowedHostOrigins.includes(event.origin)) return;
      const now = Date.now(); if (now - windowStart >= 1000) { windowStart = now; count = 0; }
      if (++count > 20) { close('suspended'); return; }
      const m = event.data;
      try { if (byteLength(JSON.stringify(m)) > 262144) return; } catch (_) { return; }
      if (!exactKeys(m, ['protocolVersion', 'type', 'id', 'timestamp', 'sessionId', 'sequence', 'payload']) || m.protocolVersion !== '0.2' ||
          !UUID.test(m.id) || !UUID.test(m.sessionId) || typeof m.timestamp !== 'string' || !Number.isFinite(Date.parse(m.timestamp)) || !Number.isSafeInteger(m.sequence)) return;
      if (typeof m.type !== 'string') return;
      if (m.type === 'rlab.host.init') {
        if (mode !== 'waiting' || m.sequence !== 0 || !exactKeys(m.payload, ['pageId', 'pageVersion', 'hostApiVersion']) ||
            m.payload.pageId !== options.pageId || m.payload.pageVersion !== options.pageVersion || !acceptHostApi.test(m.payload.hostApiVersion)) return;
        session = m.sessionId; hostOrigin = event.origin; incoming = 0; outgoing = 0; mode = 'ready';
        send('rlab.page.ready', { pageId: options.pageId, pageVersion: options.pageVersion });
        return;
      }
      // Exact session, exact origin and an increasing host sequence: an old launch delivers nothing.
      if (m.sessionId !== session || event.origin !== hostOrigin || m.sequence <= incoming) return;
      if (m.type === 'rlab.host.shutdown') { incoming = m.sequence; close(isObj(m.payload) ? String(m.payload.reason || '') : ''); return; }
      if (m.type === 'rlab.host.session' && mode === 'ready') {
        const accepted = options.onSession ? options.onSession(m.payload) : null;
        if (!accepted) { close('refused'); return; }
        incoming = m.sequence; mode = 'active';
        send('rlab.page.active', { contextVersion: accepted.contextVersion });
        return;
      }
      if (mode !== 'active') return;
      if (m.type === 'rlab.host.context.changed') { incoming = m.sequence; if (options.onContext) options.onContext(m.payload); return; }
      if (m.type.startsWith('rlab.host.settings.')) { incoming = m.sequence; if (options.onSettings) options.onSettings(m.type, m.payload); return; }
      if (m.type === 'rlab.host.auth') { incoming = m.sequence; return; }
    };
    win.addEventListener('message', listener);
    return {
      send, close, state: () => mode,
      dispose() { mode = 'closed'; session = null; win.removeEventListener('message', listener); }
    };
  }

  // ---------- the settings controller ----------
  // options: {
  //   declaration, declarationSha256,
  //   send(type, payload) -> message id | null    (null: standalone, preview or sample: visit-only)
  //   onView({ values, personalKeys, conflicts, state }), onStatus({ state, text, retry })
  //   timers: { set, clear } (tests), ackTimeoutMs, readTimeoutMs
  // }
  function createSettings(options) {
    const decl = options.declaration;
    const fields = new Map(decl.fields.map(f => [f.key, f]));
    const timers = options.timers || { set: (fn, ms) => setTimeout(fn, ms), clear: id => clearTimeout(id) };
    const ackTimeoutMs = options.ackTimeoutMs || ACK_TIMEOUT_MS;
    const readTimeoutMs = options.readTimeoutMs || READ_TIMEOUT_MS;
    const live = typeof options.send === 'function';
    let epoch = 0;
    let state = 'idle'; // idle | loading | ready | failed | visit-only | closed
    let server = null;  // { revision, values, personalKeys }
    let local = initialValues(decl); // visit-only values
    // Edits not yet sent: key -> { op: 'set'|'unset', value, base: { value, personal } }
    let pending = new Map();
    let pendingReset = null; // { base: canonical of server view } when a reset-all waits
    let inflight = null;     // { id, type, payload, keys: Map, reset }
    let readId = null; let rebasing = false;
    let conflicts = new Map(); // key -> { mine, saved, savedPersonal }
    const debounce = new Map();
    let ackTimer = null; let readTimer = null;
    let readyWaiters = [];
    let lastStatus = null;
    const stats = { reads: 0, writes: 0, retries: 0 }; // counts only, never values

    const personal = k => !!server && server.personalKeys.includes(k);
    const isDynamic = k => !!fields.get(k) && fields.get(k).type === 'dynamicList';
    // A dynamic value in the effective (view) form. A pending edit is in the saved form; its withheld
    // count is 0 unless it keeps the viewer's withheld ids, which the current view already counts.
    function asView(k, v, now) {
      if (!isDynamic(k) || !isObj(v) || v.mode !== 'selected') return clone(v);
      const kept = v.keepWithheld && isObj(now) && now.mode === 'selected' && Number.isSafeInteger(now.withheld) ? now.withheld : 0;
      return { mode: 'selected', ids: v.ids.slice(), withheld: kept };
    }
    // Is the saved view already what this edit asks for? Compare mode and ids only. An edit that
    // replaces the list is not already applied while the view still withholds saved ids; an edit that
    // keeps them cannot be shown to match either, because the page cannot see what was kept.
    function sameDynamic(view, edit) {
      if (!isObj(view) || !isObj(edit) || view.mode !== edit.mode) return false;
      if (view.mode === 'all') return true;
      return same(view.ids, edit.ids) && !(view.withheld > 0);
    }
    function effective() {
      if (state === 'visit-only') return { values: clone(local), personalKeys: [] };
      if (!server) return { values: initialValues(decl), personalKeys: [] };
      const values = clone(server.values); const keys = new Set(server.personalKeys);
      // An unset shows the key as following the default; its value arrives with the acknowledgement.
      const overlay = (k, e) => { if (e.op === 'set') { values[k] = asView(k, e.value, values[k]); keys.add(k); } else keys.delete(k); };
      if (inflight) { if (inflight.reset) keys.clear(); for (const [k, e] of inflight.keys) overlay(k, e); }
      if (pendingReset) keys.clear();
      for (const [k, e] of pending) overlay(k, e);
      return { values, personalKeys: [...keys].sort() };
    }
    function emit() {
      if (options.onView) {
        const v = effective();
        options.onView({ values: v.values, personalKeys: v.personalKeys, conflicts: [...conflicts.keys()], state });
      }
    }
    function status(next, text, retry) {
      lastStatus = { state: next, text, retry: !!retry };
      if (options.onStatus) options.onStatus(lastStatus);
    }
    function settleStatus() {
      if (state !== 'ready') return;
      if (conflicts.size) return status('conflict', COPY.conflict, false);
      if (inflight && inflight.failed) return status('unsaved', COPY.unsaved, true);
      if (inflight || pending.size || pendingReset || debounce.size) return status('saving', COPY.saving, false);
      // Saved only after the server acknowledged the most recent edit.
      if (lastStatus && lastStatus.state !== 'loaded') status('saved', COPY.saved, false);
    }
    function resolveReady() { const w = readyWaiters; readyWaiters = []; w.forEach(f => f()); }

    function read() {
      const my = epoch;
      readId = options.send('rlab.page.settings.read', { declarationSha256: options.declarationSha256 });
      stats.reads++;
      if (!readId) { onReadFailed(); return; }
      if (readTimer) timers.clear(readTimer);
      readTimer = timers.set(() => { if (my !== epoch || !readId) return; readId = null; onReadFailed(); }, readTimeoutMs);
    }
    function goVisitOnly() {
      state = 'visit-only'; server = null; pending.clear(); inflight = null; pendingReset = null; conflicts.clear();
      status('visit-only', COPY.visitOnly, false); emit(); resolveReady();
    }
    function onReadFailed() {
      if (rebasing && server) { // a re-read after a conflict failed: keep edits, offer Retry
        rebasing = false; if (inflight) inflight.failed = true; else inflight = null;
        status('unsaved', COPY.unsaved, true); return;
      }
      state = 'failed'; status('failed', COPY.loadFailed, true); emit();
    }

    function start() {
      if (state !== 'idle') return;
      if (!live) { goVisitOnly(); return; }
      state = 'loading'; status('loading', COPY.loading, false); read();
    }

    // Host replies, after the bridge's envelope checks.
    function receive(type, p) {
      if (state === 'closed' || state === 'idle' || state === 'visit-only') return;
      if (type === 'rlab.host.settings.unavailable') {
        if (!exactKeys(p, ['code', 'message', 'nextStep']) || p.code !== 'settings.unavailable') return;
        if (state === 'loading') {
          readId = null;
          if (readTimer) timers.clear(readTimer);
          if (decl.required) onReadFailed(); else goVisitOnly();
        }
        return;
      }
      if (type === 'rlab.host.settings.hydrate') {
        if (!readId || !validView(decl, options.declarationSha256, p, false)) return;
        readId = null; if (readTimer) timers.clear(readTimer);
        const next = { revision: p.revision, values: clone(p.values), personalKeys: [...p.personalKeys] };
        if (rebasing) { rebase(next); return; }
        server = next; state = 'ready';
        lastStatus = { state: 'loaded', text: '', retry: false };
        if (options.onStatus) options.onStatus(lastStatus);
        emit(); resolveReady();
        return;
      }
      if (type === 'rlab.host.settings.ack') {
        if (!inflight || !validView(decl, options.declarationSha256, p, true) || p.requestId !== inflight.id) return;
        if (ackTimer) timers.clear(ackTimer);
        server = { revision: p.revision, values: clone(p.values), personalKeys: [...p.personalKeys] };
        inflight = null;
        // Re-base the remaining edits on the acknowledged view.
        for (const [k, e] of pending) e.base = { value: clone(server.values[k]), personal: personal(k) };
        if (pendingReset) pendingReset.base = viewKey(server);
        emit(); flush(); settleStatus();
        return;
      }
      if (type === 'rlab.host.settings.refused') {
        if (!validRefusal(p)) return;
        if (state === 'loading' && readId && (p.requestId === undefined || p.requestId === readId)) {
          readId = null; if (readTimer) timers.clear(readTimer);
          if (p.code === 'settings.session-mismatch' || p.code === 'settings.not-permitted' || p.code === 'settings.unavailable' || p.code === 'settings.malformed') onReadFailed();
          return;
        }
        if (rebasing && readId && p.requestId === readId) { readId = null; if (readTimer) timers.clear(readTimer); onReadFailed(); return; }
        if (!inflight || p.requestId !== inflight.id) return;
        if (ackTimer) timers.clear(ackTimer);
        if (p.code === 'settings.not-permitted' || p.code === 'settings.session-mismatch') {
          dispose();
          state = 'failed';
          status('failed', COPY.loadFailed, true);
          emit();
          return;
        }
        if (p.code === 'settings.stale-revision') { rebasing = true; read(); return; }
        if (p.code === 'settings.unavailable') { inflight.failed = true; settleStatus(); return; }
        // Invalid, unknown, too large, not permitted, malformed: the edit cannot be saved as sent.
        const keys = [...inflight.keys.keys()]; inflight = null;
        status('unsaved', p.message, false);
        for (const k of keys) conflicts.delete(k);
        emit();
      }
    }

    // After a stale revision: re-apply disjoint edits, offer a choice on overlap.
    function rebase(next) {
      rebasing = false;
      const mine = new Map();
      let reset = null;
      if (inflight) { if (inflight.reset) reset = inflight.resetBase; for (const [k, e] of inflight.keys) mine.set(k, e); inflight = null; }
      if (pendingReset) reset = reset || pendingReset.base;
      for (const [k, e] of pending) mine.set(k, e);
      server = next; pending = new Map(); pendingReset = null;
      if (reset !== null) {
        // Reset-all is kept only if nothing personal changed since it was asked for.
        if (reset === viewKey(next)) pendingReset = { base: viewKey(next) };
        else conflicts.set('*', { mine: { op: 'reset' }, saved: null, savedPersonal: next.personalKeys.length > 0 });
      }
      for (const [k, e] of mine) {
        const nowValue = next.values[k]; const nowPersonal = next.personalKeys.includes(k);
        const untouched = same(nowValue, e.base.value) && nowPersonal === e.base.personal;
        const already = e.op === 'set'
          ? (nowPersonal && (isDynamic(k) ? sameDynamic(nowValue, e.value) : same(nowValue, e.value)))
          : !nowPersonal;
        if (already) continue;
        if (untouched) pending.set(k, { ...e, base: { value: clone(nowValue), personal: nowPersonal } });
        else conflicts.set(k, { mine: e, saved: clone(nowValue), savedPersonal: nowPersonal });
      }
      emit(); flush(); settleStatus();
    }

    function sendInflight(entry) {
      const my = epoch;
      const id = options.send(entry.type, entry.payload);
      if (!id) { entry.failed = true; inflight = entry; settleStatus(); return; }
      entry.id = id; entry.failed = false; inflight = entry; stats.writes++;
      if (ackTimer) timers.clear(ackTimer);
      ackTimer = timers.set(() => { if (my !== epoch || inflight !== entry) return; entry.failed = true; settleStatus(); }, ackTimeoutMs);
    }

    // One save at a time; a newer edit waits and is never folded into the payload in flight.
    function flush() {
      if (state !== 'ready' || inflight || rebasing || conflicts.size) return;
      if (pendingReset) {
        const entry = { type: 'rlab.page.settings.reset', payload: { declarationSha256: options.declarationSha256, baseRevision: server.revision }, keys: new Map(), reset: true, resetBase: pendingReset.base };
        pendingReset = null; sendInflight(entry); emit(); return;
      }
      const sets = [...pending].filter(([k]) => !debounce.has(k) && pending.get(k).op === 'set');
      const unsets = [...pending].filter(([k]) => !debounce.has(k) && pending.get(k).op === 'unset');
      const batch = sets.length ? sets : unsets;
      if (!batch.length) return;
      const keys = new Map(batch); for (const [k] of batch) pending.delete(k);
      const payload = sets.length
        ? { declarationSha256: options.declarationSha256, baseRevision: server.revision, values: Object.fromEntries(batch.map(([k, e]) => [k, clone(e.value)])) }
        : { declarationSha256: options.declarationSha256, baseRevision: server.revision, keys: batch.map(([k]) => k) };
      sendInflight({ type: sets.length ? 'rlab.page.settings.set' : 'rlab.page.settings.unset', payload, keys, reset: false });
    }

    function editable(key) {
      if (!fields.has(key)) throw new Error('settings.unknown-key');
      if (state === 'ready' || state === 'visit-only') return true;
      return false; // loading or failed: Retry first; the controls stay disabled
    }

    // continuous: a range or number input still being moved/typed. commit() ends it.
    function set(key, value, opts) {
      if (!editable(key)) return false;
      if (!allowed(fields.get(key), value)) return false;
      if (state === 'visit-only') { local[key] = clone(value); emit(); return true; }
      conflicts.delete(key);
      const prior = pending.get(key);
      pending.set(key, { op: 'set', value: clone(value), base: prior ? prior.base : { value: clone(server.values[key]), personal: personal(key) } });
      if (debounce.has(key)) { timers.clear(debounce.get(key)); debounce.delete(key); }
      if (opts && opts.continuous) {
        const my = epoch;
        debounce.set(key, timers.set(() => { if (my !== epoch) return; debounce.delete(key); flush(); settleStatus(); }, DEBOUNCE_MS));
      }
      emit(); flush(); settleStatus();
      return true;
    }
    function commit(key) { if (debounce.has(key)) { timers.clear(debounce.get(key)); debounce.delete(key); flush(); settleStatus(); } }
    function useDefault(key) {
      if (!editable(key)) return false;
      if (state === 'visit-only') { local[key] = clone(fields.get(key).initial); emit(); return true; }
      conflicts.delete(key);
      if (debounce.has(key)) { timers.clear(debounce.get(key)); debounce.delete(key); }
      const prior = pending.get(key);
      pending.set(key, { op: 'unset', base: prior ? prior.base : { value: clone(server.values[key]), personal: personal(key) } });
      emit(); flush(); settleStatus();
      return true;
    }
    function useDefaults() {
      if (state === 'visit-only') { local = initialValues(decl); emit(); return true; }
      if (state !== 'ready') return false;
      for (const id of debounce.values()) timers.clear(id);
      debounce.clear(); pending.clear(); conflicts.clear();
      pendingReset = { base: viewKey(server) };
      emit(); flush(); settleStatus();
      return true;
    }
    function resolveConflict(key, choice) {
      const c = conflicts.get(key); if (!c) return false;
      conflicts.delete(key);
      if (choice === 'keep') {
        if (key === '*') pendingReset = { base: viewKey(server) };
        else pending.set(key, { ...c.mine, base: { value: clone(server.values[key]), personal: personal(key) } });
      }
      emit(); flush(); settleStatus();
      return true;
    }
    // Retry: a failed load reads again; a failed save resends the IDENTICAL payload, so the host
    // can replay it under the same mutation (a lost acknowledgement never applies a change twice).
    function retry() {
      if (state === 'failed') { state = 'loading'; status('loading', COPY.loading, false); read(); return true; }
      if (state === 'ready' && inflight && inflight.failed) { stats.retries++; const entry = inflight; inflight = null; sendInflight({ ...entry, id: null }); settleStatus(); return true; }
      if (state === 'ready' && !inflight && !rebasing && server && lastStatus && lastStatus.state === 'unsaved' && conflicts.size === 0 && !pending.size) {
        // A re-read after a conflict failed: read again, then re-base.
        rebasing = true; read(); return true;
      }
      return false;
    }
    function flushNow() { for (const [k, id] of debounce) { timers.clear(id); debounce.delete(k); } flush(); settleStatus(); }
    function hasUnsaved() { return state === 'ready' && !!(inflight || pending.size || pendingReset || debounce.size || conflicts.size || rebasing); }
    // Resolves true once everything is acknowledged, false after timeoutMs (the page then offers
    // to wait again or leave). Never resolves into another session's view.
    function whenSaved(timeoutMs) {
      flushNow();
      const my = epoch;
      return new Promise(resolve => {
        const started = Date.now();
        const tick = () => {
          if (my !== epoch) return resolve(false);
          if (!hasUnsaved()) return resolve(true);
          if (Date.now() - started >= (timeoutMs || 3000)) return resolve(false);
          timers.set(tick, 100);
        };
        tick();
      });
    }
    function ready() { return state === 'ready' || state === 'visit-only' ? Promise.resolve() : new Promise(r => readyWaiters.push(r)); }
    // A session, organization, site, page or account switch: drop every value and callback.
    function dispose() {
      epoch++; state = 'closed';
      for (const id of debounce.values()) timers.clear(id);
      debounce.clear(); if (ackTimer) timers.clear(ackTimer); if (readTimer) timers.clear(readTimer);
      server = null; pending = new Map(); inflight = null; pendingReset = null; conflicts.clear(); readId = null; rebasing = false;
      local = initialValues(decl); readyWaiters = [];
    }
    function conflictOf(key) { const c = conflicts.get(key); return c ? { saved: clone(c.saved), savedPersonal: c.savedPersonal, mine: c.mine.op === 'set' ? clone(c.mine.value) : null } : null; }

    return { start, receive, set, commit, useDefault, useDefaults, resolveConflict, retry, flushNow, hasUnsaved, whenSaved, ready, dispose,
      view: effective, conflictOf, state: () => state, status: () => lastStatus, stats: () => ({ ...stats }) };
  }

  // ---------- control binding ----------
  // bindControl(settings, key, element, { kind: 'checkbox'|'select'|'radio-group'|'range'|'number'|'checkbox-group' })
  // Toggles and selections commit at once; range/number inputs are continuous (400 ms idle, or
  // change/blur). Returns a render(values) function the page calls from onView.
  function bindControl(settings, key, el, opts) {
    const kind = (opts && opts.kind) || 'select';
    const numberOf = v => (el.dataset && el.dataset.integer === 'true' ? parseInt(v, 10) : Number(v));
    if (kind === 'checkbox') el.addEventListener('change', () => settings.set(key, el.checked));
    else if (kind === 'select') el.addEventListener('change', () => settings.set(key, el.value));
    else if (kind === 'radio-group') el.addEventListener('change', e => { if (e.target && e.target.checked) settings.set(key, e.target.value); });
    else if (kind === 'checkbox-group') el.addEventListener('change', () => settings.set(key, [...el.querySelectorAll('input[type=checkbox]')].filter(i => i.checked).map(i => i.value)));
    else if (kind === 'range' || kind === 'number') {
      el.addEventListener('input', () => { const v = numberOf(el.value); if (Number.isFinite(v)) settings.set(key, v, { continuous: true }); });
      el.addEventListener('change', () => { const v = numberOf(el.value); if (Number.isFinite(v)) { settings.set(key, v, { continuous: true }); settings.commit(key); } });
    }
    el.addEventListener('blur', () => settings.commit(key), true);
    return function render(values, enabled) {
      const v = values[key];
      if (kind === 'checkbox') el.checked = v === true;
      else if (kind === 'select' || kind === 'range' || kind === 'number') { if (document.activeElement !== el || kind === 'select') el.value = String(v); }
      else if (kind === 'radio-group') el.querySelectorAll('input[type=radio]').forEach(i => { i.checked = i.value === v; });
      else if (kind === 'checkbox-group') el.querySelectorAll('input[type=checkbox]').forEach(i => { i.checked = Array.isArray(v) && v.includes(i.value); });
      const inputs = el.matches && el.matches('input,select') ? [el] : [...el.querySelectorAll('input,select')];
      inputs.forEach(i => { i.disabled = !enabled; });
    };
  }

  // ---------- dynamic lists (contract 1.1.0, section 8) ----------
  const DYNAMIC_COPY = Object.freeze({
    allAvailable: 'All available classes',
    summary: (selected, total) => selected + ' of ' + total + ' selected',
    someAvailable: (shown, saved) => shown + ' of your ' + saved + ' classes are available here.',
    noneAvailable: 'None of your selected classes are available here.',
    emptyCustom: 'Choose at least one class or show all available classes.',
    listFailed: 'The list of choices could not be loaded right now. Try again.'
  });

  // Pages the approved catalog of one dynamicList key through the host. The page sends only the key,
  // an optional search (40 characters at most), the opaque cursor the host gave and a page size; the
  // host decides what the viewer may see. options: { send(type, payload) -> id | null, declaration,
  // declarationSha256, key, timers, timeoutMs }. Call receive(type, payload) from the bridge's
  // onSettings. load() resolves { items, nextCursor, total } or rejects with an Error whose message is
  // a stable code (settings.cursor-invalid, settings.catalog-unavailable, ...).
  function createCatalogReader(options) {
    const field = options.declaration.fields.find(f => f.key === options.key);
    if (!field || field.type !== 'dynamicList') throw new Error('settings.unknown-key');
    const catalog = catalogOf(field);
    if (!catalog) throw new Error('settings.catalog-unavailable');
    const timers = options.timers || { set: (fn, ms) => setTimeout(fn, ms), clear: id => clearTimeout(id) };
    const waiting = new Map();
    // A request the host would refuse as malformed is refused here, without sending anything:
    // pageSize a whole number 1 to 100, search plain text without control characters or < >
    // (longer text is cut to 40 characters), cursor exactly as the host returned it.
    function load(request) {
      const r = request || {};
      const payload = { declarationSha256: options.declarationSha256, key: options.key };
      if (r.search !== undefined && r.search !== '') {
        if (!wellFormed(r.search) || /[\u0000-\u001f<>]/.test(r.search)) return Promise.reject(new Error('settings.malformed'));
        payload.search = Array.from(r.search).slice(0, 40).join('');
      }
      if (r.cursor !== undefined && r.cursor !== null) {
        if (typeof r.cursor !== 'string' || !/^[A-Za-z0-9_.-]{1,512}$/.test(r.cursor)) return Promise.reject(new Error('settings.malformed'));
        payload.cursor = r.cursor;
      }
      if (r.pageSize !== undefined) {
        if (!Number.isSafeInteger(r.pageSize) || r.pageSize < 1 || r.pageSize > 100) return Promise.reject(new Error('settings.malformed'));
        payload.pageSize = r.pageSize;
      }
      const id = typeof options.send === 'function' ? options.send('rlab.page.settings.catalog', payload) : null;
      if (!id) return Promise.reject(new Error('settings.unavailable'));
      return new Promise((resolve, reject) => {
        const timer = timers.set(() => { waiting.delete(id); reject(new Error('settings.catalog-unavailable')); }, options.timeoutMs || 10000);
        waiting.set(id, { resolve, reject, timer, pageSize: payload.pageSize || 50 });
      });
    }
    function receive(type, p) {
      if (!isObj(p) || !waiting.has(p.requestId)) return false;
      const w = waiting.get(p.requestId);
      if (type === 'rlab.host.settings.refused') {
        if (!validRefusal(p)) return false;
        waiting.delete(p.requestId); timers.clear(w.timer); w.reject(new Error(p.code)); return true;
      }
      if (type !== 'rlab.host.settings.catalog') return false;
      // Every check fails closed: an invalid reply returns false and leaves the request pending.
      if (!exactKeys(p, ['requestId', 'declarationSha256', 'key', 'catalog', 'catalogVersion', 'items', 'nextCursor', 'total']) ||
          p.declarationSha256 !== options.declarationSha256 || p.key !== options.key ||
          p.catalog !== field.catalog || p.catalogVersion !== catalog.version || !Array.isArray(p.items) ||
          p.items.length > Math.min(w.pageSize, 100) || !Number.isSafeInteger(p.total) || p.total < p.items.length ||
          !(p.nextCursor === null || (typeof p.nextCursor === 'string' && /^[A-Za-z0-9_.-]{1,512}$/.test(p.nextCursor))) ||
          !p.items.every(i => exactKeys(i, ['id', 'label']) && catalogId(field, i.id) && wellFormed(i.id) && wellFormed(i.label) &&
                         Array.from(i.label).length >= 1 && Array.from(i.label).length <= 80 && !/[\u0000-\u001f<>]/.test(i.label)) ||
          new Set(p.items.map(i => i.id)).size !== p.items.length) return false;
      waiting.delete(p.requestId); timers.clear(w.timer);
      w.resolve({ items: clone(p.items), nextCursor: p.nextCursor, total: p.total });
      return true;
    }
    return { load, receive, pending: () => waiting.size };
  }

  // Pure helpers over an ordered list of ids. Each returns a new array; none sends anything.
  const selection = Object.freeze({
    toggle(ids, id, maxItems) {
      if (ids.includes(id)) return ids.filter(x => x !== id);
      return ids.length >= maxItems ? ids.slice() : ids.concat([id]);
    },
    moveUp(ids, id) { const i = ids.indexOf(id); if (i <= 0) return ids.slice(); const n = ids.slice(); [n[i - 1], n[i]] = [n[i], n[i - 1]]; return n; },
    moveDown(ids, id) { const i = ids.indexOf(id); if (i < 0 || i >= ids.length - 1) return ids.slice(); const n = ids.slice(); [n[i + 1], n[i]] = [n[i], n[i + 1]]; return n; },
    // The value to save. keepWithheld keeps saved ids the viewer cannot see now (a scoped edit);
    // without it the list replaces the saved one exactly. An empty custom list is not a value.
    value(ids, keepWithheld) {
      if (!ids.length) return null;
      return keepWithheld ? { mode: 'selected', ids: ids.slice(), keepWithheld: true } : { mode: 'selected', ids: ids.slice() };
    },
    all() { return { mode: 'all' }; },
    // From an effective value: what to tell the viewer about availability.
    summary(view) {
      if (!isObj(view) || view.mode === 'all') return { mode: 'all', text: DYNAMIC_COPY.allAvailable };
      const withheld = Number.isSafeInteger(view.withheld) && view.withheld > 0 ? view.withheld : 0;
      const saved = view.ids.length + withheld;
      if (!withheld) return { mode: 'selected', shown: view.ids.length, saved, text: '' };
      if (!view.ids.length) return { mode: 'selected', shown: 0, saved, text: DYNAMIC_COPY.noneAvailable };  // withheld > 0 here
      return { mode: 'selected', shown: view.ids.length, saved, text: DYNAMIC_COPY.someAvailable(view.ids.length, saved) };
    }
  });

  return { CAPABILITY, CONTRACT_VERSION, DEBOUNCE_MS, COPY, DYNAMIC_COPY, CATALOGS, canonical, digest, allowed, createHostBridge,
           createSettings, bindControl, createCatalogReader, selection };
});
