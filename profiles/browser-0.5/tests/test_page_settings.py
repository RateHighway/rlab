"""Page settings 1.0: declaration, negotiation, value limits, messages and the ordinary package path."""
import copy
import importlib.util
import json
import pathlib
import struct
import tempfile
import unittest
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'fixtures' / 'page-settings'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r = load('rlab_for_settings', ROOT / 'tools' / 'rlab.py')
ps = load('page_settings_under_test', ROOT / 'tools' / 'page_settings.py')
KEY = ps.CAPABILITY


def png(width, height):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    rows = (b'\x00' + b'\xff' * (width * 3)) * height
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))


MOCKUP, THUMB = png(1600, 900), png(640, 360)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


def field(i, **extra):
    base = {'key': 'k%02d' % i, 'label': 'Setting %d' % i, 'type': 'boolean', 'initial': False}
    base.update(extra)
    return base


def declaration(fields, required=False, **extra):
    d = {'version': '1.0.0', 'required': required, 'fields': fields}
    d.update(extra)
    return d


LONG = ['v%02d' % j + 'x' * 37 for j in range(32)]


def big_declaration():
    """8 ordered-list fields of 32 forty-character options, plus two padding enums."""
    options = [{'value': v, 'label': 'Option %d' % j} for j, v in enumerate(LONG)]
    pad = [{'value': 'a' * n, 'label': 'Pad %d' % n} for n in range(1, 33)]
    fields = [{'key': 'list%d' % i, 'label': 'List %d' % i, 'type': 'enumList', 'options': options,
               'maxItems': 32, 'initial': []} for i in range(8)]
    fields += [{'key': 'padOne', 'label': 'Pad one', 'type': 'enum', 'options': pad, 'initial': 'a'},
               {'key': 'padTwo', 'label': 'Pad two', 'type': 'enum', 'options': pad, 'initial': 'a'}]
    return declaration(fields)


SESSION = '9775fc86-408c-4a1e-94e0-737a654b5506'


def host_message(kind, sequence, payload, n=1):
    return {'protocolVersion': '0.2', 'type': kind, 'id': '0b6f9c1e-3a2d-4c5b-9e8f-1a2b3c4d5f%02d' % n,
            'timestamp': '2026-12-05T09:00:00Z', 'sessionId': SESSION, 'sequence': sequence, 'payload': payload}


def values_of_size(target):
    values = {'list%d' % i: list(LONG) for i in range(8)}
    values.update(padOne='a', padTwo='a')
    i = 7
    while len(ps.canonical_bytes(values)) > target:
        while not values['list%d' % i]:
            i -= 1
        values['list%d' % i].pop()
    extra = target - len(ps.canonical_bytes(values))
    assert 0 <= extra <= 62, extra
    one = min(extra, 31)
    values['padOne'] = 'a' * (1 + one)
    values['padTwo'] = 'a' * (1 + extra - one)
    return values


class PackagePath(unittest.TestCase):
    """The declaration is checked at the ordinary entry point: rlab.validate on a packed page."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / 'page.rlab'
        self.manifest = r.load_json(ROOT / 'examples/group-manager/rlab-page.json')
        self.host = r.load_json(ROOT / 'examples/host-capabilities.json')

    def tearDown(self):
        self.tmp.cleanup()

    def run_page(self, decl=None, host='default', settings_host=None, raw=None, extension=None):
        """decl goes in the manifest's top-level pageSettings; settings_host becomes the host
        document's pageSettings field (None: the field is absent, meaning unavailable)."""
        m = copy.deepcopy(self.manifest)
        if decl is not None:
            m['pageSettings'] = decl
        if extension is not None:
            m.setdefault('extensions', {})[KEY] = extension
        if host == 'default':
            host = copy.deepcopy(self.host)
            host.pop('pageSettings', None)
            if settings_host is not None:
                host['pageSettings'] = settings_host
        files = {'rlab-page.json': raw or json.dumps(m).encode(), 'app/index.html': b'<!doctype html><title>F</title>',
                 'LICENSE.txt': b'Fixture rights unspecified',
                 'app/assets/preview/mockup.png': MOCKUP, 'app/assets/preview/thumbnail.png': THUMB}
        if self.path.exists():
            self.path.unlink()
        with zipfile.ZipFile(str(self.path), 'w', zipfile.ZIP_DEFLATED) as z:
            for k, v in files.items():
                z.writestr(k, v)
        return r.validate(self.path, host)

    def outcome(self, result):
        if result['status'] == 'offline-passed':
            return result.get('pageSettings', {}).get('outcome')
        return result['errors'][0]['code']

    def test_undeclared_page_is_unchanged(self):
        result = self.run_page()
        self.assertEqual(result['status'], 'offline-passed', result['errors'])
        self.assertNotIn('pageSettings', result)
        self.assertFalse(any('page-settings' in w or 'page settings' in w for w in result['warnings']))
        enabled = self.run_page(settings_host=fixture('host-advertisement.synthetic-enabled.json'))
        self.assertEqual(enabled['status'], 'offline-passed')
        self.assertNotIn('pageSettings', enabled)
        self.assertEqual(enabled['warnings'], result['warnings'])

    def test_every_fixture_matches_expected(self):
        expected = fixture('expected.json')['fixtures']
        for name, want in expected.items():
            with self.subTest(fixture=name):
                decl = fixture(name)
                self.assertEqual(self.outcome(self.run_page(decl)), want['withoutAdvertisement'])
                self.assertEqual(self.outcome(self.run_page(decl, settings_host=fixture(
                    'host-advertisement.synthetic-enabled.json'))), want['withSyntheticEnabled'])
                self.assertEqual(self.outcome(self.run_page(decl, settings_host=fixture(
                    'host-advertisement.disabled.json'))), want['withoutAdvertisement'])

    def test_errors_carry_code_message_and_next_step(self):
        error = self.run_page(fixture('over-limit.declaration.json'))['errors'][0]
        self.assertEqual(error['code'], 'RL021')
        self.assertIn('33', error['message'])
        self.assertEqual(error['nextStep'], ps.NEXT_STEPS['RL021'])

    def test_positive_fixture_reports_digest(self):
        result = self.run_page(fixture('fleet-outlook.declaration.json'))
        self.assertEqual(result['pageSettings']['declarationSha256'], ps.digest(fixture('fleet-outlook.declaration.json')))
        self.assertTrue(any('visit only' in w for w in result['warnings']))

    def test_required_declaration_fails_closed_without_capability(self):
        decl = fixture('fleet-outlook.declaration.json')
        decl['required'] = True
        self.assertEqual(self.outcome(self.run_page(decl)), 'RL025')
        self.assertEqual(self.outcome(self.run_page(decl, settings_host=fixture('host-advertisement.disabled.json'))), 'RL025')
        self.assertEqual(self.outcome(self.run_page(decl, settings_host=fixture(
            'host-advertisement.synthetic-enabled.json'))), 'enabled')

    def test_unknown_required_major_fails_closed_and_optional_runs_visit_only(self):
        decl = declaration([field(1)], required=True, version='2.0.0')
        self.assertEqual(self.outcome(self.run_page(decl, settings_host=fixture(
            'host-advertisement.synthetic-enabled.json'))), 'RL024')
        decl['required'] = False
        result = self.run_page(decl, settings_host=fixture('host-advertisement.synthetic-enabled.json'))
        self.assertEqual(self.outcome(result), 'visit-only')
        self.assertIsNone(result['pageSettings']['declarationSha256'])

    def test_no_host_checks_structure_only(self):
        result = self.run_page(fixture('fleet-outlook.declaration.json'), host=None)
        self.assertEqual(result['pageSettings']['outcome'], 'not-checked')
        self.assertEqual(self.outcome(self.run_page(fixture('malformed.declaration.json'), host=None)), 'RL020')

    def test_example_host_is_unavailable_and_valid(self):
        """The published example host carries pageSettings status unavailable: not a live capability."""
        self.assertEqual(self.host['pageSettings']['status'], 'unavailable')
        decl = fixture('fleet-outlook.declaration.json')
        self.assertEqual(self.outcome(self.run_page(decl, host=self.host)), 'visit-only')
        self.assertEqual(self.outcome(self.run_page(dict(decl, required=True), host=self.host)), 'RL025')

    def test_extension_key_is_nonessential_and_ignored(self):
        required = dict(fixture('fleet-outlook.declaration.json'), required=True)
        result = self.run_page(extension=required)
        self.assertEqual(result['status'], 'offline-passed', result['errors'])
        self.assertNotIn('pageSettings', result)
        self.assertTrue(any('nonessential' in w for w in result['warnings']))
        self.assertEqual(self.outcome(self.run_page(required, extension={'anything': 1})), 'RL025')

    def test_bad_host_page_settings_field_is_refused(self):
        for bad in ({'capability': KEY, 'version': '1.0.0', 'enabled': True,
                     'limits': {'fields': 32, 'valueBytes': 8192, 'effectiveBytes': 65536}},
                    dict(fixture('host-advertisement.synthetic-enabled.json'), status='on'),
                    dict(fixture('host-advertisement.synthetic-enabled.json'), capability='com.example.other')):
            with self.subTest(bad=bad):
                self.assertEqual(self.outcome(self.run_page(fixture('fleet-outlook.declaration.json'),
                                                            settings_host=bad)), 'RL007')
                self.assertEqual(self.outcome(self.run_page(settings_host=bad)), 'RL007')

    def test_initial_value_map_over_limit_is_refused_in_package(self):
        decl = big_declaration()
        for f in decl['fields'][:8]:
            f['initial'] = list(LONG)
        self.assertEqual(self.outcome(self.run_page(decl)), 'RL026')


class CrossProfile(unittest.TestCase):
    """The generated Fleet Outlook 0.5 page, through the published 0.4 checker and the 0.5 checker.

    The 0.4 files under profiles/browser-0.4 are the published ones and are not
    edited by the 0.5 work, so this is the older-host compatibility case."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        maker = load('make_fleet_outlook_page', FIXTURES / 'make_fleet_outlook_page.py')
        cls.required = maker.build(pathlib.Path(cls.tmp.name) / 'required', required=True)
        cls.optional = maker.build(pathlib.Path(cls.tmp.name) / 'optional', required=False)
        cls.r04 = load('rlab_published_04', ROOT.parent / 'browser-0.4' / 'tools' / 'rlab.py')
        cls.host04 = r.load_json(ROOT.parent / 'browser-0.4' / 'examples' / 'host-capabilities.json')
        cls.host05 = r.load_json(ROOT / 'examples' / 'host-capabilities.json')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def host(self, advertisement):
        h = copy.deepcopy(self.host05)
        h.pop('pageSettings', None)
        if advertisement is not None:
            h['pageSettings'] = fixture(advertisement)
        return h

    def test_generated_page_carries_the_required_declaration(self):
        with zipfile.ZipFile(self.required['package']) as z:
            m = json.loads(z.read('rlab-page.json'))
        self.assertEqual(m['profile'], 'RLAB-PAGE-0.5')
        self.assertIs(m['pageSettings']['required'], True)
        self.assertEqual(self.required['declarationSha256'], ps.digest(m['pageSettings']))
        with zipfile.ZipFile(self.required['sourceZip']) as z:
            self.assertEqual(json.loads(z.read('rlab-page.json')), m)

    def test_published_04_checker_refuses_the_05_page(self):
        for built in (self.required, self.optional):
            for host in (self.host04, None):
                with self.subTest(required=built['required'], host=host is not None):
                    result = self.r04.validate(built['package'], host)
                    self.assertNotEqual(result['status'], 'offline-passed')
                    self.assertTrue(result['errors'])
                    self.assertNotIn('pageSettings', result)

    def test_05_checker_accepts_supported_host_and_refuses_one_without_it(self):
        result = r.validate(self.required['package'], self.host('host-advertisement.synthetic-enabled.json'))
        self.assertEqual(result['status'], 'offline-passed', result['errors'])
        self.assertEqual(result['pageSettings']['outcome'], 'enabled')
        self.assertEqual(result['pageSettings']['declarationSha256'], self.required['declarationSha256'])
        for advertisement in (None, 'host-advertisement.disabled.json'):
            with self.subTest(advertisement=advertisement):
                result = r.validate(self.required['package'], self.host(advertisement))
                self.assertEqual(result['status'], 'invalid')
                self.assertEqual(result['errors'][0]['code'], 'RL025')
                self.assertEqual(result['errors'][0]['path'], 'pageSettings.required')

    def test_05_checker_runs_optional_page_visit_only(self):
        for advertisement in (None, 'host-advertisement.disabled.json'):
            with self.subTest(advertisement=advertisement):
                result = r.validate(self.optional['package'], self.host(advertisement))
                self.assertEqual(result['status'], 'offline-passed', result['errors'])
                self.assertEqual(result['pageSettings']['outcome'], 'visit-only')

    def test_05_checker_refuses_a_04_host_document(self):
        result = r.validate(self.required['package'], self.host04)
        self.assertNotEqual(result['status'], 'offline-passed')


class Declaration(unittest.TestCase):
    def test_32_keys_pass_33_fail(self):
        self.assertTrue(ps.check_declaration(declaration([field(i) for i in range(32)])).startswith('sha256:'))
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_declaration(declaration([field(i) for i in range(33)]))
        self.assertEqual(c.exception.code, 'RL021')

    def code(self, decl):
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_declaration(decl)
        return c.exception.code

    def test_false_zero_and_empty_list_are_valid_initial_values(self):
        decl = declaration([
            field(1, initial=False),
            field(2, type='integer', minimum=0, maximum=10, initial=0),
            field(3, type='number', minimum=-5, maximum=5, initial=0),
            field(4, type='enumList', options=[{'value': 'a', 'label': 'A'}], maxItems=1, initial=[]),
        ])
        ps.check_declaration(decl)

    def test_invalid_initial_values(self):
        cases = [
            field(1, initial=0),
            field(2, type='integer', minimum=1, maximum=10, initial=11),
            field(3, type='integer', minimum=1, maximum=10, initial=True),
            field(4, type='number', minimum=0, maximum=1, initial=1.5),
            field(5, type='enum', options=[{'value': 'a', 'label': 'A'}], initial='b'),
            field(6, type='enumList', options=[{'value': 'a', 'label': 'A'}, {'value': 'b', 'label': 'B'}],
                  maxItems=2, initial=['a', 'a']),
            field(7, type='enumList', options=[{'value': 'a', 'label': 'A'}], maxItems=1, minItems=1, initial=[]),
        ]
        for f in cases:
            with self.subTest(field=f['key']):
                self.assertIn(self.code(declaration([f])), ('RL023', 'RL020'))
        self.assertEqual(self.code(declaration([cases[1]])), 'RL023')

    def test_closed_schema_and_no_free_text(self):
        self.assertEqual(self.code(declaration([field(1)], siteId='site-a')), 'RL020')
        self.assertEqual(self.code(declaration([field(1, type='text', initial='x')])), 'RL020')
        self.assertEqual(self.code(declaration([field(1, initial={'run': 'code'})])), 'RL020')
        self.assertEqual(self.code(declaration([field(1, label='<b>Bold</b>')])), 'RL020')
        self.assertEqual(self.code(declaration([field(1, key='Days')])), 'RL020')

    def test_uniqueness_and_retirement(self):
        self.assertEqual(self.code(declaration([field(1), field(1)])), 'RL022')
        self.assertEqual(self.code(declaration([field(1, type='enum', initial='a', options=[
            {'value': 'a', 'label': 'Same'}, {'value': 'b', 'label': 'Same'}])])), 'RL022')
        self.assertEqual(self.code(declaration([field(1, type='enum', initial='a', options=[
            {'value': 'a', 'label': 'A'}, {'value': 'a', 'label': 'B'}])])), 'RL022')
        self.assertEqual(self.code(declaration([field(1)], retiredKeys=['k01'])), 'RL022')

    def test_number_bounds_keep_canonical_form_stable(self):
        self.assertEqual(self.code(declaration([field(1, type='number', minimum=0, maximum=1, initial=0.00001)])), 'RL023')
        self.assertEqual(self.code(declaration([field(1, type='number', minimum=0, maximum=1e16, initial=1)])), 'RL020')
        self.assertEqual(self.code(declaration([field(1, type='integer', minimum=5, maximum=1, initial=3)])), 'RL020')

    def test_invalid_unicode_is_a_stable_refusal(self):
        # A lone surrogate is what json.loads produces for "\ud800"; it has no UTF-8 form.
        self.assertEqual(self.code(declaration([field(1, label='Days \ud800')])), 'RL020')
        self.assertEqual(self.code(declaration([field(1)], retiredKeys=['k\udc00'])), 'RL020')
        self.assertEqual(self.code({'version': '1.0.0', 'required': False, 'fields': [field(1)], '\ud800': 1}), 'RL020')
        self.assertEqual(self.code(declaration([field(1)], version='2.0.0\ud800')), 'RL020')

    def test_unfamiliar_major_checks_universal_fields_first(self):
        # Only a semantic version and a boolean "required" make an unfamiliar declaration optional.
        for bad in [{'version': '2.0.0', 'required': 'no', 'fields': []},
                    {'version': '2.0.0', 'fields': []},
                    {'version': 2, 'required': False, 'fields': []},
                    {'version': '2.0', 'required': False, 'fields': []},
                    {'required': False}]:
            with self.subTest(bad=bad):
                self.assertEqual(self.code(bad), 'RL020')
        self.assertIsNone(ps.check_declaration({'version': '2.0.0', 'required': False, 'fields': 'future shape'}))
        self.assertEqual(self.code({'version': '2.0.0', 'required': True, 'fields': 'future shape'}), 'RL024')

    def test_canonical_equal(self):
        self.assertTrue(ps.canonical_equal({'a': 1, 'b': [2.0]}, {'b': [2], 'a': 1.0}))
        self.assertFalse(ps.canonical_equal({'a': 1}, {'a': 1.5}))
        self.assertFalse(ps.canonical_equal({'a': '\ud800'}, {'a': '\ud800'}))
        self.assertFalse(ps.canonical_equal({'a': float('nan')}, {'a': float('nan')}))

    def test_digest_is_canonical(self):
        a = fixture('fleet-outlook.declaration.json')
        b = json.loads(json.dumps(a, sort_keys=True, indent=4))
        self.assertEqual(ps.digest(a), ps.digest(b))
        self.assertEqual(ps.digest({'x': 1.0}), ps.digest({'x': 1}))
        self.assertEqual(ps.canonical_bytes({'b': 1, 'a': [True, 'é']}), '{"a":[true,"é"],"b":1}'.encode('utf-8'))
        changed = copy.deepcopy(a)
        changed['fields'][0]['initial'] = 15
        self.assertNotEqual(ps.digest(a), ps.digest(changed))


class ValueLimit(unittest.TestCase):
    def test_exact_byte_boundary_and_one_over(self):
        decl = big_declaration()
        ps.check_declaration(decl)
        exact = values_of_size(8192)
        self.assertEqual(len(ps.canonical_bytes(exact)), 8192)
        ps.check_values(decl, exact)
        over = copy.deepcopy(exact)
        key = 'padTwo' if len(over['padTwo']) < 32 else 'padOne'
        over[key] += 'a'
        self.assertEqual(len(ps.canonical_bytes(over)), 8193)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_values(decl, over)
        self.assertEqual(c.exception.code, 'settings.too-large')

    def test_inherited_plus_explicit_view_may_exceed_one_record(self):
        """Synthetic, generated bounded fixture: site defaults fill list0-3, the viewer's own
        choices fill list4-7. Each stored record is under 8 KiB; the effective view is not,
        and hydrate/ack must still carry it."""
        decl = big_declaration()
        digest = ps.check_declaration(decl)
        defaults = {'list%d' % i: list(LONG) for i in range(4)}
        personal = {'list%d' % i: list(LONG) for i in range(4, 8)}
        ps.check_values(decl, defaults)
        ps.check_values(decl, personal)
        state = {'revision': 3, 'personal': personal, 'defaults': defaults}
        view = ps.effective(state, decl)
        size = len(ps.canonical_bytes(view))
        self.assertGreater(size, ps.MAX_VALUE_BYTES)
        self.assertLessEqual(size, ps.MAX_EFFECTIVE_BYTES)
        session = {'sessionId': SESSION, 'lastSequence': -1, 'declarationSha256': digest}
        hydrate = host_message('rlab.host.settings.hydrate', 0, {
            'declarationSha256': digest, 'revision': 3, 'values': view, 'personalKeys': sorted(personal)})
        self.assertEqual(ps.check_host_message(hydrate, decl, session), 'rlab.host.settings.hydrate')
        # The same bytes as a personal save are still refused: the 8 KiB cap is per record.
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_values(decl, view)
        self.assertEqual(c.exception.code, 'settings.too-large')
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.apply_change(state, 'rlab.page.settings.set', {'baseRevision': 3, 'values': defaults}, decl)
        self.assertEqual(c.exception.code, 'settings.too-large')

    def test_largest_valid_view_fits_the_protocol_ceiling(self):
        options = [{'value': v, 'label': 'Option %d' % j} for j, v in enumerate(LONG)]
        fields = [{'key': 'k' + 'x' * 37 + '%02d' % i, 'label': 'List %d' % i, 'type': 'enumList',
                   'options': options, 'maxItems': 32, 'initial': []} for i in range(32)]
        decl = declaration(fields)
        ps.check_declaration(decl)
        view = {f['key']: list(LONG) for f in fields}
        self.assertLess(len(ps.canonical_bytes(view)), ps.MAX_EFFECTIVE_BYTES)
        ps.check_values(decl, view, partial=False, limit=ps.MAX_EFFECTIVE_BYTES)

    def test_values_are_declared_and_allowed(self):
        decl = fixture('fleet-outlook.declaration.json')
        ps.check_values(decl, {'showTotals': False, 'daysAhead': 1, 'columns': []})
        for bad, code in [({'dailyRate': 1}, 'settings.unknown-key'), ({'daysAhead': 0}, 'settings.invalid-value'),
                          ({'columns': ['onRent', 'onRent']}, 'settings.invalid-value'),
                          ({'utilizationTarget': True}, 'settings.invalid-value'), ([], 'settings.malformed')]:
            with self.subTest(bad=bad):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_values(decl, bad)
                self.assertEqual(c.exception.code, code)


class Messages(unittest.TestCase):
    def setUp(self):
        self.decl = fixture('fleet-outlook.declaration.json')
        self.digest = ps.digest(self.decl)
        raw = (FIXTURES / 'messages.json').read_text(encoding='utf-8').replace('@declaration', self.digest)
        self.data = json.loads(raw)

    def test_sample_messages(self):
        for case in self.data['cases']:
            with self.subTest(case=case['name']):
                check = ps.check_page_message if case['direction'] == 'page' else ps.check_host_message
                session = dict(self.data['session'])
                if 'expect' in case:
                    self.assertEqual(check(case['message'], self.decl, session), case['expect'])
                else:
                    with self.assertRaises(ps.SettingsInvalid) as c:
                        check(case['message'], self.decl, session)
                    self.assertEqual(c.exception.code, case['expectCode'])
                    self.assertTrue(c.exception.next_step)

    def test_transitions(self):
        for case in self.data['transitions']:
            with self.subTest(case=case['name']):
                if 'expectCode' in case:
                    with self.assertRaises(ps.SettingsInvalid) as c:
                        ps.apply_change(case['state'], case['type'], case['payload'], self.decl)
                    self.assertEqual(c.exception.code, case['expectCode'])
                    continue
                state = ps.apply_change(case['state'], case['type'], case['payload'], self.decl)
                self.assertEqual(state['revision'], case['state']['revision'] + 1)
                self.assertEqual(state['personal'], case['expectPersonal'])
                ps.check_values(self.decl, state['personal'])
                if 'expectEffective' in case:
                    self.assertEqual(ps.effective(state, self.decl), case['expectEffective'])

    def test_old_session_cannot_deliver_to_new_launch(self):
        first = next(c for c in self.data['cases'] if c['name'] == 'patch')['message']
        new_launch = {'sessionId': '1f0e2d3c-4b5a-4968-8776-655443322110', 'lastSequence': -1,
                      'declarationSha256': self.digest}
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_page_message(first, self.decl, new_launch)
        self.assertEqual(c.exception.code, 'settings.session-mismatch')

    def test_message_for_other_declaration_is_refused(self):
        first = next(c for c in self.data['cases'] if c['name'] == 'first-read')['message']
        session = dict(self.data['session'], declarationSha256='sha256:' + '0' * 64)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_page_message(first, self.decl, session)
        self.assertEqual(c.exception.code, 'settings.session-mismatch')

    def case(self, name):
        return copy.deepcopy(next(c for c in self.data['cases'] if c['name'] == name)['message'])

    def test_host_replies_in_order_are_accepted(self):
        """The page keeps the host's last accepted sequence and advances it per reply."""
        page_view = {'sessionId': SESSION, 'lastSequence': -1, 'declarationSha256': self.digest}
        for name in ('first-read-hydrate', 'patch-ack', 'stale-revision', 'unavailable-host'):
            message = self.case(name)
            ps.check_host_message(message, self.decl, page_view)
            page_view = ps.advance(page_view, message)
        self.assertEqual(page_view['lastSequence'], 10)

    def test_host_replies_out_of_order_or_replayed_are_refused(self):
        page_view = {'sessionId': SESSION, 'lastSequence': -1, 'declarationSha256': self.digest}
        ack = self.case('patch-ack')                 # host sequence 6
        ps.check_host_message(ack, self.decl, page_view)
        page_view = ps.advance(page_view, ack)
        for late in (self.case('first-read-hydrate'), ack):   # sequence 4 after 6; 6 again
            with self.subTest(sequence=late['sequence']):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_host_message(late, self.decl, page_view)
                self.assertEqual(c.exception.code, 'settings.session-mismatch')
                self.assertEqual(c.exception.path, 'message.sequence')

    def test_page_messages_in_order_and_out_of_order(self):
        host_view = {'sessionId': SESSION, 'lastSequence': -1, 'declarationSha256': self.digest}
        for name in ('first-read', 'patch', 'unset-one', 'reset'):
            message = self.case(name)
            ps.check_page_message(message, self.decl, host_view)
            host_view = ps.advance(host_view, message)
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_page_message(self.case('patch'), self.decl, host_view)
        self.assertEqual(c.exception.code, 'settings.session-mismatch')

    def test_malformed_host_fields_are_stable_refusals(self):
        session = dict(self.data['session'])
        bad = []
        for personal in ([['daysAhead']], [{'k': 1}], [1], 'daysAhead', ['daysAhead', 'daysAhead'], ['missing']):
            m = self.case('patch-ack')
            m['payload']['personalKeys'] = personal
            bad.append(('personalKeys=%r' % (personal,), m))
        for name, value in [('code', ['settings.stale-revision']), ('code', {'x': 1}), ('code', 'settings.unknown'),
                            ('code', 'settings.unavailable'), ('message', None), ('message', ['x']),
                            ('nextStep', 7), ('nextStep', ''), ('requestId', ['x']), ('revision', 'two')]:
            m = self.case('stale-revision')
            m['payload'][name] = value
            bad.append(('%s=%r' % (name, value), m))
        m = self.case('unavailable-host')
        m['payload']['code'] = 'settings.stale-revision'
        bad.append(('unavailable with refused code', m))
        m = self.case('stale-revision')
        m['payload']['message'] = 'Changed first \ud800'
        bad.append(('invalid unicode in refusal', m))
        m = self.case('patch-ack')
        m['payload']['values']['\udc00'] = 1
        bad.append(('invalid unicode key in values', m))
        m = self.case('patch-ack')
        m['type'] = ['rlab.host.settings.ack']
        bad.append(('type not text', m))
        for label, message in bad:
            with self.subTest(label=label):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_host_message(message, self.decl, session)
                self.assertEqual(c.exception.code, 'settings.malformed')
                self.assertTrue(c.exception.next_step)

    def test_malformed_page_fields_are_stable_refusals(self):
        session = dict(self.data['session'])
        for keys in ([['daysAhead']], [{'a': 1}], [1, '1'], 'daysAhead', []):
            m = self.case('unset-one')
            m['payload']['keys'] = keys
            with self.subTest(keys=keys):
                with self.assertRaises(ps.SettingsInvalid) as c:
                    ps.check_page_message(m, self.decl, session)
                self.assertEqual(c.exception.code, 'settings.malformed')
        m = self.case('patch')
        m['payload']['declarationSha256'] = 'sha256:\ud800'
        with self.assertRaises(ps.SettingsInvalid) as c:
            ps.check_page_message(m, self.decl, session)
        self.assertEqual(c.exception.code, 'settings.malformed')

    def test_copy_starts_fresh(self):
        state = {'revision': 9, 'personal': {'daysAhead': 30}, 'defaults': {'daysAhead': 7}}
        self.assertEqual(ps.copy_package_settings(state), {'revision': 0, 'personal': {}, 'defaults': {}})


class Binding(unittest.TestCase):
    def test_binding_digest_changes_with_any_identity(self):
        d = ps.digest(fixture('fleet-outlook.declaration.json'))
        base = (d, 'com.example.fleet-outlook', '1.0.0', 'a' * 64, 'b' * 64, 'development')
        _, first = ps.admission_binding(*base)
        for i in range(len(base)):
            changed = list(base)
            changed[i] = changed[i] + 'x' if i else 'sha256:' + 'c' * 64
            with self.subTest(position=i):
                self.assertNotEqual(ps.admission_binding(*changed)[1], first)


if __name__ == '__main__':
    unittest.main()
