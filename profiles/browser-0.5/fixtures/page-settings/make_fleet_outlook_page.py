"""Generate the synthetic Fleet Outlook RLAB-PAGE-0.5 page that declares saved page settings.

It copies the synthetic Car Group Manager example (examples/group-manager,
with its real captured preview images), gives it the id
com.example.fleet-outlook, puts fleet-outlook.declaration.json in the
top-level pageSettings field, and packs it with tools/rlab.py.

    python -B fixtures/page-settings/make_fleet_outlook_page.py OUT_DIR            # required: true
    python -B fixtures/page-settings/make_fleet_outlook_page.py OUT_DIR --optional # required: false

OUT_DIR must not exist yet. It receives source/ (the page folder),
source.zip (the one-ZIP upload a builder sends) and
fleet-outlook-1.0.0.rlab (the package). Prints one JSON line with the paths,
the SHA-256 of both ZIPs and the declaration digest. Synthetic data only; the
page is a fixture, not a product. Standard library only.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import pathlib
import shutil
import stat
import sys
import zipfile

PROFILE = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
PAGE_ID = 'com.example.fleet-outlook'
PAGE_VERSION = '1.0.0'


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def declaration(required=True):
    d = json.loads((HERE / 'fleet-outlook.declaration.json').read_text(encoding='utf-8'))
    d['required'] = required
    return d


def manifest(required=True):
    m = json.loads((PROFILE / 'examples/group-manager/rlab-page.json').read_text(encoding='utf-8'))
    m = copy.deepcopy(m)
    m['id'], m['version'] = PAGE_ID, PAGE_VERSION
    m['name'] = 'Fleet Outlook (synthetic page-settings fixture)'
    m['pageSettings'] = declaration(required)
    return m


def _zip_folder(folder, destination):
    with zipfile.ZipFile(str(destination), 'w', zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file():
                info = zipfile.ZipInfo(p.relative_to(folder).as_posix(), (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                z.writestr(info, p.read_bytes())


def build(out_dir, required=True):
    out = pathlib.Path(out_dir).resolve()
    if out.exists():
        raise ValueError('Output folder already exists; choose a new folder')
    source = out / 'source'
    shutil.copytree(PROFILE / 'examples/group-manager', source)
    (source / 'rlab-page.json').write_text(json.dumps(manifest(required), indent=2, ensure_ascii=False) + '\n',
                                           encoding='utf-8', newline='\n')
    source_zip = out / 'source.zip'
    _zip_folder(source, source_zip)
    package = out / ('fleet-outlook-' + PAGE_VERSION + '.rlab')
    rlab = _load('rlab_fixture_packer_05', PROFILE / 'tools/rlab.py')
    rlab.pack(source, package)
    ps = _load('rlab_fixture_settings_05', PROFILE / 'tools/page_settings.py')
    return {'source': str(source), 'sourceZip': str(source_zip), 'package': str(package),
            'sourceSha256': hashlib.sha256(source_zip.read_bytes()).hexdigest(),
            'packageSha256': hashlib.sha256(package.read_bytes()).hexdigest(),
            'declarationSha256': ps.digest(declaration(required)), 'required': required}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('out_dir')
    parser.add_argument('--optional', action='store_true', help='declare "required": false')
    args = parser.parse_args(argv)
    print(json.dumps(build(args.out_dir, required=not args.optional)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
