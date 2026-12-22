"""Page settings 1.1.0 dynamic lists: declaration, negotiation, values, catalog paging and the package path.

Synthetic only: 56 invented car classes C01 to C56, invented viewers and sessions. Offline structural
checks (declaration, value shape, catalog id pattern) are tested separately from the host's online
decision about which items a viewer may see, which the reference functions take as an explicit
`visible` set. Contract: extensions/page-settings-1.0/CONTRACT.md section 8.
"""
import copy
import importlib.util
import json
import pathlib
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / 'fixtures' / 'page-settings'
FIX = BASE / 'dynamic-list'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r = load('rlab_for_dynamic', ROOT / 'tools' / 'rlab.py')
ps = load('page_settings_dynamic_under_test', ROOT / 'tools' / 'page_settings.py')
CAT = 'com.ratehighway.utilization4.car-classes'
SESSION = '9775fc86-408c-4a1e-94e0-737a654b5506'
OTHER_SESSION = '1f0e2d3c-4b5a-4968-8776-655443322110'
SECRET = b'synthetic-host-secret-for-tests-only'
TEN = ['C56', 'C03', 'C11', 'C07', 'C42', 'C19', 'C01', 'C30', 'C25', 'C14']


def fx(name, folder=FIX):
    return json.loads((folder / name).read_text(encoding='utf-8'))


GRID = fx('utilization-grid.declaration.json')
FIELD = GRID['fields'][1]
CATALOG = fx('catalog-c01-c56.json')['items']
ALL_IDS = {i['id'] for i in CATALOG}
HOSTS = {'none': None, 'unavailable': fx('host-advertisement.disabled.json', BASE),
         'supported-1.0': fx('host-advertisement.synthetic-enabled.json', BASE),
         'supported-1.1-no-catalog': fx('host-advertisement.synthetic-1.1-no-catalog.json'),
         'supported-dynamic': fx('host-advertisement.synthetic-dynamic.json')}


def outcome(declaration, advertisement):
    try:
        return ps.negotiate(declaration, advertisement)
    except ps.SettingsInvalid as e:
        return e.code


def message(kind, sequence, payload, n=1, session=SESSION):
    return {'protocolVersion': '0.2', 'type': kind, 'id': '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d6f%02d' % n,
            'timestamp': '2026-12-21T09:00:00Z', 'sessionId': session, 'sequence': sequence, 'payload': payload}


def context(**change):
    c = {'session': SESSION, 'declaration': ps.digest(GRID), 'key': 'carClasses', 'viewer': 'member-guid-a'}
    c.update(change)
    return c


class Catalogs(unittest.TestCase):
    def test_registry_names_only_the_unadvertised_utilization4_adapter(self):
        self.assertEqual(sorted(ps.catalogs()), [CAT])
        entry = ps.catalogs()[CAT]
        self.assertEqual(entry['status'], 'unadvertised')
        self.assertEqual(entry['idPattern'], '^[A-Z0-9]{1,8}$')
        for forbidden in ('url', 'query', 'tenant', 'member', 'resolver', 'endpoint'):
            self.assertNotIn(forbidden, entry)

    def test_no_example_host_advertises_dynamic_lists(self):
        for path in (ROOT / 'examples' / 'host-capabilities.json', BASE / 'host-advertisement.disabled.json'):
            doc = json.loads(path.read_text(encoding='utf-8'))
            self.assertNotIn('dynamicLists', doc.get('pageSettings', doc))


class Declarations(unittest.TestCase):
    def test_every_fixture_matches_expected(self):
        expected = fx('expected.json')['fixtures']
        for name, cases in expected.items():
            declaration = fx(name)
            for host, want in cases.items():
                hosts = HOSTS if host == 'any' else {host: HOSTS[host]}
                for label, advertisement in hosts.items():
                    with self.subTest(fixture=name, host=label):
                        self.assertEqual(outcome(declaration, advertisement), want)

    def test_unapproved_or_early_host_advertisement_is_refused(self):
        bad = fx('host-advertisement.unapproved-catalog.json')
        self.assertEqual(outcome(GRID, bad), 'RL007')
        early = copy.deepcopy(HOSTS['supported-dynamic']); early['version'] = '1.0.0'
        self.assertEqual(outcome(GRID, early), 'RL007')
        self.assertEqual(outcome({'version': '1.0.0', 'required': False, 'fields': [
            {'key': 'a', 'label': 'A', 'type': 'boolean', 'initial': True}]}, bad), 'RL007')

    def test_errors_carry_code_message_and_next_step(self):
        for name in ('unknown-catalog.declaration.json', 'version-1.0.declaration.json',
                     'initial-selected.declaration.json', 'five-lists.declaration.json'):
            with self.subTest(name=name):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_declaration(fx(name))
                self.assertTrue(c.exception.message and c.exception.next_step and c.exception.path)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.negotiate(fx('utilization-grid-required.declaration.json'), HOSTS['supported-1.1-no-catalog'])
        self.assertEqual(c.exception.code, 'RL028')
        self.assertIn(CAT, c.exception.message)
        self.assertEqual(c.exception.next_step, ps.NEXT_STEPS['RL028'])

    def test_four_lists_pass_five_fail(self):
        four = copy.deepcopy(fx('five-lists.declaration.json')); four['fields'] = four['fields'][:4]
        self.assertTrue(ps.check_declaration(four).startswith('sha256:'))

    def test_max_items_bounds(self):
        for n, ok in ((1, True), (100, True), (0, False), (101, False)):
            d = copy.deepcopy(GRID); d['fields'][1]['maxItems'] = n
            with self.subTest(maxItems=n):
                self.assertEqual(outcome(d, None), 'visit-only' if ok else 'RL020')

    def test_static_enum_limits_unchanged(self):
        def enum_decl(n):
            return {'version': '1.1.0', 'required': False, 'fields': [{'key': 'e', 'label': 'E', 'type': 'enum',
                    'options': [{'value': 'v%d' % i, 'label': 'V%d' % i} for i in range(n)], 'initial': 'v0'}]}
        self.assertTrue(ps.check_declaration(enum_decl(32)).startswith('sha256:'))
        self.assertEqual(outcome(enum_decl(33), None), 'RL020')
        thirty_three = {'version': '1.1.0', 'required': False, 'fields': [
            {'key': 'k%02d' % i, 'label': 'K %d' % i, 'type': 'boolean', 'initial': True} for i in range(33)]}
        self.assertEqual(outcome(thirty_three, None), 'RL021')

    def test_1_0_declarations_and_binding_are_unchanged(self):
        fleet = fx('fleet-outlook.declaration.json', BASE)
        self.assertEqual(outcome(fleet, HOSTS['supported-1.0']), 'enabled')
        self.assertEqual(outcome(fleet, HOSTS['supported-dynamic']), 'enabled')
        b10, d10 = ps.admission_binding(ps.digest(fleet), 'com.example.p', '1.0.0', 'a' * 64, 'b' * 64, {})
        self.assertEqual(b10['contractVersion'], '1.0.0')
        b11, d11 = ps.admission_binding(ps.digest(GRID), 'com.example.p', '1.0.0', 'a' * 64, 'b' * 64, {},
                                        contract_version=GRID['version'])
        self.assertEqual(b11['contractVersion'], '1.1.0')
        self.assertNotEqual(d10, d11)

    def test_dynamic_list_declaration_digest_covers_catalog(self):
        other = copy.deepcopy(GRID); other['fields'][1]['maxItems'] = 99
        self.assertNotEqual(ps.digest(GRID), ps.digest(other))


class Values(unittest.TestCase):
    def test_valid_and_invalid_offline_values(self):
        values = fx('values.json')
        for name, value in values['valid'].items():
            with self.subTest(valid=name):
                ps.check_values(GRID, {'carClasses': value})
        for name, value in values['invalid'].items():
            with self.subTest(invalid=name):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_values(GRID, {'carClasses': value})
                self.assertEqual(c.exception.code, 'settings.invalid-value')
        for name, value in values['invalidEffective'].items():
            if name == 'about':
                continue
            with self.subTest(invalid_effective=name):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_values(GRID, {'carClasses': value}, effective=True)
                self.assertEqual(c.exception.code, 'settings.invalid-value')

    def test_non_text_ids_are_refused_not_crashed(self):
        """Review finding 1: a list or object id is refused with the stable code on every path."""
        values = fx('values.json')
        for name in ('id-is-list', 'id-is-object'):
            self.assertIn(name, values['invalid'])
            self.assertIn(name, values['invalidEffective'])
            self.assertFalse(ps.dynamic_value_ok(FIELD, values['invalid'][name]))
            self.assertFalse(ps.dynamic_value_ok(FIELD, values['invalidEffective'][name], effective=True))

    def test_effective_form_is_distinct_from_saved_form(self):
        shown = {'mode': 'selected', 'ids': TEN[:8], 'withheld': 2}
        self.assertTrue(ps.dynamic_value_ok(FIELD, shown, effective=True))
        self.assertFalse(ps.dynamic_value_ok(FIELD, shown))
        self.assertTrue(ps.dynamic_value_ok(FIELD, {'mode': 'selected', 'ids': [], 'withheld': 10}, effective=True))
        self.assertFalse(ps.dynamic_value_ok(FIELD, {'mode': 'selected', 'ids': TEN}, effective=True))
        over = {'mode': 'selected', 'ids': ['X%03d' % i for i in range(99)], 'withheld': 2}
        self.assertFalse(ps.dynamic_value_ok(FIELD, over, effective=True))

    def test_one_hundred_fits_one_record_and_effective_ceiling(self):
        full = {'mode': 'selected', 'ids': ['X%07d' % i for i in range(100)]}
        size = ps.check_value_size({'carClasses': full})
        self.assertLess(size, ps.MAX_VALUE_BYTES)
        four = copy.deepcopy(fx('five-lists.declaration.json')); four['fields'] = four['fields'][:4]
        view = {f['key']: dict(full, withheld=0) for f in four['fields']}
        ps.check_values(four, view, partial=False, limit=ps.MAX_EFFECTIVE_BYTES, effective=True)


class TenOfFiftySix(unittest.TestCase):
    """A viewer pages the 56-class catalog, selects ten including C56 in a custom order, returns on
    another device and sees the same ten in that order; a second viewer keeps a separate selection."""

    def page_all(self, ctx, search='', size=20):
        seen, cursor, pages = [], None, 0
        while True:
            items, cursor, total = ps.catalog_page(CATALOG, ctx, SECRET, search=search, cursor=cursor, page_size=size)
            seen += items; pages += 1
            if cursor is None:
                return seen, pages, total

    def test_catalog_is_larger_than_one_answer(self):
        items, nxt, total = ps.catalog_page(CATALOG, context(), SECRET)
        self.assertEqual((len(items), total), (50, 56))
        self.assertIsNotNone(nxt)
        rest, last, _ = ps.catalog_page(CATALOG, context(), SECRET, cursor=nxt)
        self.assertEqual([i['id'] for i in rest], ['C%02d' % i for i in range(51, 57)])
        self.assertIsNone(last)
        seen, pages, total = self.page_all(context())
        self.assertEqual((len(seen), pages, total), (56, 3, 56))

    def test_search_keeps_paging_bound_and_counts_matches(self):
        items, nxt, total = ps.catalog_page(CATALOG, context(), SECRET, search='c5', page_size=3)
        self.assertEqual(total, 7)  # C50 to C56; C05 does not contain c5
        self.assertEqual([i['id'] for i in items], ['C50', 'C51', 'C52'])
        with self.assertRaises(ps.SettingsInvalid) as c:  # same cursor, different search
            ps.catalog_page(CATALOG, context(), SECRET, search='c4', cursor=nxt, page_size=3)
        self.assertEqual(c.exception.code, 'settings.cursor-invalid')

    def test_cursor_from_another_context_is_refused(self):
        _, nxt, _ = ps.catalog_page(CATALOG, context(), SECRET, page_size=10)
        for change in ({'session': OTHER_SESSION}, {'viewer': 'member-guid-b'}, {'key': 'otherList'},
                       {'declaration': 'sha256:' + '0' * 64}):
            with self.subTest(change=change):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.catalog_page(CATALOG, context(**change), SECRET, cursor=nxt, page_size=10)
                self.assertEqual(c.exception.code, 'settings.cursor-invalid')
        raw, mac = nxt.split('.')
        forged = 'NDA.' + mac  # offset 40 with the MAC of offset 10
        for bad in (forged, 'garbage', raw + '.' + '0' * 32):
            with self.subTest(cursor=bad):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.catalog_page(CATALOG, context(), SECRET, cursor=bad, page_size=10)
                self.assertEqual(c.exception.code, 'settings.cursor-invalid')

    def test_select_ten_reopen_and_second_viewer(self):
        seen, _, _ = self.page_all(context())
        visible = {'carClasses': {i['id'] for i in seen}}
        self.assertIn('C56', visible['carClasses'])
        empty = {'revision': 0, 'personal': {}, 'defaults': {}}
        a = ps.apply_change(empty, 'rlab.page.settings.set',
                            {'baseRevision': 0, 'values': {'carClasses': {'mode': 'selected', 'ids': TEN}}},
                            GRID, visible)
        self.assertEqual(a['personal']['carClasses'], {'mode': 'selected', 'ids': TEN})
        # Another device: a new session reads the same stored record; order is kept.
        view = ps.effective(a, GRID, visible)
        self.assertEqual(view['carClasses'], {'mode': 'selected', 'ids': TEN, 'withheld': 0})
        ps.check_values(GRID, view, partial=False, limit=ps.MAX_EFFECTIVE_BYTES, effective=True)
        # Second viewer on the same page has an independent record and inherits the default.
        b = copy.deepcopy(empty)
        self.assertEqual(ps.effective(b, GRID, visible)['carClasses'], {'mode': 'all'})
        b = ps.apply_change(b, 'rlab.page.settings.set',
                            {'baseRevision': 0, 'values': {'carClasses': {'mode': 'selected', 'ids': ['C02']}}},
                            GRID, visible)
        self.assertEqual(ps.effective(a, GRID, visible)['carClasses']['ids'], TEN)
        # Publisher defaults change; explicit choices survive, untouched viewers follow.
        a2 = dict(a, defaults={'carClasses': {'mode': 'selected', 'ids': ['C10', 'C20']}})
        self.assertEqual(ps.effective(a2, GRID, visible)['carClasses']['ids'], TEN)
        fresh = {'revision': 0, 'personal': {}, 'defaults': a2['defaults']}
        self.assertEqual(ps.effective(fresh, GRID, visible)['carClasses']['ids'], ['C10', 'C20'])
        # Reset this field: back to the publisher default.
        a3 = ps.apply_change(a2, 'rlab.page.settings.unset', {'baseRevision': 1, 'keys': ['carClasses']}, GRID)
        self.assertNotIn('carClasses', a3['personal'])
        self.assertEqual(ps.effective(a3, GRID, visible)['carClasses']['ids'], ['C10', 'C20'])
        # Reset the whole page view.
        a4 = ps.apply_change(a3, 'rlab.page.settings.reset', {'baseRevision': 2}, GRID)
        self.assertEqual(a4['personal'], {})

    def test_all_includes_future_additions(self):
        state = ps.apply_change({'revision': 0, 'personal': {}, 'defaults': {}}, 'rlab.page.settings.set',
                                {'baseRevision': 0, 'values': {'carClasses': {'mode': 'all'}}},
                                GRID, {'carClasses': ALL_IDS})
        self.assertEqual(ps.effective(state, GRID, {'carClasses': ALL_IDS | {'C57'}})['carClasses'], {'mode': 'all'})

    def test_changed_availability_never_deletes_saved_choices(self):
        state = {'revision': 1, 'personal': {'carClasses': {'mode': 'selected', 'ids': TEN}}, 'defaults': {}}
        eight = ALL_IDS - {'C42', 'C07'}
        view = ps.effective(state, GRID, {'carClasses': eight})['carClasses']
        self.assertEqual(view, {'mode': 'selected', 'ids': [i for i in TEN if i not in ('C42', 'C07')], 'withheld': 2})
        none = ps.effective(state, GRID, {'carClasses': set()})['carClasses']
        self.assertEqual(none, {'mode': 'selected', 'ids': [], 'withheld': 10})
        self.assertEqual(ps.effective(state, GRID, {'carClasses': ALL_IDS})['carClasses']['ids'], TEN)
        self.assertEqual(state['personal']['carClasses']['ids'], TEN)

    def test_unavailable_addition_is_refused_atomically(self):
        state = {'revision': 1, 'personal': {'carClasses': {'mode': 'selected', 'ids': TEN}, 'groupBy': 'location'},
                 'defaults': {}}
        before = copy.deepcopy(state)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.apply_change(state, 'rlab.page.settings.set',
                            {'baseRevision': 1, 'values': {'groupBy': 'pickupDate',
                                                           'carClasses': {'mode': 'selected', 'ids': ['C01', 'C57']}}},
                            GRID, {'carClasses': ALL_IDS})
        self.assertEqual(c.exception.code, 'settings.choice-unavailable')
        self.assertEqual(state, before)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.apply_change(state, 'rlab.page.settings.set',
                            {'baseRevision': 1, 'values': {'carClasses': {'mode': 'all'}}}, GRID, None)
        self.assertEqual(c.exception.code, 'settings.catalog-unavailable')

    def test_replacement_and_keep_withheld_are_distinct(self):
        state = {'revision': 1, 'personal': {'carClasses': {'mode': 'selected', 'ids': TEN}}, 'defaults': {}}
        visible = {'carClasses': ALL_IDS - {'C42', 'C07'}}
        kept = ps.apply_change(state, 'rlab.page.settings.set', {'baseRevision': 1, 'values': {
            'carClasses': {'mode': 'selected', 'ids': ['C02', 'C56'], 'keepWithheld': True}}}, GRID, visible)
        self.assertEqual(kept['personal']['carClasses']['ids'], ['C02', 'C56', 'C07', 'C42'])
        self.assertEqual(ps.effective(kept, GRID, visible)['carClasses'],
                         {'mode': 'selected', 'ids': ['C02', 'C56'], 'withheld': 2})
        replaced = ps.apply_change(state, 'rlab.page.settings.set', {'baseRevision': 1, 'values': {
            'carClasses': {'mode': 'selected', 'ids': ['C02', 'C56']}}}, GRID, visible)
        self.assertEqual(replaced['personal']['carClasses'], {'mode': 'selected', 'ids': ['C02', 'C56']})
        self.assertNotIn('keepWithheld', kept['personal']['carClasses'])

    def test_stale_revision_still_refused(self):
        state = {'revision': 2, 'personal': {}, 'defaults': {}}
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.apply_change(state, 'rlab.page.settings.set', {'baseRevision': 1, 'values': {
                'carClasses': {'mode': 'all'}}}, GRID, {'carClasses': ALL_IDS})
        self.assertEqual(c.exception.code, 'settings.stale-revision')


class Messages(unittest.TestCase):
    session = {'sessionId': SESSION, 'lastSequence': 2, 'declarationSha256': ps.digest(GRID)}

    def page(self, payload, n=1):
        return ps.check_page_message(message('rlab.page.settings.catalog', 3, dict(
            {'declarationSha256': ps.digest(GRID)}, **payload), n), GRID, self.session)

    def refused(self, payload, code):
        with self.assertRaises(ps.SettingsInvalid) as c:
            self.page(payload)
        self.assertEqual(c.exception.code, code, payload)

    def test_catalog_request(self):
        self.assertEqual(self.page({'key': 'carClasses'}), 'rlab.page.settings.catalog')
        self.page({'key': 'carClasses', 'search': 'C5', 'pageSize': 100, 'cursor': 'MTA.' + 'a' * 32})
        for extra in ({'url': 'https://example.com'}, {'tenant': 'org-b'}, {'siteId': 'site-b'},
                      {'member': 'guid-b'}, {'query': 'x'}, {'resolver': 'f'}):
            with self.subTest(extra=extra):
                self.refused(dict({'key': 'carClasses'}, **extra), 'settings.malformed')
        self.refused({'key': 'groupBy'}, 'settings.unknown-key')
        self.refused({'key': 'nope'}, 'settings.unknown-key')
        self.refused({'key': 'carClasses', 'search': 'x' * 41}, 'settings.malformed')
        self.refused({'key': 'carClasses', 'search': '<b>'}, 'settings.malformed')
        self.refused({'key': 'carClasses', 'pageSize': 101}, 'settings.malformed')
        self.refused({'key': 'carClasses', 'cursor': 'not a cursor!'}, 'settings.malformed')

    def test_set_with_ten_and_with_one_hundred_and_one(self):
        ok = message('rlab.page.settings.set', 3, {'declarationSha256': ps.digest(GRID), 'baseRevision': 0,
                     'values': {'carClasses': {'mode': 'selected', 'ids': TEN}}})
        self.assertEqual(ps.check_page_message(ok, GRID, self.session), 'rlab.page.settings.set')
        bad = copy.deepcopy(ok); bad['payload']['values']['carClasses']['ids'] = ['X%03d' % i for i in range(101)]
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_page_message(bad, GRID, self.session)
        self.assertEqual(c.exception.code, 'settings.invalid-value')

    def host_reply(self, **change):
        payload = {'requestId': '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d6f01', 'declarationSha256': ps.digest(GRID),
                   'key': 'carClasses', 'catalog': CAT, 'catalogVersion': '1.0.0', 'items': CATALOG[:50],
                   'nextCursor': 'NTA.' + 'b' * 32, 'total': 56}
        payload.update(change)
        return message('rlab.host.settings.catalog', 3, payload, 2)

    def test_catalog_reply(self):
        self.assertEqual(ps.check_host_message(self.host_reply(), GRID, self.session), 'rlab.host.settings.catalog')
        for change in ({'items': CATALOG * 2}, {'items': [{'id': '*CAR', 'label': 'x'}]},
                       {'items': [{'id': 'C01', 'label': '<script>'}]}, {'items': CATALOG[:2] + CATALOG[:1]},
                       {'catalogVersion': '9.0.0'}, {'total': 3}, {'key': 'groupBy'}, {'nextCursor': 'a b'},
                       {'items': [{'id': 'C01', 'label': 'x', 'tenant': 'org-b'}]}):
            with self.subTest(change=list(change)):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_host_message(self.host_reply(**change), GRID, self.session)
                self.assertEqual(c.exception.code, 'settings.malformed')
        stale = self.host_reply(declarationSha256='sha256:' + '0' * 64)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_host_message(stale, GRID, self.session)
        self.assertEqual(c.exception.code, 'settings.session-mismatch')
        other = self.host_reply(); other['sessionId'] = OTHER_SESSION
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_host_message(other, GRID, self.session)
        self.assertEqual(c.exception.code, 'settings.session-mismatch')

    def test_catalog_request_fixture_cases(self):
        """The requests the browser reader refuses to send are the ones the reference refuses."""
        requests = fx('catalog-requests.json')
        for n, extra in enumerate(requests['valid'], 1):
            with self.subTest(valid=extra):
                self.assertEqual(self.page(dict(extra, key='carClasses'), n), 'rlab.page.settings.catalog')
        for name, extra in requests['invalid'].items():
            with self.subTest(invalid=name):
                self.refused(dict(extra, key='carClasses'), 'settings.malformed')

    def test_catalog_reply_fixture_cases(self):
        """Reader follow-up: the same replies the browser reader must ignore, refused by the reference."""
        replies = fx('catalog-replies.json')
        base = dict(replies['valid'], requestId='0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d6f01',
                    declarationSha256=ps.digest(GRID))
        self.assertEqual(ps.check_host_message(message('rlab.host.settings.catalog', 3, base, 2), GRID,
                                               self.session), 'rlab.host.settings.catalog')
        for name, label in replies['validLabels'].items():
            if name == 'about':
                continue
            with self.subTest(valid_label=name):
                ok = dict(base, items=[{'id': 'C01', 'label': label}])
                self.assertEqual(ps.check_host_message(message('rlab.host.settings.catalog', 3, ok, 2), GRID,
                                                       self.session), 'rlab.host.settings.catalog')
        self.assertIn('catalog-version-changed', replies['invalid'])
        self.assertIn('id-number', replies['invalid'])
        for name, case in replies['invalid'].items():
            payload = dict(base, **case.get('set', {}))
            if 'remove' in case:
                del payload[case['remove']]
            with self.subTest(case=name):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_host_message(message('rlab.host.settings.catalog', 3, payload, 2), GRID, self.session)
                self.assertEqual(c.exception.code, case['code'])

    def test_hydrate_carries_the_effective_form(self):
        def hydrate(value):
            return message('rlab.host.settings.hydrate', 3, {'declarationSha256': ps.digest(GRID), 'revision': 1,
                           'values': {'groupBy': 'pickupDate', 'carClasses': value}, 'personalKeys': ['carClasses']})
        ps.check_host_message(hydrate({'mode': 'selected', 'ids': TEN[:8], 'withheld': 2}), GRID, self.session)
        ps.check_host_message(hydrate({'mode': 'all'}), GRID, self.session)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_host_message(hydrate({'mode': 'selected', 'ids': TEN}), GRID, self.session)
        self.assertEqual(c.exception.code, 'settings.invalid-value')

    def test_runtime_codes_have_plain_text(self):
        for code in ('settings.choice-unavailable', 'settings.cursor-invalid', 'settings.catalog-unavailable'):
            text, step = ps.RUNTIME[code]
            self.assertTrue(text.endswith('.') and step.endswith('.'))


class ReviewFixes(unittest.TestCase):
    """Independent review of order 06, findings 1, 3, 4 and 6."""

    def test_rl021_next_step_names_both_limits(self):
        """Re-review of 7f95811: the RL021 next step matches CONTRACT.md section 6."""
        self.assertIn('32 settings or fewer', ps.NEXT_STEPS['RL021'])
        self.assertIn('at most 4 dynamic lists', ps.NEXT_STEPS['RL021'])

    def test_set_and_hydrate_messages_refuse_non_text_ids(self):
        session = {'sessionId': SESSION, 'lastSequence': 2, 'declarationSha256': ps.digest(GRID)}
        for ids in ([['C01']], [{'id': 'C01'}], ['C01', ['C01']]):
            with self.subTest(ids=ids):
                with self.assertRaises(ps.SettingsInvalid) as c:   # page -> host save
                    ps.check_page_message(message('rlab.page.settings.set', 3, {
                        'declarationSha256': ps.digest(GRID), 'baseRevision': 1,
                        'values': {'carClasses': {'mode': 'selected', 'ids': ids}}}), GRID, session)
                self.assertEqual(c.exception.code, 'settings.invalid-value')
                with self.assertRaises(ps.SettingsInvalid) as c:   # host -> page hydrate (effective form)
                    ps.check_host_message(message('rlab.host.settings.hydrate', 3, {
                        'declarationSha256': ps.digest(GRID), 'revision': 1,
                        'values': {'groupBy': 'pickupDate', 'carClasses': {'mode': 'selected', 'ids': ids,
                                                                           'withheld': 0}},
                        'personalKeys': ['carClasses']}), GRID, session)
                self.assertEqual(c.exception.code, 'settings.invalid-value')

    def test_unknown_minor_with_a_dynamic_list_is_refused_and_never_bound(self):
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_declaration(fx('unknown-minor.declaration.json'))
        self.assertEqual(c.exception.code, 'RL024')
        self.assertIn('1.1.0', c.exception.next_step)
        self.assertEqual(ps.KNOWN_VERSION, '1.1.0')
        static = fx('unknown-minor-static-only.declaration.json')
        self.assertIsNotNone(ps.check_declaration(static))
        want = fx('expected.json')['bindingVersion']
        for name, version in want.items():
            if name == 'about':
                continue
            with self.subTest(fixture=name):
                self.assertEqual(ps.binding_version(fx(name)), version or ps.CONTRACT_VERSION)
        for declaration in (None, {}, {'version': '2.0.0'}, {'version': '1.0.9'}, {'version': '1.1'},
                            {'version': '1.9.0', 'fields': []}):
            with self.subTest(declaration=declaration):
                self.assertIn(ps.binding_version(declaration), (ps.CONTRACT_VERSION, ps.KNOWN_VERSION))

    def test_cursor_secret_must_be_strong_and_malformed_macs_refuse(self):
        for weak in (b'', b'k' * 31, 'text-secret-that-is-long-enough-to-pass-32'):
            with self.subTest(secret=weak):
                with self.assertRaises(ValueError):
                    ps.catalog_page(CATALOG, context(), weak, page_size=10)
        _, nxt, _ = ps.catalog_page(CATALOG, context(), SECRET, page_size=10)
        raw, mac = nxt.split('.')
        import base64
        plus = base64.urlsafe_b64encode(b'+10').decode('ascii').rstrip('=') + '.' + mac
        padded = base64.urlsafe_b64encode(b'010').decode('ascii').rstrip('=') + '.' + mac
        for bad in (raw + '.' + '\u00e9' * 32, plus, padded, raw + '.'):
            with self.subTest(cursor=bad):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.catalog_page(CATALOG, context(), SECRET, cursor=bad, page_size=10)
                self.assertEqual(c.exception.code, 'settings.cursor-invalid')
        items, _, _ = ps.catalog_page(CATALOG, context(), SECRET, cursor=nxt, page_size=10)
        self.assertEqual(items[0]['id'], 'C11')

    def test_publisher_default_never_reports_withheld(self):
        four = {'mode': 'selected', 'ids': ['C01', 'C02', 'C03', 'C04']}
        visible = {'carClasses': {'C01', 'C03'}}
        state = {'revision': 1, 'personal': {}, 'defaults': {'carClasses': four}}
        self.assertEqual(ps.effective(state, GRID, visible)['carClasses'],
                         {'mode': 'selected', 'ids': ['C01', 'C03'], 'withheld': 0})
        own = {'revision': 2, 'personal': {'carClasses': four}, 'defaults': {}}
        self.assertEqual(ps.effective(own, GRID, visible)['carClasses'],
                         {'mode': 'selected', 'ids': ['C01', 'C03'], 'withheld': 2})


class PackagePath(unittest.TestCase):
    """The ordinary 0.5 package with the grid declaration, through the 0.5 and published 0.4 checkers."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.built = {}
        for required in (False, True):
            maker = load('make_grid_page_%s' % required, BASE / 'make_fleet_outlook_page.py')
            maker.declaration = lambda required=True: dict(copy.deepcopy(GRID), required=required)
            cls.built[required] = maker.build(pathlib.Path(cls.tmp.name) / str(required), required=required)
        cls.r04 = load('rlab_published_04_dyn', ROOT.parent / 'browser-0.4' / 'tools' / 'rlab.py')
        cls.host04 = r.load_json(ROOT.parent / 'browser-0.4' / 'examples' / 'host-capabilities.json')
        cls.host05 = r.load_json(ROOT / 'examples' / 'host-capabilities.json')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def host(self, advertisement):
        h = copy.deepcopy(self.host05)
        h.pop('pageSettings', None)
        if advertisement is not None:
            h['pageSettings'] = advertisement
        return h

    def test_package_and_source_carry_the_same_declaration(self):
        built = self.built[True]
        with zipfile.ZipFile(built['package']) as z:
            m = json.loads(z.read('rlab-page.json'))
        self.assertEqual(m['pageSettings']['fields'][1]['type'], 'dynamicList')
        with zipfile.ZipFile(built['sourceZip']) as z:
            self.assertEqual(json.loads(z.read('rlab-page.json')), m)
        self.assertEqual(built['declarationSha256'], ps.digest(m['pageSettings']))

    def test_outcomes_through_the_05_checker(self):
        expected = fx('expected.json')['fixtures']
        for required, name in ((False, 'utilization-grid.declaration.json'),
                               (True, 'utilization-grid-required.declaration.json')):
            for label, advertisement in HOSTS.items():
                with self.subTest(required=required, host=label):
                    result = r.validate(self.built[required]['package'], self.host(advertisement))
                    want = expected[name][label]
                    if want.startswith('RL'):
                        self.assertEqual(result['status'], 'invalid')
                        self.assertEqual(result['errors'][0]['code'], want)
                    else:
                        self.assertEqual(result['status'], 'offline-passed', result['errors'])
                        self.assertEqual(result['pageSettings']['outcome'], want)

    def test_published_04_checker_refuses_the_dynamic_page(self):
        for built in self.built.values():
            for host in (self.host04, None):
                with self.subTest(required=built['required'], host=host is not None):
                    result = self.r04.validate(built['package'], host)
                    want = fx('expected.json')['publishedChecker04']
                    self.assertEqual(result['status'], 'invalid')
                    self.assertEqual((result['errors'][0]['code'], result['errors'][0]['path']),
                                     (want['code'], want['path']))


if __name__ == '__main__':
    unittest.main()
