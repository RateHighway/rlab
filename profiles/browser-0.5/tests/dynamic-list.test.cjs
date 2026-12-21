'use strict';
// Dynamic list helpers in sdk/rlab-page-settings.js (page-settings 1.1.0, contract section 8).
// Synthetic C01 to C56 only. A recording send() and hand-driven timers: no browser, network or host.
// Run: node --test profiles/browser-0.5/tests/dynamic-list.test.cjs   (from the rlab root)
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const S = require(path.join(__dirname, '..', 'sdk', 'rlab-page-settings.js'));

const FIX = path.join(__dirname, '..', 'fixtures', 'page-settings', 'dynamic-list');
const declaration = JSON.parse(fs.readFileSync(path.join(FIX, 'utilization-grid.declaration.json'), 'utf8'));
const field = declaration.fields[1];
const catalog = JSON.parse(fs.readFileSync(path.join(FIX, 'catalog-c01-c56.json'), 'utf8')).items;
const values = JSON.parse(fs.readFileSync(path.join(FIX, 'values.json'), 'utf8'));
const DIGEST = 'sha256:' + 'c'.repeat(64);
const TEN = ['C56', 'C03', 'C11', 'C07', 'C42', 'C19', 'C01', 'C30', 'C25', 'C14'];

function timers() { const jobs = new Map(); let n = 1; return { set: (fn) => { jobs.set(n, fn); return n++; }, clear: id => jobs.delete(id), fire() { for (const [id, fn] of [...jobs]) { jobs.delete(id); fn(); } } }; }

test('saved and effective forms are checked separately', () => {
  for (const [name, v] of Object.entries(values.valid)) assert.equal(S.allowed(field, v), true, name);
  // Offline shape only: the SDK cannot know a catalog's exact pattern, so it refuses only shapes.
  for (const name of ['duplicate', 'empty-selection', 'forty-one-characters', 'non-ascii', 'over-one-hundred',
    'unknown-mode', 'all-with-ids', 'resolver-in-value', 'withheld-in-save', 'keep-withheld-not-boolean', 'list-not-object']) {
    assert.equal(S.allowed(field, values.invalid[name]), false, name);
  }
  assert.equal(S.allowed(field, { mode: 'selected', ids: TEN.slice(0, 8), withheld: 2 }, true), true);
  assert.equal(S.allowed(field, { mode: 'selected', ids: TEN }, true), false);
  assert.equal(S.allowed(field, { mode: 'selected', ids: [], withheld: 10 }, true), true);
});

test('catalog reader pages 56 classes in three answers and binds replies to requests', async () => {
  const sent = []; const t = timers();
  let n = 0;
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d7f' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  const seen = []; let cursor = null; let pages = 0;
  do {
    const p = reader.load({ cursor, pageSize: 20 });
    const req = sent[sent.length - 1];
    assert.equal(req.type, 'rlab.page.settings.catalog');
    assert.deepEqual(Object.keys(req.payload).sort(), cursor ? ['cursor', 'declarationSha256', 'key', 'pageSize'] : ['declarationSha256', 'key', 'pageSize']);
    const offset = pages * 20; const items = catalog.slice(offset, offset + 20);
    const next = offset + 20 < 56 ? 'cur' + (offset + 20) : null;
    // A reply for another key or a forged extra field is ignored.
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'groupBy', catalogVersion: '1.0.0', items, nextCursor: next, total: 56 }), false);
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'carClasses', catalogVersion: '1.0.0', items, nextCursor: next, total: 56, tenant: 'org-b' }), false);
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'carClasses', catalogVersion: '1.0.0', items, nextCursor: next, total: 56 }), true);
    const page = await p; seen.push(...page.items); cursor = page.nextCursor; pages++;
  } while (cursor);
  assert.equal(pages, 3); assert.equal(seen.length, 56); assert.equal(seen[55].id, 'C56');
  assert.equal(reader.pending(), 0);
});

test('catalog refusals and timeouts reject with a stable code', async () => {
  const t = timers(); let n = 0;
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: () => '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d8f' + String(++n).padStart(2, '0') });
  const p1 = reader.load({ cursor: 'stale' });
  reader.receive('rlab.host.settings.refused', { requestId: '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d8f01', code: 'settings.cursor-invalid', message: 'x.', nextStep: 'y.' });
  await assert.rejects(p1, /settings\.cursor-invalid/);
  const p2 = reader.load({}); t.fire();
  await assert.rejects(p2, /settings\.catalog-unavailable/);
  const offline = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', send: null });
  await assert.rejects(offline.load({}), /settings\.unavailable/);
  assert.throws(() => S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'groupBy', send: () => null }), /settings\.unknown-key/);
});

test('ordered selection of ten including C56, moves and the save value', () => {
  let ids = [];
  for (const id of TEN) ids = S.selection.toggle(ids, id, field.maxItems);
  assert.deepEqual(ids, TEN);
  assert.deepEqual(S.selection.moveUp(ids, 'C03').slice(0, 2), ['C03', 'C56']);
  assert.deepEqual(S.selection.moveDown(ids, 'C14'), ids);
  assert.deepEqual(S.selection.moveUp(ids, 'C56'), ids);
  assert.deepEqual(S.selection.toggle(ids, 'C11', 100).length, 9);
  assert.equal(S.selection.toggle(Array.from({ length: 100 }, (_, i) => 'X' + i), 'C01', 100).length, 100);
  assert.equal(S.selection.value([], false), null);
  assert.deepEqual(S.selection.value(ids, false), { mode: 'selected', ids: TEN });
  assert.deepEqual(S.selection.value(['C02'], true), { mode: 'selected', ids: ['C02'], keepWithheld: true });
  assert.equal(S.allowed(field, S.selection.value(ids, false)), true);
  assert.deepEqual(S.selection.all(), { mode: 'all' });
});

test('availability summary uses the approved copy', () => {
  assert.equal(S.selection.summary({ mode: 'all' }).text, 'All available classes');
  assert.equal(S.selection.summary({ mode: 'selected', ids: TEN.slice(0, 8), withheld: 2 }).text, '8 of your 10 classes are available here.');
  assert.equal(S.selection.summary({ mode: 'selected', ids: [], withheld: 10 }).text, 'None of your selected classes are available here.');
  assert.deepEqual(S.selection.summary({ mode: 'selected', ids: TEN, withheld: 0 }), { mode: 'selected', shown: 10, saved: 10, text: '' });
  assert.equal(S.DYNAMIC_COPY.summary(10, 56), '10 of 56 selected');
});

test('the settings controller saves a dynamic value and accepts the effective view', () => {
  const sent = []; let n = 0;
  const s = S.createSettings({ declaration, declarationSha256: DIGEST, timers: timers(),
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d9f' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  s.start();
  const read = sent[0];
  s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 0, values: { groupBy: 'pickupDate', carClasses: { mode: 'all' } }, personalKeys: [] });
  assert.equal(s.set('carClasses', { mode: 'selected', ids: TEN }), true);
  const save = sent[sent.length - 1];
  assert.equal(save.type, 'rlab.page.settings.set');
  assert.deepEqual(save.payload.values, { carClasses: { mode: 'selected', ids: TEN } });
  s.receive('rlab.host.settings.ack', { requestId: save.id, declarationSha256: DIGEST, revision: 1, values: { groupBy: 'pickupDate', carClasses: { mode: 'selected', ids: TEN, withheld: 0 } }, personalKeys: ['carClasses'] });
  assert.equal(s.hasUnsaved(), false);
  assert.equal(s.set('carClasses', { mode: 'selected', ids: [] }), false);
  assert.ok(read);
});

// Independent review of order 06, finding 2 (G7): the controller compares the saved view and an edit
// in one form, so an identical concurrent selection is not a conflict and a pending view has no NaN.
function controller() {
  const sent = []; const views = []; let n = 0;
  const s = S.createSettings({ declaration, declarationSha256: DIGEST, timers: timers(),
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4daf' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; },
    onView: v => views.push(JSON.parse(JSON.stringify(v))) });
  s.start();
  s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 0, values: { groupBy: 'pickupDate', carClasses: { mode: 'all' } }, personalKeys: [] });
  const stale = m => s.receive('rlab.host.settings.refused', { requestId: m.id, code: 'settings.stale-revision', message: 'This setting was changed somewhere else.', nextStep: 'Read again.' });
  const reread = (revision, carClasses) => {
    const read = sent.filter(m => m.type === 'rlab.page.settings.read').at(-1);
    assert.ok(read);
    s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision, values: { groupBy: 'pickupDate', carClasses }, personalKeys: ['carClasses'] });
  };
  return { s, sent, views, stale, reread, writes: () => sent.filter(m => m.type !== 'rlab.page.settings.read') };
}

test('G7: the same ten saved on another device first is not a conflict', () => {
  const h = controller();
  h.s.set('carClasses', { mode: 'selected', ids: TEN });
  const save = h.writes().at(-1);
  h.stale(save);
  h.reread(1, { mode: 'selected', ids: TEN, withheld: 0 });
  const view = h.views.at(-1);
  assert.deepEqual(view.conflicts, []);
  assert.equal(h.s.hasUnsaved(), false);
  assert.equal(h.writes().length, 1, 'no extra write');
  assert.deepEqual(view.values.carClasses, { mode: 'selected', ids: TEN, withheld: 0 });
});

test('G7: a replacement is not already applied while the saved view still withholds ids', () => {
  const h = controller();
  h.s.set('carClasses', { mode: 'selected', ids: TEN.slice(0, 8) });
  h.stale(h.writes().at(-1));
  h.reread(1, { mode: 'selected', ids: TEN.slice(0, 8), withheld: 2 });
  assert.deepEqual(h.views.at(-1).conflicts, ['carClasses']);
});

test('G7: keeping withheld ids is not shown as already applied when ids are withheld', () => {
  const h = controller();
  h.s.set('carClasses', { mode: 'selected', ids: TEN.slice(0, 8), keepWithheld: true });
  h.stale(h.writes().at(-1));
  h.reread(1, { mode: 'selected', ids: TEN.slice(0, 8), withheld: 2 });
  assert.deepEqual(h.views.at(-1).conflicts, ['carClasses']);
});

test('G7: "all" and a static field still end saved with no conflict', () => {
  const a = controller();
  a.s.set('carClasses', { mode: 'all' });
  a.stale(a.writes().at(-1));
  a.reread(1, { mode: 'all' });
  assert.deepEqual(a.views.at(-1).conflicts, []);
  const h = controller();
  h.s.set('groupBy', 'location');
  h.stale(h.writes().at(-1));
  h.s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 1, values: { groupBy: 'location', carClasses: { mode: 'all' } }, personalKeys: ['groupBy'] });
  assert.deepEqual(h.views.at(-1).conflicts, []);
  assert.equal(h.s.hasUnsaved(), false);
});

test('G7: a pending selection shows in the effective form and summary has no NaN', () => {
  const h = controller();
  h.s.set('carClasses', { mode: 'selected', ids: TEN });
  const pending = h.views.at(-1).values.carClasses;
  assert.deepEqual(pending, { mode: 'selected', ids: TEN, withheld: 0 });
  assert.equal(S.allowed(field, pending, true), true);
  assert.deepEqual(S.selection.summary(pending), { mode: 'selected', shown: 10, saved: 10, text: '' });
  // A view without a withheld count (for example a saved-form value from older page code) is tolerated.
  assert.deepEqual(S.selection.summary({ mode: 'selected', ids: TEN }), { mode: 'selected', shown: 10, saved: 10, text: '' });
  // Keeping withheld ids carries the current count into the pending view.
  const k = controller();
  k.s.set('carClasses', { mode: 'selected', ids: TEN.slice(0, 8) });
  k.s.receive('rlab.host.settings.ack', { requestId: k.writes().at(-1).id, declarationSha256: DIGEST, revision: 1, values: { groupBy: 'pickupDate', carClasses: { mode: 'selected', ids: TEN.slice(0, 6), withheld: 2 } }, personalKeys: ['carClasses'] });
  k.s.set('carClasses', { mode: 'selected', ids: TEN.slice(0, 5), keepWithheld: true });
  assert.deepEqual(k.views.at(-1).values.carClasses, { mode: 'selected', ids: TEN.slice(0, 5), withheld: 2 });
});
