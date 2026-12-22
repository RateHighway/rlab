"""Reference checks for the personal page settings capability, versions 1.0.0 and 1.1.0.

1.1.0 adds dynamicList (contract section 8): a viewer's ordered choice from an
approved server-owned catalog, such as the car classes a grant allows. This
module checks structure offline. Whether an item is one the viewer may see is
an online authorization the host decides on every catalog read and save.

Capability: com.ratehighway.rlab.page-settings, declared by an RLAB-PAGE-0.5
page in the first-class top-level manifest field "pageSettings" and offered by
a host in the "pageSettings" field of its 0.5 capability document. Extensions
stay nonessential metadata: a declaration under an extensions key is ignored.
Contract: profiles/browser-0.5/extensions/page-settings-1.0/CONTRACT.md.

One module serves the package checker (rlab.py), upload preflight and central
review, so all three give the same outcome for the same bytes. Every refusal
carries a stable code, a plain-language message and a next step an agent can
repeat unchanged.

No code execution, network access or third-party dependencies. Standard
library only. This module decides structure and binding; it grants nothing.
"""
import base64
import hashlib
import hmac
import importlib.util
import json
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
CAPABILITY = 'com.ratehighway.rlab.page-settings'
CONTRACT_VERSION = '1.0.0'          # binding version of a 1.0 page; a 1.1 page binds its own version
KNOWN_VERSION = '1.1.0'             # highest 1.x this checker understands
DYNAMIC_VERSION = (1, 1, 0)         # first contract version with dynamicList
DYNAMIC_LIST_VERSION = '1.0.0'      # dynamic list sub-contract (catalog messages, value forms)
CATALOGS = 'catalogs/dynamic-list-catalogs-1.0.json'
MAX_DYNAMIC_FIELDS = 4
MAX_SELECTED = 100
MAX_ID_LENGTH = 40
MAX_PAGE_SIZE = 100
MAX_SEARCH = 40
MIN_CURSOR_SECRET = 32               # bytes; contract section 8.4
MAX_CURSOR = 512
ID_SHAPE = re.compile(r'[\x21-\x7e]{1,40}')   # printable ASCII, no space; each catalog narrows it
SUPPORTED_MAJOR = 1
SCHEMA = 'schemas/page-settings-declaration-1.0.schema.json'
HOST_SCHEMA = 'schemas/page-settings-host-1.0.schema.json'
MANIFEST_FIELD = 'pageSettings'      # in rlab-page.json and in the host capability document
PATH = MANIFEST_FIELD                # where refusals point
MAX_FIELDS = 32
MAX_VALUE_BYTES = 8192
# The 8 KiB cap is for ONE stored record (a viewer's personal choices, or a
# site's defaults). The effective view a host sends in hydrate/ack merges
# personal choices, site defaults and declared starting values, so it can be
# larger than either record. Every view a valid declaration allows is below
# about 46 KB (32 fields x 32 options x 40-character values); 64 KiB is the
# protocol ceiling for that view.
MAX_EFFECTIVE_BYTES = 65536
MAX_SAFE_INTEGER = 9007199254740991
# Finite numbers are limited so that every language writes them the same way
# in canonical JSON (no exponent form): 0, or 0.0001 <= |x| <= 1e15.
NUMBER_MIN_MAGNITUDE = 0.0001
NUMBER_MAX_MAGNITUDE = 1e15
PROTOCOL_VERSION = '0.2'
PAGE_TYPES = {'rlab.page.settings.read', 'rlab.page.settings.set',
              'rlab.page.settings.unset', 'rlab.page.settings.reset',
              'rlab.page.settings.catalog'}
HOST_TYPES = {'rlab.host.settings.hydrate', 'rlab.host.settings.ack',
              'rlab.host.settings.refused', 'rlab.host.settings.unavailable',
              'rlab.host.settings.catalog'}
ENVELOPE_KEYS = {'protocolVersion', 'type', 'id', 'timestamp', 'sessionId', 'sequence', 'payload'}
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}')
TIMESTAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z')
DIGEST = re.compile(r'sha256:[0-9a-f]{64}')

# Package and admission codes (checker, upload preflight, central review).
NEXT_STEPS = {
    'RL020': 'Correct the page-settings declaration so it matches page-settings-declaration-1.0.schema.json, then check again.',
    'RL021': 'Declare 32 settings or fewer, and at most 4 dynamic lists. Combine or remove display choices the page does not need.',
    'RL022': 'Give every setting, option value and option label its own unique text. Never reuse a retired key.',
    'RL023': 'Set "initial" to a value the field allows: inside the bounds, one of the options, or a list of unique options.',
    'RL024': 'Declare version 1.x.y of com.ratehighway.rlab.page-settings, or make the declaration optional with "required": false. A page with a dynamic list must declare a version this checker knows (1.1.0).',
    'RL025': 'Choose a host that advertises com.ratehighway.rlab.page-settings 1.x, or set "required": false so the page works with visit-only settings.',
    'RL026': 'Store fewer or shorter choices. The saved choices for one viewer on one page must fit in 8,192 bytes of JSON.',
    'RL027': 'Name an approved catalog from catalogs/dynamic-list-catalogs-1.0.json and declare page-settings version 1.1.0 or later.',
    'RL028': 'Choose a host that advertises this catalog under pageSettings.dynamicLists, or set "required": false so the page works with visit-only settings.',
}

# Runtime refusal codes a host returns in rlab.host.settings.refused or
# rlab.host.settings.unavailable. Stable; the text is for the viewer.
RUNTIME = {
    'settings.unavailable': ('Saved settings are not available on this host right now.',
                             'Keep using the page. Changes last for this visit.'),
    'settings.stale-revision': ('Someone or another device changed these settings first.',
                                'Reload the current settings, then choose which value to keep.'),
    'settings.invalid-value': ('A setting has a value the page does not allow.',
                               'Choose a value from the allowed range or options.'),
    'settings.unknown-key': ('The page tried to save a setting it did not declare.',
                             'Save only the settings listed in the page declaration.'),
    'settings.too-large': ('The saved choices are larger than 8,192 bytes.',
                           'Remove some choices or pick shorter lists.'),
    'settings.not-permitted': ('You cannot save settings for this page here.',
                               'Ask the site owner for access, or keep using visit-only settings.'),
    'settings.session-mismatch': ('This message belongs to an earlier or different page session.',
                                  'Reload the page to start a new session.'),
    'settings.malformed': ('The settings message is not in the expected form.',
                           'Send a message that matches the page-settings 1.0 contract.'),
    # Dynamic lists (1.1.0). Every answer is already filtered to the viewer's current access.
    'settings.choice-unavailable': ('One or more of the chosen items are not available to you now.',
                                    'Load the list again and choose from the items it shows.'),
    'settings.cursor-invalid': ('That list position belongs to a different search, page or session.',
                                'Start the list again from the first page.'),
    'settings.catalog-unavailable': ('The list of choices could not be loaded right now.',
                                     'Try again. Your saved choices are unchanged.'),
}


class SettingsInvalid(Exception):
    def __init__(self, code, path, message, next_step=None):
        self.code, self.path, self.message = code, path, message
        self.next_step = next_step or NEXT_STEPS.get(code) or RUNTIME.get(code, ('', 'Correct the problem, then try again.'))[1]
        super().__init__(message)


def fail(code, path, message, next_step=None):
    raise SettingsInvalid(code, path, message, next_step)


_schema_checker = None


def _schema_check(value, schema_name, code):
    """Run the pinned closed-schema subset from rlab.py; map its refusal to `code`."""
    global _schema_checker
    if _schema_checker is None:
        spec = importlib.util.spec_from_file_location('rlab_page_settings_schema', ROOT / 'tools' / 'rlab.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _schema_checker = module
    schema = json.loads((ROOT / schema_name).read_text(encoding='utf-8'))
    try:
        _schema_checker.schema_check(value, schema)
    except _schema_checker.Invalid as e:
        fail(code, e.path, 'The page-settings declaration does not match the 1.0 schema: ' + e.message + '.')


def _is_int(v):
    return type(v) is int and -MAX_SAFE_INTEGER <= v <= MAX_SAFE_INTEGER


def _is_number(v):
    if type(v) is bool or not isinstance(v, (int, float)):
        return False
    if isinstance(v, float) and not math.isfinite(v):
        return False
    magnitude = abs(v)
    return magnitude == 0 or NUMBER_MIN_MAGNITUDE <= magnitude <= NUMBER_MAX_MAGNITUDE


def _number_form(v):
    """The one canonical spelling: integral numbers have no fraction."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _canonical_value(v):
    if isinstance(v, dict):
        return {k: _canonical_value(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_canonical_value(x) for x in v]
    if type(v) is bool or v is None or isinstance(v, str):
        return v
    return _number_form(v)


def canonical_bytes(value):
    """UTF-8 JSON, keys sorted, no insignificant space, integral numbers without fraction."""
    return json.dumps(_canonical_value(value), sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def digest(value):
    return 'sha256:' + hashlib.sha256(canonical_bytes(value)).hexdigest()


def canonical_equal(a, b):
    """True when two JSON values have the same canonical bytes (so 1 and 1.0 are equal).
    False, never an exception, for values that have no canonical form."""
    try:
        return canonical_bytes(a) == canonical_bytes(b)
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return False


def _utf8_ok(value, depth=0):
    """Every string encodes as UTF-8 (no lone surrogates) and every object key is a string."""
    if depth > 64:
        return False
    if isinstance(value, str):
        try:
            value.encode('utf-8')
        except UnicodeError:
            return False
        return True
    if isinstance(value, dict):
        return all(isinstance(k, str) and _utf8_ok(k, depth + 1) and _utf8_ok(x, depth + 1)
                   for k, x in value.items())
    if isinstance(value, list):
        return all(_utf8_ok(x, depth + 1) for x in value)
    return True


def version_tuple(v):
    return tuple(int(x) for x in v.split('.'))


def declaration_of(manifest):
    """manifest["pageSettings"], or None for an undeclared page (ordinary launch path).
    An extensions key never declares settings; see ignored_extension()."""
    if not isinstance(manifest, dict) or MANIFEST_FIELD not in manifest:
        return None
    return manifest[MANIFEST_FIELD]


def ignored_extension(manifest):
    """True when a page puts a settings declaration under extensions, where it is nonessential and ignored."""
    extensions = manifest.get('extensions') if isinstance(manifest, dict) else None
    return isinstance(extensions, dict) and CAPABILITY in extensions


def advertisement_of(host):
    """host["pageSettings"] from a 0.5 host capability document, or None (unavailable)."""
    if not isinstance(host, dict):
        return None
    return host.get(MANIFEST_FIELD)


def value_ok(field, value):
    kind = field['type']
    if kind == 'dynamicList':
        return dynamic_value_ok(field, value)
    if kind == 'boolean':
        return type(value) is bool
    if kind == 'integer':
        return _is_int(value) and field['minimum'] <= value <= field['maximum']
    if kind == 'number':
        return _is_number(value) and field['minimum'] <= value <= field['maximum']
    allowed = [o['value'] for o in field['options']]
    if kind == 'enum':
        return isinstance(value, str) and value in allowed
    if kind == 'enumList':
        return (isinstance(value, list) and all(isinstance(x, str) and x in allowed for x in value)
                and len(set(value)) == len(value)
                and field.get('minItems', 0) <= len(value) <= field['maxItems'])
    return False


_catalogs = None


def catalogs():
    """The approved catalog registry, read once from CATALOGS."""
    global _catalogs
    if _catalogs is None:
        _catalogs = json.loads((ROOT / CATALOGS).read_text(encoding='utf-8'))['catalogs']
    return _catalogs


def _id_ok(field, item):
    entry = catalogs().get(field.get('catalog'))
    return (isinstance(item, str) and ID_SHAPE.fullmatch(item) is not None and entry is not None
            and re.fullmatch(entry['idPattern'], item) is not None)


def dynamic_value_ok(field, value, effective=False):
    """Offline shape of a dynamicList value.

    Stored or saved: {"mode": "all"} or {"mode": "selected", "ids": [1..maxItems unique ids]}.
    A save may add "keepWithheld": true to keep saved ids the viewer cannot see now.
    Effective (hydrate/ack, effective=True): {"mode": "all"} or
    {"mode": "selected", "ids": [0..maxItems visible ids], "withheld": n}, where n counts saved ids
    the host did not return because they are absent or not permitted now.
    Whether an id is one the viewer may see is decided online by the host, never here.
    """
    if not isinstance(value, dict):
        return False
    if value.get('mode') == 'all':
        return set(value) == {'mode'}
    if value.get('mode') != 'selected':
        return False
    ids = value.get('ids')
    if effective:
        if set(value) != {'mode', 'ids', 'withheld'}:
            return False
        withheld = value['withheld']
        if not (_is_int(withheld) and 0 <= withheld <= MAX_SELECTED):
            return False
        low = 0
    else:
        if not set(value) <= {'mode', 'ids', 'keepWithheld'} or 'ids' not in value:
            return False
        if 'keepWithheld' in value and type(value['keepWithheld']) is not bool:
            return False
        low = 1
    if not isinstance(ids, list) or not low <= len(ids) <= field['maxItems']:
        return False
    if effective and len(ids) + value['withheld'] > field['maxItems']:
        return False
    # Every id must be text before the duplicate check: set() would raise on a list or object.
    return all(_id_ok(field, x) for x in ids) and len(set(ids)) == len(ids)


def dynamic_fields(declaration):
    return [f for f in declaration.get('fields', []) if isinstance(f, dict) and f.get('type') == 'dynamicList']


def check_declaration(declaration):
    """Return the declaration digest, or raise SettingsInvalid. Unknown majors refuse here only when
    required; an optional unknown version returns None and negotiate() reports 'visit-only'."""
    where = PATH
    if not isinstance(declaration, dict):
        fail('RL020', where, 'The page-settings declaration must be a JSON object.')
    if not _utf8_ok(declaration):
        fail('RL020', where, 'The page-settings declaration contains text that is not valid Unicode '
             '(or is nested more than 64 levels deep).')
    # Universal fields, checked for every version before anything else: a semantic
    # version string and a boolean "required". Only then may an unfamiliar major
    # be treated as optional.
    v = declaration.get('version')
    if not isinstance(v, str) or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', v):
        fail('RL020', where + '.version', 'The page-settings declaration needs "version" as text like 1.0.0.')
    if type(declaration.get('required')) is not bool:
        fail('RL020', where + '.required', 'The page-settings declaration needs "required" set to true or false.')
    if version_tuple(v)[0] != SUPPORTED_MAJOR:
        if declaration['required'] is True:
            fail('RL024', PATH + '.version',
                 'The page requires page-settings version ' + v + '. This checker knows only versions up to '
                 + KNOWN_VERSION + ', so the page cannot be shown with saved settings.')
        return None
    fields = declaration.get('fields')
    if isinstance(fields, list) and len(fields) > MAX_FIELDS:
        fail('RL021', PATH + '.fields',
             'The page declares ' + str(len(fields)) + ' settings. The limit is ' + str(MAX_FIELDS) + '.')
    _schema_check(declaration, SCHEMA, 'RL020')
    dynamic = dynamic_fields(declaration)
    if dynamic and version_tuple(v) < DYNAMIC_VERSION:
        fail('RL027', PATH + '.version', 'The page declares a dynamic list, which needs page-settings version '
             '1.1.0 or later. It declares ' + v + '.')
    if dynamic and version_tuple(v) > version_tuple(KNOWN_VERSION):
        fail('RL024', PATH + '.version', 'The page declares a dynamic list under page-settings version ' + v
             + '. This checker knows dynamic lists only up to version ' + KNOWN_VERSION
             + ', so it cannot admit the page. Declare version ' + KNOWN_VERSION + '.')
    if len(dynamic) > MAX_DYNAMIC_FIELDS:
        fail('RL021', PATH + '.fields', 'The page declares ' + str(len(dynamic)) + ' dynamic lists. The limit is '
             + str(MAX_DYNAMIC_FIELDS) + '.')
    retired = declaration.get('retiredKeys', [])
    keys = [f['key'] for f in fields]
    if len(set(keys)) != len(keys):
        fail('RL022', PATH + '.fields', 'Two settings use the same key.')
    reused = sorted(set(keys) & set(retired))
    if reused:
        fail('RL022', PATH + '.retiredKeys',
             'The key ' + reused[0] + ' is retired and cannot be used again.')
    for i, field in enumerate(fields):
        where = PATH + '.fields[' + str(i) + ']'
        kind = field['type']
        if kind in ('integer', 'number'):
            check = _is_int if kind == 'integer' else _is_number
            if not (check(field['minimum']) and check(field['maximum'])):
                fail('RL020', where, 'The bounds of ' + field['key'] + ' must be ' + kind + ' values in the allowed range.')
            if field['minimum'] > field['maximum']:
                fail('RL020', where, 'The minimum of ' + field['key'] + ' is larger than its maximum.')
        if kind == 'dynamicList' and field['catalog'] not in catalogs():
            fail('RL027', where + '.catalog', 'The catalog ' + field['catalog'] + ' is not an approved catalog. '
                 'A page may name only a catalog listed in ' + CATALOGS + '.')
        if kind in ('enum', 'enumList'):
            values = [o['value'] for o in field['options']]
            labels = [o['label'] for o in field['options']]
            if len(set(values)) != len(values) or len(set(labels)) != len(labels):
                fail('RL022', where + '.options', 'Two options of ' + field['key'] + ' share a value or label.')
            if kind == 'enumList' and not field.get('minItems', 0) <= field['maxItems'] <= len(values):
                fail('RL020', where, 'maxItems of ' + field['key'] + ' must be between minItems and the number of options.')
        if kind == 'dynamicList' and not canonical_equal(field['initial'], {'mode': 'all'}):
            fail('RL023', where + '.initial', 'The starting value of ' + field['key'] + ' must be {"mode": "all"}: '
                 'a page cannot know which items each site\'s viewers may see.')
        if not value_ok(field, field['initial']):
            fail('RL023', where + '.initial', 'The starting value of ' + field['key'] + ' is not allowed by the field.')
    initial = {f['key']: f['initial'] for f in fields}
    check_value_size(initial, PATH + '.fields')
    return digest(declaration)


def check_value_size(values, path='values', limit=MAX_VALUE_BYTES):
    size = len(canonical_bytes(values))
    if size > limit:
        fail('RL026', path, 'The saved choices take ' + format(size, ',') + ' bytes. The limit is '
             + format(limit, ',') + ' bytes.')
    return size


def check_values(declaration, values, path='values', partial=True, limit=MAX_VALUE_BYTES, effective=False):
    """A value map: declared keys only, allowed values, size within `limit`.

    The default limit is the 8 KiB cap of one stored record (a personal save or
    a site's defaults). hydrate/ack carry the merged effective view and pass
    limit=MAX_EFFECTIVE_BYTES."""
    if not isinstance(values, dict) or not _utf8_ok(values):
        fail('settings.malformed', path, RUNTIME['settings.malformed'][0])
    fields = {f['key']: f for f in declaration['fields']}
    for key, value in values.items():
        if key not in fields:
            fail('settings.unknown-key', path + '.' + key[:40], RUNTIME['settings.unknown-key'][0])
        field = fields[key]
        ok = (dynamic_value_ok(field, value, effective=effective) if field['type'] == 'dynamicList'
              else value_ok(field, value))
        if not ok:
            fail('settings.invalid-value', path + '.' + key, RUNTIME['settings.invalid-value'][0])
    if not partial and set(values) != set(fields):
        fail('settings.malformed', path, 'The effective settings must name every declared key.')
    try:
        check_value_size(values, path, limit)
    except SettingsInvalid:
        fail('settings.too-large', path, RUNTIME['settings.too-large'][0])


def negotiate(declaration, advertisement):
    """Decide the launch outcome for one page on one host.

    Returns one of:
      'undeclared'            - no declaration; ordinary launch path, no settings messages
      'enabled'               - host pageSettings says "supported" for a compatible 1.x version
      'visit-only'            - optional declaration; capability absent, "unavailable" or older
    Raises RL025 for a required declaration the host cannot serve, RL024 for an unknown
    required major, RL007 for a host pageSettings value that breaks page-settings-host-1.0.
    `advertisement` is host["pageSettings"] (advertisement_of(host)); None means unavailable.
    """
    if declaration is None:
        return 'undeclared'
    check_declaration(declaration)
    major_ok = version_tuple(declaration['version'])[0] == SUPPORTED_MAJOR
    if advertisement is not None:
        check_advertisement(advertisement)
    host_ok = (advertisement is not None and advertisement['status'] == 'supported' and major_ok
               and version_tuple(advertisement['version'])[0] == version_tuple(declaration['version'])[0]
               and version_tuple(advertisement['version']) >= version_tuple(declaration['version']))
    missing = []
    if major_ok:
        offered = set((advertisement or {}).get('dynamicLists', {}).get('catalogs', []))
        missing = sorted({f['catalog'] for f in dynamic_fields(declaration)} - offered)
    if host_ok and not missing:
        return 'enabled'
    if host_ok and declaration.get('required') is True:
        fail('RL028', PATH + '.fields',
             'The page requires the dynamic list catalog ' + missing[0] + ', but this host does not offer it. '
             'The host shows the page as unavailable instead of launching it.')
    if declaration.get('required') is True:
        fail('RL025', PATH + '.required',
             'The page requires saved page settings, but this host does not offer page-settings '
             + declaration['version'] + '. The host shows the page as unavailable instead of launching it.')
    return 'visit-only'


def check_advertisement(advertisement):
    """A host's pageSettings value must match page-settings-host-1.0 exactly (RL007)."""
    try:
        if not _utf8_ok(advertisement):
            raise SettingsInvalid('RL020', 'host.' + MANIFEST_FIELD, 'not valid Unicode')
        _schema_check(advertisement, HOST_SCHEMA, 'RL020')
        lists = advertisement.get('dynamicLists')
        if lists is not None:
            if version_tuple(advertisement['version']) < DYNAMIC_VERSION:
                raise SettingsInvalid('RL020', 'host.' + MANIFEST_FIELD, 'dynamicLists needs version 1.1.0 or later')
            unknown = sorted(set(lists['catalogs']) - set(catalogs()))
            if unknown:
                raise SettingsInvalid('RL020', 'host.' + MANIFEST_FIELD, 'dynamicLists names an unapproved catalog, '
                                      + unknown[0])
    except SettingsInvalid as e:
        fail('RL007', 'host.' + MANIFEST_FIELD,
             'The host capability document has a pageSettings value that does not match '
             'page-settings-host-1.0.schema.json (' + e.message.rstrip('.') + ').',
             'Correct pageSettings in the host capability document, or remove it to mean unavailable.')


def binding_version(declaration):
    """The contractVersion central review binds for an admitted declaration.

    1.0.0 for a declaration below 1.1.0, an unknown major or anything that is not a declaration (so a
    1.0 binding and its digest never change); otherwise the declared version, clamped to KNOWN_VERSION
    so no binding names a version this checker does not know. A dynamic list above KNOWN_VERSION never
    reaches here: check_declaration refuses it with RL024."""
    v = declaration.get('version') if isinstance(declaration, dict) else None
    if not isinstance(v, str) or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', v):
        return CONTRACT_VERSION
    t = version_tuple(v)
    if t[0] != SUPPORTED_MAJOR or t < DYNAMIC_VERSION:
        return CONTRACT_VERSION
    return v if t <= version_tuple(KNOWN_VERSION) else KNOWN_VERSION


def admission_binding(declaration_digest, page_id, page_version, package_sha256, source_sha256, placement,
                      contract_version=CONTRACT_VERSION):
    """Bind the declaration to the retained package, source and placement. Returns (binding, digest).

    contract_version is the declaration's own version for a 1.1 page; a 1.0 page keeps 1.0.0, so its
    binding digest is unchanged by the 1.1 addition."""
    binding = {'capability': CAPABILITY, 'contractVersion': contract_version,
               'declarationSha256': declaration_digest, 'pageId': page_id, 'pageVersion': page_version,
               'packageSha256': package_sha256, 'sourceSha256': source_sha256, 'placement': placement}
    return binding, digest(binding)


# ---------------- host/page messages ----------------

def _envelope(message, expected_types):
    if not isinstance(message, dict) or not _utf8_ok(message) or set(message) != ENVELOPE_KEYS:
        fail('settings.malformed', 'message', RUNTIME['settings.malformed'][0])
    if (message['protocolVersion'] != PROTOCOL_VERSION or not isinstance(message['type'], str)
            or message['type'] not in expected_types
            or not isinstance(message['id'], str) or not UUID.fullmatch(message['id'])
            or not isinstance(message['timestamp'], str) or not TIMESTAMP.fullmatch(message['timestamp'])
            or not isinstance(message['sessionId'], str) or not UUID.fullmatch(message['sessionId'])
            or not _is_int(message['sequence']) or message['sequence'] < 0
            or not isinstance(message['payload'], dict)):
        fail('settings.malformed', 'message', RUNTIME['settings.malformed'][0])


def _closed(payload, keys, optional=()):
    if not set(keys) <= set(payload) or set(payload) - set(keys) - set(optional):
        fail('settings.malformed', 'message.payload', RUNTIME['settings.malformed'][0])


def _revision(value):
    if not _is_int(value) or value < 0:
        fail('settings.malformed', 'message.payload.baseRevision', RUNTIME['settings.malformed'][0])


def check_session(message, session):
    """Reject a message from another session, or one that does not advance the sequence.

    Used in BOTH directions. `session` is the RECEIVER's own record for this
    frame: sessionId, lastSequence (the sequence of the last message it accepted
    from the other side, -1 before the first) and declarationSha256. A host
    checks page messages against the page's last sequence; a page checks host
    replies against the host's last sequence. Each side numbers its own
    messages. The caller has already checked event.source and exact origin as
    the base 0.5 handshake requires. After a message is accepted, record it
    with advance().
    """
    if message['sessionId'] != session['sessionId']:
        fail('settings.session-mismatch', 'message.sessionId', RUNTIME['settings.session-mismatch'][0])
    if message['sequence'] <= session['lastSequence']:
        fail('settings.session-mismatch', 'message.sequence', 'This message repeats or goes back in the sequence.',
             'Reload the page to start a new session.')


def advance(session, message):
    """The receiver's session record after accepting `message` (a new dict)."""
    return dict(session, lastSequence=message['sequence'])


def check_page_message(message, declaration, session):
    """Validate a page-to-host settings message for this launch. Returns the message type.

    The payload never names an organization, site, page instance, viewer or
    permission: the host takes those from the authorized launch. A payload
    carrying any other field is malformed.
    """
    _envelope(message, PAGE_TYPES)
    check_session(message, session)
    kind, payload = message['type'], message['payload']
    if kind == 'rlab.page.settings.read':
        _closed(payload, ['declarationSha256'])
    elif kind == 'rlab.page.settings.set':
        _closed(payload, ['declarationSha256', 'baseRevision', 'values'])
        _revision(payload['baseRevision'])
        if not payload['values']:
            fail('settings.malformed', 'message.payload.values', 'A save must name at least one setting.')
        check_values(declaration, payload['values'], 'message.payload.values')
    elif kind == 'rlab.page.settings.unset':
        _closed(payload, ['declarationSha256', 'baseRevision', 'keys'])
        _revision(payload['baseRevision'])
        keys = payload['keys']
        declared = {f['key'] for f in declaration['fields']}
        if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys) \
                or len(set(keys)) != len(keys):
            fail('settings.malformed', 'message.payload.keys', RUNTIME['settings.malformed'][0])
        if set(keys) - declared:
            fail('settings.unknown-key', 'message.payload.keys', RUNTIME['settings.unknown-key'][0])
    elif kind == 'rlab.page.settings.catalog':
        _closed(payload, ['declarationSha256', 'key'], optional=['search', 'cursor', 'pageSize'])
        key = payload['key']
        fields = {f['key']: f for f in declaration['fields']}
        if not isinstance(key, str):
            fail('settings.malformed', 'message.payload.key', RUNTIME['settings.malformed'][0])
        if key not in fields or fields[key]['type'] != 'dynamicList':
            fail('settings.unknown-key', 'message.payload.key', RUNTIME['settings.unknown-key'][0])
        search = payload.get('search', '')
        if not isinstance(search, str) or len(search) > MAX_SEARCH or re.search(r'[\x00-\x1f<>]', search):
            fail('settings.malformed', 'message.payload.search', RUNTIME['settings.malformed'][0])
        cursor = payload.get('cursor')
        if cursor is not None and (not isinstance(cursor, str) or not 1 <= len(cursor) <= MAX_CURSOR
                                   or not re.fullmatch(r'[A-Za-z0-9_.-]+', cursor)):
            fail('settings.malformed', 'message.payload.cursor', RUNTIME['settings.malformed'][0])
        size = payload.get('pageSize', 50)
        if not _is_int(size) or not 1 <= size <= MAX_PAGE_SIZE:
            fail('settings.malformed', 'message.payload.pageSize', RUNTIME['settings.malformed'][0])
    else:  # reset
        _closed(payload, ['declarationSha256', 'baseRevision'])
        _revision(payload['baseRevision'])
    if payload['declarationSha256'] != session['declarationSha256']:
        fail('settings.session-mismatch', 'message.payload.declarationSha256',
             'The message was written for a different page-settings declaration.',
             'Reload the page so it uses the declaration of this version.')
    return kind


def check_host_message(message, declaration, session):
    """Validate a host-to-page settings message. Returns the message type.

    The page runs this before applying a host reply. `session` is the page's
    record of the HOST's sequence (lastSequence = last accepted host message),
    so a replayed or reordered reply is refused with settings.session-mismatch.
    values is the merged effective view (personal, else site default, else
    initial) and may exceed one 8 KiB record; its ceiling is MAX_EFFECTIVE_BYTES.
    """
    _envelope(message, HOST_TYPES)
    check_session(message, session)
    kind, payload = message['type'], message['payload']
    if kind in ('rlab.host.settings.hydrate', 'rlab.host.settings.ack'):
        keys = ['declarationSha256', 'revision', 'values', 'personalKeys']
        _closed(payload, keys + (['requestId'] if kind.endswith('ack') else []))
        _revision(payload['revision'])
        check_values(declaration, payload['values'], 'message.payload.values', partial=False,
                     limit=MAX_EFFECTIVE_BYTES, effective=True)
        personal = payload['personalKeys']
        if (not isinstance(personal, list) or not all(isinstance(k, str) for k in personal)
                or len(set(personal)) != len(personal) or set(personal) - set(payload['values'])):
            fail('settings.malformed', 'message.payload.personalKeys', RUNTIME['settings.malformed'][0])
        if payload['declarationSha256'] != session['declarationSha256']:
            fail('settings.session-mismatch', 'message.payload.declarationSha256',
                 'The host answered for a different page-settings declaration.')
        if kind.endswith('ack') and (not isinstance(payload['requestId'], str) or not UUID.fullmatch(payload['requestId'])):
            fail('settings.malformed', 'message.payload.requestId', RUNTIME['settings.malformed'][0])
    elif kind == 'rlab.host.settings.catalog':
        _closed(payload, ['requestId', 'declarationSha256', 'key', 'catalog', 'catalogVersion', 'items', 'nextCursor',
                          'total'])
        fields = {f['key']: f for f in declaration['fields']}
        field = fields.get(payload['key']) if isinstance(payload['key'], str) else None
        if field is None or field['type'] != 'dynamicList':
            fail('settings.malformed', 'message.payload.key', RUNTIME['settings.malformed'][0])
        # The reply names the declared catalog and its approved version; anything else is not this list.
        if not isinstance(payload['catalog'], str) or payload['catalog'] != field['catalog']:
            fail('settings.malformed', 'message.payload.catalog', RUNTIME['settings.malformed'][0])
        items = payload['items']
        if (not isinstance(items, list) or len(items) > MAX_PAGE_SIZE
                or not all(isinstance(i, dict) and set(i) == {'id', 'label'} and _id_ok(field, i['id'])
                           and isinstance(i['label'], str) and 1 <= len(i['label']) <= 80
                           and not re.search(r'[\x00-\x1f<>]', i['label']) for i in items)
                or len({i['id'] for i in items}) != len(items)):
            fail('settings.malformed', 'message.payload.items', RUNTIME['settings.malformed'][0])
        nxt = payload['nextCursor']
        if nxt is not None and (not isinstance(nxt, str) or not 1 <= len(nxt) <= MAX_CURSOR
                                or not re.fullmatch(r'[A-Za-z0-9_.-]+', nxt)):
            fail('settings.malformed', 'message.payload.nextCursor', RUNTIME['settings.malformed'][0])
        if not _is_int(payload['total']) or payload['total'] < len(items):
            fail('settings.malformed', 'message.payload.total', RUNTIME['settings.malformed'][0])
        if not isinstance(payload['catalogVersion'], str) or payload['catalogVersion'] != catalogs()[field['catalog']]['version']:
            fail('settings.malformed', 'message.payload.catalogVersion', RUNTIME['settings.malformed'][0])
        if not isinstance(payload['requestId'], str) or not UUID.fullmatch(payload['requestId']):
            fail('settings.malformed', 'message.payload.requestId', RUNTIME['settings.malformed'][0])
        if payload['declarationSha256'] != session['declarationSha256']:
            fail('settings.session-mismatch', 'message.payload.declarationSha256',
                 'The host answered for a different page-settings declaration.')
    else:
        _closed(payload, ['code', 'message', 'nextStep'], optional=['requestId', 'revision'])
        allowed = (set(RUNTIME) - {'settings.unavailable'}) if kind.endswith('refused') else {'settings.unavailable'}
        for name in ('code', 'message', 'nextStep'):
            if not isinstance(payload[name], str) or not payload[name]:
                fail('settings.malformed', 'message.payload.' + name, RUNTIME['settings.malformed'][0])
        if payload['code'] not in allowed:
            fail('settings.malformed', 'message.payload.code', RUNTIME['settings.malformed'][0])
        if 'revision' in payload:
            _revision(payload['revision'])
        if 'requestId' in payload and (not isinstance(payload['requestId'], str)
                                       or not UUID.fullmatch(payload['requestId'])):
            fail('settings.malformed', 'message.payload.requestId', RUNTIME['settings.malformed'][0])
    return kind


def merge_dynamic(field, saved, patch, visible):
    """Reference host merge of one dynamicList save. Atomic: raises before anything is stored.

    `saved` is the stored value or None, `patch` the value the page sent, `visible` the ids this
    viewer may see now (already resolved through the authorized broker). Semantics:
      {"mode": "all"}                          every visible item, now and later;
      {"mode": "selected", "ids": [...]}       explicit replacement: exactly these ids, in this order;
      {..., "keepWithheld": true}              these ids, then saved ids the viewer cannot see now, kept
                                               in their saved order without returning them.
    Every id the page sends must be visible now, or the whole save is refused
    (settings.choice-unavailable). Reset (unset) removes the stored value.
    """
    if patch['mode'] == 'all':
        return {'mode': 'all'}
    stale = [i for i in patch['ids'] if i not in visible]
    if stale:
        fail('settings.choice-unavailable', 'message.payload.values.' + field['key'],
             RUNTIME['settings.choice-unavailable'][0])
    ids = list(patch['ids'])
    if patch.get('keepWithheld') and saved and saved.get('mode') == 'selected':
        ids += [i for i in saved['ids'] if i not in visible and i not in ids]
    if len(ids) > field['maxItems']:
        fail('settings.invalid-value', 'message.payload.values.' + field['key'], RUNTIME['settings.invalid-value'][0])
    return {'mode': 'selected', 'ids': ids}


def effective_dynamic(stored, visible, inherited=False):
    """What the host returns for a stored dynamicList value: visible ids in saved order plus a count of
    withheld ones. Absence and revocation look the same to the page; the host may distinguish them.

    inherited=True for a value the viewer did not save (a publisher default or the declared initial
    value): withheld is then always 0, so the page never learns how many default items the viewer
    may not see. Only the viewer's own saved ids are counted."""
    if stored is None or stored.get('mode') == 'all':
        return {'mode': 'all'}
    shown = [i for i in stored['ids'] if i in visible]
    return {'mode': 'selected', 'ids': shown, 'withheld': 0 if inherited else len(stored['ids']) - len(shown)}


def _cursor_mac(secret, context, offset):
    body = canonical_bytes(dict(context, o=offset))
    return hmac.new(secret, body, hashlib.sha256).hexdigest()[:32]


def catalog_page(items, context, secret, search='', cursor=None, page_size=50):
    """Reference catalog paging for one dynamicList key.

    `items` is the catalog ALREADY filtered to the viewer's current access, as [{'id', 'label'}], in
    the host's stable order. `context` binds every cursor: {'session', 'declaration', 'key', 'viewer',
    'search'} (the viewer is the host's opaque membership reference, never sent to the page). A cursor
    from another session, declaration, key, viewer or search is refused (settings.cursor-invalid).
    Returns (page_items, next_cursor, total) where total counts matches the viewer may see.

    `secret` is the host's cursor key: host-side only, never in page code or a package, at least
    MIN_CURSOR_SECRET bytes, rotated at least per deployment (contract section 8.4). A shorter key is a
    host configuration error (ValueError), not a page error. Cursors are not bound to the catalog
    version or a time: if the catalog changes while a viewer browses, a later page can skip or repeat
    an item, but every page is filtered again to current access, so a cursor never widens access.
    """
    if not isinstance(secret, (bytes, bytearray)) or len(secret) < MIN_CURSOR_SECRET:
        raise ValueError('The cursor secret must be at least %d bytes.' % MIN_CURSOR_SECRET)
    context = dict(context, search=search)
    offset = 0
    if cursor is not None:
        try:
            raw, mac = cursor.split('.', 1)
            text = base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)).decode('ascii')
            if not re.fullmatch(r'0|[1-9][0-9]{0,8}', text):   # one canonical spelling per offset
                raise ValueError(text)
            offset = int(text)
            valid = hmac.compare_digest(mac, _cursor_mac(secret, context, offset))
        except (ValueError, UnicodeError, TypeError):
            fail('settings.cursor-invalid', 'message.payload.cursor', RUNTIME['settings.cursor-invalid'][0])
        if not valid:
            fail('settings.cursor-invalid', 'message.payload.cursor', RUNTIME['settings.cursor-invalid'][0])
    needle = search.casefold()
    matches = [i for i in items if needle in i['id'].casefold() or needle in i['label'].casefold()]
    chunk = matches[offset:offset + page_size]
    nxt = None
    if offset + page_size < len(matches):
        o = offset + page_size
        raw = base64.urlsafe_b64encode(str(o).encode('ascii')).decode('ascii').rstrip('=')
        nxt = raw + '.' + _cursor_mac(secret, context, o)
    return chunk, nxt, len(matches)


def apply_change(state, kind, payload, declaration, visible=None):
    """Reference host transition for set/unset/reset against the stored personal map.

    `state` is {'revision': int, 'personal': {...}, 'defaults': {...}} for one
    viewer and page instance. Returns the new state, or raises
    settings.stale-revision when baseRevision is not current. An explicit
    choice equal to the default is kept; false, zero and an empty list are
    real values.
    """
    if payload['baseRevision'] != state['revision']:
        fail('settings.stale-revision', 'message.payload.baseRevision', RUNTIME['settings.stale-revision'][0])
    personal = dict(state['personal'])
    if kind == 'rlab.page.settings.set':
        fields = {f['key']: f for f in declaration['fields']}
        values = dict(payload['values'])
        for key, value in payload['values'].items():
            if fields[key]['type'] == 'dynamicList':
                if visible is None or key not in visible:
                    fail('settings.catalog-unavailable', 'message.payload.values.' + key,
                         RUNTIME['settings.catalog-unavailable'][0])
                values[key] = merge_dynamic(fields[key], personal.get(key), value, visible[key])
        personal.update(values)
    elif kind == 'rlab.page.settings.unset':
        for key in payload['keys']:
            personal.pop(key, None)
    elif kind == 'rlab.page.settings.reset':
        personal = {}
    try:
        check_value_size(personal)
    except SettingsInvalid:
        fail('settings.too-large', 'values', RUNTIME['settings.too-large'][0])
    return {'revision': state['revision'] + 1, 'personal': personal, 'defaults': state['defaults']}


def effective(state, declaration, visible=None):
    """Personal choice, else site default, else the declared initial value.

    A dynamicList value is returned as effective_dynamic(stored, visible[key]): ids filtered to the
    viewer's current access plus a withheld count."""
    out = {}
    for field in declaration['fields']:
        key = field['key']
        if key in state['personal']:
            out[key] = state['personal'][key]
        elif key in state['defaults']:
            out[key] = state['defaults'][key]
        else:
            out[key] = field['initial']
        if field['type'] == 'dynamicList':
            out[key] = effective_dynamic(out[key], (visible or {}).get(key, set()),
                                         inherited=key not in state['personal'])
    return out


def copy_package_settings(_state):
    """Copying a page package copies no site defaults and no personal history."""
    return {'revision': 0, 'personal': {}, 'defaults': {}}
