"""Check repository sources and run the offline reference suites. No deployment."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit

from repository import ROOT, make_catalog, run_json, source_files


def check_sources():
    expected = make_catalog()
    actual = json.loads((ROOT / 'catalog.json').read_text(encoding='utf-8'))
    if actual != expected:
        raise ValueError('Catalog drift: review source edits, then run tools/update_catalog.py')
    license_bytes = (ROOT / 'LICENSE').read_bytes()
    files = source_files()
    link_count = json_count = 0
    for path in files:
        if path.suffix == '.json':
            json.loads(path.read_text(encoding='utf-8'))
            json_count += 1
        if path.suffix == '.md':
            text = path.read_text(encoding='utf-8')
            text = re.sub(r'^```[^\n]*\n.*?^```[^\n]*$', '', text,
                          flags=re.MULTILINE | re.DOTALL)
            for target in re.findall(r'\[[^\]]*\]\(([^\s)]+)\)', text):
                target = target.strip('<>')
                parsed = urlsplit(target)
                if parsed.scheme or target.startswith(('#', '//')):
                    continue
                resolved = (path.parent / unquote(parsed.path)).resolve()
                if not resolved.is_relative_to(ROOT) or not resolved.exists():
                    raise ValueError(f'Broken local link: {path.relative_to(ROOT)} -> {target}')
                link_count += 1
    for profile in expected['profiles']:
        for sample in profile['examples']:
            folder = (ROOT / sample['path']).parent
            manifest = json.loads((folder / 'rlab-page.json').read_text(encoding='utf-8'))
            if (folder / 'LICENSE.txt').read_bytes() != license_bytes:
                raise ValueError('An example must carry the complete repository license')
            if manifest['license']['status'] != 'open-source' or not (folder / 'NOTICE.txt').is_file():
                raise ValueError('An example is missing its explicit license status or notice')
    return {'files': len(files), 'jsonDocuments': json_count, 'localLinks': link_count}


def refused_report(script, *args):
    """A checker report expected to refuse: exit 1 with JSON on stdout. Anything else raises."""
    result = subprocess.run([sys.executable, '-B', str(script), *map(str, args)],
                            cwd=ROOT, text=True, capture_output=True)
    if result.returncode not in (0, 1):
        raise ValueError('Checker did not produce a report: exit ' + str(result.returncode))
    return json.loads(result.stdout)


def check_examples():
    browser = ROOT / 'profiles/browser-readonly-0.2'
    with tempfile.TemporaryDirectory(prefix='rlab-check-') as tmp:
        package = Path(tmp) / 'fleet-pressure.rlab'
        run_json(browser / 'tools/rlab.py', 'pack', browser / 'examples/fleet-pressure', package)
        report = run_json(browser / 'tools/rlab.py', 'validate', package,
                          '--host', browser / 'examples/host-capabilities.json')
        if report['status'] != 'offline-passed':
            raise ValueError('Browser example did not pass offline checks')
        if report['admissionEligible'] is not False:
            raise ValueError('An offline package check cannot grant central admission')
    browser04 = ROOT / 'profiles/browser-0.4'
    with tempfile.TemporaryDirectory(prefix='rlab-check-') as tmp:
        package = Path(tmp) / 'group-manager.rlab'
        run_json(browser04 / 'tools/rlab.py', 'pack', browser04 / 'examples/group-manager', package)
        report = run_json(browser04 / 'tools/rlab.py', 'validate', package,
                          '--host', browser04 / 'examples/host-capabilities.json')
        if report['status'] != 'offline-passed':
            raise ValueError('Browser 0.4 example did not pass offline checks')
        if report['admissionEligible'] is not False:
            raise ValueError('An offline package check cannot grant central admission')
    browser05 = ROOT / 'profiles/browser-0.5'
    with tempfile.TemporaryDirectory(prefix='rlab-check-') as tmp:
        package = Path(tmp) / 'group-manager.rlab'
        run_json(browser05 / 'tools/rlab.py', 'pack', browser05 / 'examples/group-manager', package)
        report = run_json(browser05 / 'tools/rlab.py', 'validate', package,
                          '--host', browser05 / 'examples/host-capabilities.json')
        if report['status'] != 'offline-passed' or 'pageSettings' in report:
            raise ValueError('Browser 0.5 example did not pass offline checks on the ordinary path')
        if report['admissionEligible'] is not False:
            raise ValueError('An offline package check cannot grant central admission')
        # The generated Fleet Outlook page requires saved settings: the published 0.4
        # checker refuses it, and the 0.5 checker refuses it on the example host, whose
        # pageSettings status is "unavailable".
        built = run_json(browser05 / 'fixtures/page-settings/make_fleet_outlook_page.py', Path(tmp) / 'fleet')
        old = refused_report(browser04 / 'tools/rlab.py', 'validate', built['package'],
                             '--host', browser04 / 'examples/host-capabilities.json')
        if old['status'] == 'offline-passed':
            raise ValueError('The published 0.4 checker accepted a 0.5 page')
        new = refused_report(browser05 / 'tools/rlab.py', 'validate', built['package'],
                             '--host', browser05 / 'examples/host-capabilities.json')
        if new['status'] == 'offline-passed' or new['errors'][0]['code'] != 'RL025':
            raise ValueError('A required page-settings declaration was not refused on an unavailable host')
    design = ROOT / 'profiles/declarative-design-0.3'
    for level in range(1, 5):
        report = run_json(design / 'tools/check_design.py', design / f'examples/level-{level}')
        if report['status'] != 'design-checked':
            raise ValueError('Declarative fixture did not pass design checks')
        if report['admissionEligible'] is not False:
            raise ValueError('A design check cannot grant central admission')


def main():
    summary = check_sources()
    check_examples()
    for suite in ('profiles/browser-readonly-0.2/tests', 'profiles/browser-0.4/tests',
                  'profiles/browser-0.5/tests', 'profiles/declarative-design-0.3/tests', 'tests'):
        subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover',
                        '-s', suite, '-v'], cwd=ROOT, check=True)
    print(json.dumps(dict(summary, status='repository-checked', runtimeExecuted=False)))


if __name__ == '__main__':
    main()
