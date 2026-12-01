#!/usr/bin/env python3
"""Stage both feeds atomically, retaining each architecture's immutable history."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('promotion', ROOT / 'deployment/promote-update.py')
promotion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(promotion)
contracts = promotion.contracts
MAX_ARCHIVE = 25 * 1024 * 1024
# Two histories plus feeds and metadata must fit the 20,000-file Free-plan ceiling.
MAX_ARCHIVES = 19000

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, limit, missing=False):
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'InternalDisplayRelease/1.0'})
        with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
            data = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        if missing and error.code == 404:
            return None
        raise ValueError('Previous update hosting is unavailable.') from None
    if len(data) > limit:
        raise ValueError('Hosted asset exceeds its bounded size.')
    return data


def validate_catalog(value, architecture='arm64'):
    contract = contracts.contract_for(architecture)
    if not isinstance(value, dict) or set(value) != {'build', 'archives'}:
        raise ValueError('Invalid archive catalog.')
    if type(value['build']) is not int or value['build'] < 1 or not isinstance(value['archives'], dict):
        raise ValueError('Invalid archive catalog.')
    if not 1 <= len(value['archives']) < MAX_ARCHIVES:
        raise ValueError('Archive catalog exceeds Pages capacity; no history was removed.')
    pattern = r'Internal-Display-\d+\.\d+\.\d+-beta-build-\d+' + re.escape(contract['suffix']) + r'\.zip'
    for name, digest in value['archives'].items():
        if not re.fullmatch(pattern, name):
            raise ValueError('Invalid archive name or architecture.')
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('Invalid archive digest.')
    return value


def load_package(source, architecture):
    if source.is_symlink() or not source.is_dir():
        raise ValueError('Missing architecture package.')
    for name, limit in (('update.json', 16384), ('appcast.xml', 131072)):
        path = source / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
            raise ValueError('Invalid or oversized update metadata.')
    manifest = json.loads((source / 'update.json').read_text())
    feed = (source / 'appcast.xml').read_bytes()
    promotion.validate(manifest, feed)
    if contracts.architecture_for(manifest['compatibility']) != architecture:
        raise ValueError('Architecture package contains the wrong feed.')
    if manifest['origin'] != contracts.ORIGIN:
        raise ValueError('Unexpected beta update host.')
    if {p.name for p in source.iterdir()} != {'update.json', 'appcast.xml', manifest['archive']}:
        raise ValueError('Unexpected architecture package entries.')
    if any(p.is_symlink() or not p.is_file() for p in source.iterdir()):
        raise ValueError('Only regular architecture package files are allowed.')
    archive = source / manifest['archive']
    if archive.stat().st_size > MAX_ARCHIVE or hashlib.sha256(archive.read_bytes()).hexdigest() != manifest['sha256']:
        raise ValueError('Archive integrity or Pages size limit failed.')
    return manifest, feed, archive


def stage_architecture(package, architecture, output, reader):
    manifest, feed, archive = package
    contract = contracts.contract_for(architecture)
    prefix = contracts.ORIGIN + contract['prefix']
    previous_bytes = reader(prefix + 'catalog.json', 4 * 1024 * 1024, missing=True)
    previous = validate_catalog(json.loads(previous_bytes), architecture) if previous_bytes is not None else None
    if previous:
        # Catalog without a feed also means broken hosting, not a fresh bootstrap.
        previous_feed = reader(prefix + 'appcast.xml', 131072)
        if previous_feed is None:
            raise ValueError('Existing archive catalog is missing its feed.')
        if manifest['build'] < previous['build']:
            raise ValueError('Refusing feed rollback.')
        if manifest['build'] == previous['build'] and previous_feed != feed:
            raise ValueError('Refusing to replace an existing build.')
    elif reader(prefix + 'appcast.xml', 131072, missing=True) is not None:
        raise ValueError('Existing feed is missing its archive catalog.')
    archives = dict(previous['archives']) if previous else {}
    if manifest['archive'] in archives and archives[manifest['archive']] != manifest['sha256']:
        raise ValueError('Immutable archive collision.')
    target = output / contract['prefix'].strip('/')
    target.mkdir(parents=True, exist_ok=True)
    for name, digest in archives.items():
        content = reader(prefix + name, MAX_ARCHIVE)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError('Previously published archive changed.')
        (target / name).write_bytes(content)
    archives[manifest['archive']] = manifest['sha256']
    shutil.copy2(archive, target / archive.name)
    (target / 'appcast.xml').write_bytes(feed)
    (target / 'update.json').write_text(json.dumps(manifest, sort_keys=True) + '\n')
    (target / 'catalog.json').write_text(json.dumps({'build': manifest['build'], 'archives': archives}, sort_keys=True) + '\n')
    return len(archives)


def stage(source, output, reader=fetch):
    if source.is_symlink() or {p.name for p in source.iterdir()} != set(contracts.CONTRACTS):
        raise ValueError('Both architecture packages are required.')
    packages = {arch: load_package(source / arch, arch) for arch in contracts.CONTRACTS}
    pair_fields = ('commit', 'tag', 'build', 'version', 'origin')
    arm, intel = (packages[arch][0] for arch in ('arm64', 'x86_64'))
    if any(arm[field] != intel[field] for field in pair_fields):
        raise ValueError('Architecture packages are not from one release.')
    output.mkdir(parents=True, exist_ok=False)
    count = sum(stage_architecture(package, arch, output, reader) for arch, package in packages.items())
    if count >= MAX_ARCHIVES:
        raise ValueError('Combined archive history exceeds Pages capacity; no history was removed.')
    (output / '404.html').write_text('Not found.\n')
    headers = []
    for contract in contracts.CONTRACTS.values():
        prefix = contract['prefix']
        headers.extend([prefix + '*.zip\n  Cache-Control: public, max-age=31536000, immutable',
                        prefix + '*.xml\n  Cache-Control: no-cache', prefix + '*.json\n  Cache-Control: no-cache'])
    headers.append('/*\n  X-Robots-Tag: noindex, nofollow\n  X-Content-Type-Options: nosniff')
    (output / '_headers').write_text('\n'.join(headers) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    stage(args.input, args.output)
    print('Both signed feeds staged with all immutable history; no analytics.')
