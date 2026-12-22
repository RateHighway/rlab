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
const CAT = 'com.ratehighway.utilization4.car-classes';
const replies = JSON.parse(fs.readFileSync(path.join(FIX, 'catalog-replies.json'), 'utf8'));

function timers() { const jobs = new Map(); let n = 1; return { set: (fn) => { jobs.set(n, fn); return n++; }, clear: id => jobs.delete(id), fire() { for (const [id, fn] of [...jobs]) { jobs.delete(id); fn(); } } }; }

test('saved and effective forms are checked separately', () => {
  for (const [name, v] of Object.entries(values.valid)) assert.equal(S.allowed(field, v), true, name);
  // The SDK knows each approved catalog's id rule, so every invalid saved value is refused.
  for (const [name, v] of Object.entries(values.invalid)) assert.equal(S.allowed(field, v), false, name);
  for (const [name, v] of Object.entries(values.invalidEffective)) if (name !== 'about') assert.equal(S.allowed(field, v, true), false, name);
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
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'groupBy', catalog: CAT, catalogVersion: '1.0.0', items, nextCursor: next, total: 56 }), false);
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'carClasses', catalog: CAT, catalogVersion: '1.0.0', items, nextCursor: next, total: 56, tenant: 'org-b' }), false);
    assert.equal(reader.receive('rlab.host.settings.catalog', { requestId: req.id, declarationSha256: DIGEST, key: 'carClasses', catalog: CAT, catalogVersion: '1.0.0', items, nextCursor: next, total: 56 }), true);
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

// Reader follow-up (order 06, December 21): a catalog reply must answer a pending request for the
// declared catalog and its approved version, with text ids that match the catalog's id rule.
const CATALOG_FILE = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'catalogs', 'dynamic-list-catalogs-1.0.json'), 'utf8'));

test('the SDK catalog table matches the approved catalog registry', () => {
  assert.deepEqual(Object.keys(S.CATALOGS).sort(), Object.keys(CATALOG_FILE.catalogs).sort());
  for (const [id, c] of Object.entries(CATALOG_FILE.catalogs)) {
    assert.equal(S.CATALOGS[id].version, c.version, id);
    assert.equal(S.CATALOGS[id].idPattern.source, c.idPattern, id);
  }
  const other = JSON.parse(JSON.stringify(declaration)); other.fields[1].catalog = 'com.example.other.catalog';
  assert.throws(() => S.createCatalogReader({ declaration: other, declarationSha256: DIGEST, key: 'carClasses', send: () => null }), /settings\.catalog-unavailable/);
});

function pendingReader() {
  const t = timers(); const sent = []; let n = 0;
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4dbf' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  let settled = 0; let result = null;
  const p = reader.load({ pageSize: 20 }).then(r => { settled++; result = r; }, () => { settled++; });
  const req = sent.at(-1);
  const valid = () => Object.assign(JSON.parse(JSON.stringify(replies.valid)), { requestId: req.id, declarationSha256: DIGEST });
  return { reader, req, valid, p, state: () => ({ settled, result }) };
}

test('reader follow-up: version 9.0.0 and a numeric id are ignored, then the valid reply succeeds once', async () => {
  const h = pendingReader();
  const version = Object.assign(h.valid(), { catalogVersion: '9.0.0' });
  assert.equal(h.reader.receive('rlab.host.settings.catalog', version), false);
  assert.equal(h.reader.pending(), 1);
  const numeric = Object.assign(h.valid(), { items: [{ id: 17, label: 'C01' }] });
  assert.equal(h.reader.receive('rlab.host.settings.catalog', numeric), false);
  assert.equal(h.reader.pending(), 1);
  assert.equal(h.reader.receive('rlab.host.settings.catalog', h.valid()), true);
  assert.equal(h.reader.pending(), 0);
  assert.equal(h.reader.receive('rlab.host.settings.catalog', h.valid()), false, 'a second copy is not accepted');
  await h.p;
  assert.equal(h.state().settled, 1);
  assert.equal(h.state().result.items.length, 20);
  assert.equal(h.state().result.items[0].id, 'C01');
});

test('reader follow-up: every invalid reply in the shared fixture leaves the request pending', async () => {
  const h = pendingReader();
  for (const [name, c] of Object.entries(replies.invalid)) {
    const reply = Object.assign(h.valid(), c.set || {});
    if (c.remove) delete reply[c.remove];
    assert.equal(h.reader.receive('rlab.host.settings.catalog', reply), false, name);
    assert.equal(h.reader.pending(), 1, name);
  }
  // Page-side checks the stateless reference cannot make: another request id, more items than asked.
  assert.equal(h.reader.receive('rlab.host.settings.catalog', Object.assign(h.valid(), { requestId: '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4dbf99' })), false);
  assert.equal(h.reader.receive('rlab.host.settings.catalog', Object.assign(h.valid(), { items: catalog.slice(0, 21) })), false);
  assert.equal(h.reader.receive('rlab.host.settings.refused', { requestId: h.req.id, code: 'settings.made-up', message: 'x.', nextStep: 'y.' }), false);
  assert.equal(h.reader.receive('rlab.host.settings.refused', { requestId: h.req.id, code: 'settings.cursor-invalid', message: 'x.', nextStep: 'y.', tenant: 'org-b' }), false);
  assert.equal(h.reader.receive('rlab.host.settings.ack', h.valid()), false, 'another message type');
  assert.equal(h.reader.pending(), 1);
  assert.equal(h.state().settled, 0);
  assert.equal(h.reader.receive('rlab.host.settings.catalog', h.valid()), true);
  await h.p;
  assert.equal(h.state().settled, 1);
});

test('reader follow-up: the controller ignores a refusal with an unknown code and a view with a numeric class id', () => {
  const sent = []; let n = 0;
  const s = S.createSettings({ declaration, declarationSha256: DIGEST, timers: timers(),
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4dcf' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  s.start();
  s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 0, values: { groupBy: 'pickupDate', carClasses: { mode: 'selected', ids: [17], withheld: 0 } }, personalKeys: ['carClasses'] });
  assert.equal(s.state(), 'loading', 'a numeric class id is not a view');
  s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 0, values: { groupBy: 'pickupDate', carClasses: { mode: 'selected', ids: ['c01'], withheld: 0 } }, personalKeys: ['carClasses'] });
  assert.equal(s.state(), 'loading', 'an id outside the catalog rule is not a view');
  s.receive('rlab.host.settings.hydrate', { declarationSha256: DIGEST, revision: 0, values: { groupBy: 'pickupDate', carClasses: { mode: 'all' } }, personalKeys: [] });
  assert.equal(s.state(), 'ready');
  s.set('carClasses', { mode: 'selected', ids: TEN });
  const save = sent.at(-1);
  s.receive('rlab.host.settings.refused', { requestId: save.id, code: 'settings.made-up', message: 'x.', nextStep: 'y.' });
  assert.equal(s.hasUnsaved(), true, 'unknown refusal code ignored; the save is still in flight');
  s.receive('rlab.host.settings.ack', { requestId: save.id, declarationSha256: DIGEST, revision: 1, values: { groupBy: 'pickupDate', carClasses: { mode: 'selected', ids: TEN, withheld: 0 } }, personalKeys: ['carClasses'] });
  assert.equal(s.hasUnsaved(), false);
});

// Re-review of 8de0fb4: the reader never sends a request the host would refuse, and never accepts more
// than 100 items whatever page size was asked for.
const requests = JSON.parse(fs.readFileSync(path.join(FIX, 'catalog-requests.json'), 'utf8'));

test('reader refuses an out-of-range page size, unsafe search or bad cursor without sending', async () => {
  const sent = []; const t = timers(); let n = 0;
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4ddf' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  for (const [name, r] of Object.entries(requests.invalid)) {
    await assert.rejects(reader.load(r), /settings\.malformed/, name);
    assert.equal(sent.length, 0, name);
  }
  assert.equal(reader.pending(), 0);
  for (const r of requests.valid) { reader.load(r).catch(() => {}); }
  assert.equal(sent.length, requests.valid.length);
  for (const m of sent) {
    const p = m.payload;
    assert.ok(p.pageSize === undefined || (Number.isSafeInteger(p.pageSize) && p.pageSize >= 1 && p.pageSize <= 100));
  }
  // Longer search text is cut to 40 characters (code points), never to half a character.
  reader.load({ search: '😀'.repeat(50) }).catch(() => {});
  assert.equal(Array.from(sent.at(-1).payload.search).length, 40);
  assert.equal(sent.at(-1).payload.search, '😀'.repeat(40));
  t.fire();
});

test('reader refuses a reply with more than 100 items even for the largest page size', async () => {
  const sent = []; const t = timers(); let n = 0;
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: (type, payload) => { const id = '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4def' + String(++n).padStart(2, '0'); sent.push({ type, payload, id }); return id; } });
  await assert.rejects(reader.load({ pageSize: 500 }), /settings\.malformed/);
  const p = reader.load({ pageSize: 100 });
  const req = sent.at(-1);
  const base = Object.assign(JSON.parse(JSON.stringify(replies.valid)), { requestId: req.id, declarationSha256: DIGEST });
  const over = Object.assign({}, base, replies.invalid['over-one-hundred-items'].set);
  assert.equal(over.items.length, 101);
  assert.equal(reader.receive('rlab.host.settings.catalog', over), false);
  assert.equal(reader.pending(), 1);
  const hundred = Object.assign({}, base, { items: over.items.slice(0, 100), total: 101 });
  assert.equal(reader.receive('rlab.host.settings.catalog', hundred), true);
  assert.equal((await p).items.length, 100);
});

// Contract wording pass: a label is 1 to 80 Unicode code points on the page, as in the reference.
test('reader counts label length in code points, like the reference', async () => {
  for (const [name, label] of Object.entries(replies.validLabels)) {
    if (name === 'about') continue;
    const h = pendingReader();
    assert.equal(h.reader.receive('rlab.host.settings.catalog', Object.assign(h.valid(), { items: [{ id: 'C01', label }] })), true, name);
    await h.p;
  }
  const h = pendingReader();
  const c = replies.invalid['label-81-code-points'];
  assert.equal(h.reader.receive('rlab.host.settings.catalog', Object.assign(h.valid(), c.set)), false);
  assert.equal(h.reader.pending(), 1);
});

// Re-review of 7f95811: text the host cannot encode as UTF-8 (a lone surrogate) is refused on both sides.
test('reader refuses text with a lone surrogate: search not sent, labels and refusal text not accepted', async () => {
  for (const name of ['label-lone-high-surrogate', 'label-eighty-lone-low-surrogates']) {
    const h = pendingReader();
    const reply = Object.assign(h.valid(), replies.invalid[name].set);
    assert.equal(h.reader.receive('rlab.host.settings.catalog', reply), false, name);
    assert.equal(h.reader.pending(), 1, name);
    assert.equal(h.reader.receive('rlab.host.settings.refused', { requestId: h.req.id, code: 'settings.cursor-invalid', message: 'x\ud800.', nextStep: 'y.' }), false, name + ' refusal');
    assert.equal(h.reader.receive('rlab.host.settings.catalog', h.valid()), true, name);
    await h.p;
  }
  const sent = []; const t = timers();
  const reader = S.createCatalogReader({ declaration, declarationSha256: DIGEST, key: 'carClasses', timers: t,
    send: (type, payload) => { sent.push({ type, payload }); return '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d0f01'; } });
  const r = reader.load(requests.invalid['search-lone-surrogate']);
  assert.equal(sent.length, 0);
  await assert.rejects(r, /settings\.malformed/);
  // A whole pair is a normal character and is still sent.
  reader.load({ search: 'C\ud83d\ude00' }).catch(() => {});
  assert.equal(sent.length, 1);
  t.fire();
});
