'use strict';
// Focused regressions for the page settings controller in sdk/rlab-page-settings.js
// (RLAB-PAGE-0.5, com.ratehighway.rlab.page-settings 1.0.0; RevenueLab order CLAUDE-2026-12-04-03).
// Synthetic Fleet Outlook declaration, a recording send() and hand-driven timers: no browser,
// network, storage or host. This proves the controller's own behaviour only, not the host shell,
// the App endpoint or a real browser.
// Run: node --test profiles/browser-0.5/tests/settings-controller.test.cjs   (from the rlab root)
const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const path = require('node:path');
const S = require(path.join(__dirname, '..', 'sdk', 'rlab-page-settings.js'));

const DIGEST = 'sha256:' + 'a'.repeat(64);
const declaration = {
  version: '1.0.0', required: false,
  fields: [
    { key: 'daysAhead', type: 'integer', minimum: 1, maximum: 90, initial: 14 },
    { key: 'groupBy', type: 'enum', options: [{ value: 'vehicleClass' }, { value: 'location' }], initial: 'vehicleClass' },
    { key: 'showTotals', type: 'boolean', initial: true },
    { key: 'utilizationTarget', type: 'number', minimum: 50, maximum: 100, initial: 85.5 }
  ]
};
const defaults = () => ({ daysAhead: 14, groupBy: 'vehicleClass', showTotals: true, utilizationTarget: 85.5 });

// Timers the test advances by hand.
function clock() {
  let now = 0; let next = 1; const jobs = new Map();
  return {
    set: (fn, ms) => { const id = next++; jobs.set(id, { at: now + ms, fn }); return id; },
    clear: id => { jobs.delete(id); },
    advance(ms) {
      const until = now + ms;
      for (;;) {
        const due = [...jobs].filter(([, j]) => j.at <= until).sort((a, b) => a[1].at - b[1].at)[0];
        if (!due) break;
        jobs.delete(due[0]); now = due[1].at; due[1].fn();
      }
      now = until;
    },
    pending: () => jobs.size
  };
}

function harness(opts = {}) {
  const t = clock(); const sent = []; const views = []; const statuses = [];
  const c = S.createSettings({
    declaration, declarationSha256: DIGEST, timers: t, ackTimeoutMs: 1000, readTimeoutMs: 1000,
    send: opts.visitOnly ? undefined : (type, payload) => { const id = crypto.randomUUID(); sent.push({ type, payload: structuredClone(payload), id }); return id; },
    onView: v => views.push(structuredClone(v)), onStatus: s => statuses.push({ ...s })
  });
  const last = () => sent[sent.length - 1];
  const writes = () => sent.filter(m => m.type !== 'rlab.page.settings.read');
  const hydrate = (revision = 0, values = defaults(), personalKeys = []) =>
    c.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision, values, personalKeys });
  const ack = (m, revision, values, personalKeys) =>
    c.receive('rlab.host.settings.ack', { requestId: m.id, declarationSha256: DIGEST, revision, values, personalKeys });
  const stale = m => c.receive('rlab.host.settings.refused', { code: 'settings.stale-revision', message: 'This setting was changed somewhere else.', nextStep: 'Read again.', requestId: m.id });
  return { c, t, sent, views, statuses, last, writes, hydrate, ack, stale };
}
const ready = () => { const h = harness(); h.c.start(); h.hydrate(); return h; };

test('before the first read completes nothing renders values and no edit or save is possible', () => {
  const h = harness();
  h.c.start();
  assert.equal(h.sent.length, 1);
  assert.deepEqual(h.sent[0], { type: 'rlab.page.settings.read', payload: { declarationSha256: DIGEST }, id: h.sent[0].id });
  assert.equal(h.c.state(), 'loading');
  assert.equal(h.statuses.at(-1).text, S.COPY.loading);
  assert.equal(h.c.set('daysAhead', 30), false, 'controls are disabled until settings load');
  assert.equal(h.writes().length, 0);
  assert.equal(h.views.length, 0, 'no settings-dependent render before hydration');
  h.hydrate(4, { ...defaults(), daysAhead: 30 }, ['daysAhead']);
  assert.equal(h.c.state(), 'ready');
  assert.equal(h.views.at(-1).values.daysAhead, 30);
  assert.deepEqual(h.views.at(-1).personalKeys, ['daysAhead']);
});

test('a failed first read offers Retry, and Retry reads again', () => {
  const h = harness(); h.c.start();
  h.t.advance(1000);
  assert.equal(h.c.state(), 'failed');
  assert.deepEqual(h.statuses.at(-1), { state: 'failed', text: S.COPY.loadFailed, retry: true });
  assert.equal(h.c.retry(), true);
  assert.equal(h.sent.filter(m => m.type === 'rlab.page.settings.read').length, 2);
  h.hydrate();
  assert.equal(h.c.state(), 'ready');
});

test('continuous input saves once, 400 ms after the last change', () => {
  const h = ready();
  h.c.set('utilizationTarget', 86, { continuous: true });
  h.t.advance(300);
  h.c.set('utilizationTarget', 87.5, { continuous: true });
  h.t.advance(399);
  assert.equal(h.writes().length, 0, 'still moving: nothing sent');
  assert.equal(h.views.at(-1).values.utilizationTarget, 87.5, 'the optimistic value shows at once');
  assert.equal(h.statuses.at(-1).text, S.COPY.saving);
  h.t.advance(1);
  assert.equal(h.writes().length, 1);
  assert.deepEqual(h.last().payload, { declarationSha256: DIGEST, baseRevision: 0, values: { utilizationTarget: 87.5 } });
});

test('toggles and selections save immediately', () => {
  const h = ready();
  h.c.set('showTotals', false);
  assert.equal(h.writes().length, 1);
  assert.equal(h.last().type, 'rlab.page.settings.set');
  assert.deepEqual(h.last().payload.values, { showTotals: false });
});

test('blur on a bound range control flushes the debounced value without waiting', () => {
  const h = ready();
  const listeners = {};
  const el = { value: '', dataset: { integer: 'true' }, addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); } };
  S.bindControl(h.c, 'daysAhead', el, { kind: 'range' });
  el.value = '45'; listeners.input.forEach(f => f());
  assert.equal(h.writes().length, 0);
  listeners.blur.forEach(f => f());
  assert.equal(h.writes().length, 1);
  assert.deepEqual(h.last().payload.values, { daysAhead: 45 });
  h.t.advance(400);
  assert.equal(h.writes().length, 1, 'the cancelled debounce does not send again');
});

test('one save at a time: edits made during a save wait and go together after the acknowledgement', () => {
  const h = ready();
  h.c.set('showTotals', false);
  const first = h.last();
  h.c.set('groupBy', 'location');
  h.c.set('daysAhead', 21);
  assert.equal(h.writes().length, 1, 'never a second save while one is in flight');
  assert.deepEqual(first.payload.values, { showTotals: false }, 'the newer edits are not folded into the payload in flight');
  assert.equal(h.views.at(-1).values.groupBy, 'location');
  assert.equal(h.statuses.at(-1).text, S.COPY.saving);
  h.ack(first, 1, { ...defaults(), showTotals: false }, ['showTotals']);
  assert.equal(h.writes().length, 2);
  assert.deepEqual(h.last().payload, { declarationSha256: DIGEST, baseRevision: 1, values: { groupBy: 'location', daysAhead: 21 } });
  assert.notEqual(h.statuses.at(-1).text, S.COPY.saved, 'not Saved while the newer edits are unacknowledged');
  h.ack(h.last(), 2, { ...defaults(), showTotals: false, groupBy: 'location', daysAhead: 21 }, ['daysAhead', 'groupBy', 'showTotals']);
  assert.deepEqual(h.statuses.at(-1), { state: 'saved', text: S.COPY.saved, retry: false });
  assert.equal(h.c.hasUnsaved(), false);
});

test('a lost acknowledgement is retried with the identical payload and the newer edit is kept', () => {
  const h = ready();
  h.c.set('showTotals', false);
  const lost = h.last();
  h.c.set('daysAhead', 60);           // buffered behind the save in flight
  h.t.advance(1000);                  // no acknowledgement arrives
  assert.deepEqual(h.statuses.at(-1), { state: 'unsaved', text: S.COPY.unsaved, retry: true });
  assert.equal(h.views.at(-1).values.daysAhead, 60, 'the newer edit is not lost');
  assert.equal(h.c.retry(), true);
  const again = h.last();
  assert.equal(again.type, lost.type);
  assert.deepEqual(again.payload, lost.payload, 'exact same payload, so the host can replay one mutation');
  assert.equal(h.writes().length, 2);
  // An answer to the superseded message is ignored; only the current one is accepted.
  h.ack(lost, 1, { ...defaults(), showTotals: false }, ['showTotals']);
  assert.equal(h.writes().length, 2);
  h.ack(again, 1, { ...defaults(), showTotals: false }, ['showTotals']);
  assert.equal(h.writes().length, 3);
  assert.deepEqual(h.last().payload, { declarationSha256: DIGEST, baseRevision: 1, values: { daysAhead: 60 } });
});

test('after dispose a late acknowledgement, hydrate or timer changes nothing', () => {
  const h = ready();
  h.c.set('utilizationTarget', 90, { continuous: true });
  h.c.set('showTotals', false);
  const inflight = h.last();
  const views = h.views.length; const statuses = h.statuses.length; const writes = h.writes().length;
  h.c.dispose();
  assert.equal(h.c.state(), 'closed');
  h.ack(inflight, 9, { ...defaults(), showTotals: false }, ['showTotals']);
  h.hydrate(9, { ...defaults(), daysAhead: 77 }, ['daysAhead']);
  h.t.advance(10000);
  assert.equal(h.views.length, views, 'no render from the previous launch');
  assert.equal(h.statuses.length, statuses);
  assert.equal(h.writes().length, writes, 'the debounced edit is never sent');
  assert.equal(h.c.hasUnsaved(), false);
  assert.equal(h.c.set('daysAhead', 5), false);
});

test('stale revision, different field: the edit is re-applied on the new revision without asking', () => {
  const h = ready();
  h.c.set('showTotals', false);
  h.stale(h.last());
  const reread = h.last();
  assert.equal(reread.type, 'rlab.page.settings.read');
  h.hydrate(3, { ...defaults(), groupBy: 'location' }, ['groupBy']);   // another device changed groupBy
  assert.equal(h.c.conflictOf('showTotals'), null);
  assert.equal(h.last().type, 'rlab.page.settings.set');
  assert.deepEqual(h.last().payload, { declarationSha256: DIGEST, baseRevision: 3, values: { showTotals: false } });
  assert.equal(h.views.at(-1).values.groupBy, 'location');
  assert.equal(h.views.at(-1).values.showTotals, false);
});

test('stale revision, same field: the viewer chooses; "Keep my change" saves it on the new revision', () => {
  const h = ready();
  h.c.set('daysAhead', 30);
  h.stale(h.last());
  h.hydrate(3, { ...defaults(), daysAhead: 7, groupBy: 'location' }, ['daysAhead', 'groupBy']);
  assert.deepEqual(h.c.conflictOf('daysAhead'), { saved: 7, savedPersonal: true, mine: 30 });
  assert.deepEqual(h.views.at(-1).conflicts, ['daysAhead']);
  assert.deepEqual(h.statuses.at(-1), { state: 'conflict', text: S.COPY.conflict, retry: false });
  const before = h.writes().length;
  assert.equal(h.c.resolveConflict('daysAhead', 'keep'), true);
  assert.equal(h.writes().length, before + 1);
  assert.deepEqual(h.last().payload, { declarationSha256: DIGEST, baseRevision: 3, values: { daysAhead: 30 } });
});

test('stale revision, same field: "Use saved value" drops my edit and sends nothing', () => {
  const h = ready();
  h.c.set('daysAhead', 30);
  h.stale(h.last());
  h.hydrate(3, { ...defaults(), daysAhead: 7 }, ['daysAhead']);
  const before = h.writes().length;
  assert.equal(h.c.resolveConflict('daysAhead', 'saved'), true);
  assert.equal(h.writes().length, before);
  assert.equal(h.views.at(-1).values.daysAhead, 7);
  assert.equal(h.c.hasUnsaved(), false);
});

test('without a host connection (preview, sample, standalone) changes last for the visit only', () => {
  const h = harness({ visitOnly: true });
  h.c.start();
  assert.equal(h.c.state(), 'visit-only');
  assert.equal(h.statuses.at(-1).text, S.COPY.visitOnly);
  assert.equal(h.c.set('daysAhead', 9), true);
  assert.equal(h.views.at(-1).values.daysAhead, 9);
  assert.equal(h.sent.length, 0);
});

test('statistics are counts only', () => {
  const h = ready();
  h.c.set('groupBy', 'location');
  const s = h.c.stats();
  assert.deepEqual(Object.keys(s).sort(), ['reads', 'retries', 'writes']);
  assert.ok(Object.values(s).every(Number.isInteger));
});
