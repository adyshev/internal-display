#!/usr/bin/env python3
"""Transform a verified canonical CI release into a signed consumer update. No rebuild."""
import argparse
import base64
from types import SimpleNamespace
import hashlib
import html
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_policy', ROOT / 'scripts/publish-release.py')
policy = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(policy)
NS = 'http://www.andymatuschak.org/xml-namespaces/sparkle'
CONTRACT_SPEC = importlib.util.spec_from_file_location('update_contract', ROOT / 'scripts/update-contract.py')
contracts = importlib.util.module_from_spec(CONTRACT_SPEC); CONTRACT_SPEC.loader.exec_module(contracts)
COMPATIBILITY = contracts.CONTRACTS['arm64']['compatibility']

def run(args, **kwargs):
    result = subprocess.run([str(v) for v in args], capture_output=True, timeout=1200, **kwargs)
    policy.require(result.returncode == 0, 'Update preparation command failed; no feed was promoted.')
    return result.stdout

def validate_release(release, commit, runs):
    policy.require(release.get('tag_name') != 'v1.8.5-beta.1',
                   'The source import cannot replace existing signed 1.8.5 update bytes.')
    policy.require(release.get('draft') is False and release.get('prerelease') is True,
                   'Only a published beta release can be delivered.')
    policy.require(re.fullmatch(r'v\d+\.\d+\.\d+-beta\.1', release.get('tag_name', '')),
                   'Release tag is not an approved beta version.')
    policy.require(release.get('target_commitish') == commit, 'Release source does not match its tag.')
    matching = [r for r in runs if r.get('head_sha') == commit and r.get('event') == 'push'
                and r.get('head_branch') == 'main' and r.get('path') == policy.WORKFLOW]
    policy.require(bool(matching), 'Exact-commit main CI is missing.')
    latest = max(matching, key=lambda r: (r['id'], r.get('run_attempt', 1)))
    policy.require(latest.get('status') == 'completed' and latest.get('conclusion') == 'success',
                   'Latest exact-commit main CI did not pass.')

def release_provenance(client, release, commit, package):
    body = release.get('body', '')
    matches = re.findall(r'<!-- immutable-artifact-binding\n(.*?)\n-->', body, re.S)
    policy.require(len(matches) == 1, 'Release must have exactly one immutable artifact binding.')
    binding = json.loads(matches[0])
    policy.require(binding.get('schema') == 1 and binding.get('commit') == commit,
                   'Release binding does not match the source commit.')
    for field in ('run_id', 'artifact_id', 'ci_attempt', 'pull_request'):
        policy.require(type(binding.get(field)) is int and binding[field] > 0, 'Invalid release provenance.')
    policy.digest(binding.get('artifact_digest'))
    prefix = 'repos/' + policy.REPOSITORY
    recorded_run = client.api('GET', prefix + '/actions/runs/' + str(binding['run_id']))
    source = client.api('GET', prefix + '/commits/' + commit)
    parents = source.get('parents', [])
    policy.require(bool(parents), 'Release commit has no base parent.')
    args = SimpleNamespace(repository=policy.REPOSITORY, commit=commit,
        base=parents[0]['sha'], run_id=binding['run_id'], run_attempt=recorded_run['run_attempt'],
        artifact_id=binding['artifact_id'], artifact_digest=binding['artifact_digest'])
    evidence = policy.verify_remote(client, args)
    policy.require(body == policy.release_body(args, package, evidence), 'Release binding changed.')
    return args, evidence


def release_notes_html(notes, info):
    expected = f"## [{info['CFBundleShortVersionString']}] — build {info['CFBundleVersion']}"
    lines = notes.strip().splitlines()
    policy.require(bool(lines) and lines[0] == expected and any(line.startswith('- ') for line in lines),
                   'Release notes are missing or do not match the update version.')
    output = []
    listing = False
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.startswith('#'):
            if listing:
                output.append('</li></ul>'); listing = False
            level = 'h2' if line.startswith('## ') else 'h3'
            output.append(f'<{level}>' + html.escape(line.lstrip('#').strip()) + f'</{level}>')
        elif line.startswith('- '):
            output.append('</li><li>' if listing else '<ul><li>')
            listing = True
            output.append(html.escape(line[2:]))
        else:
            output.append(' ' + html.escape(line) if listing else '<p>' + html.escape(line) + '</p>')
    if listing:
        output.append('</li></ul>')
    return ''.join(output)


def feed(archive, info, signature, origin, notes, architecture='arm64'):
    contract = contracts.contract_for(architecture)
    ET.register_namespace('sparkle', NS)
    root = ET.Element('rss', version='2.0'); channel = ET.SubElement(root, 'channel')
    ET.SubElement(channel, 'title').text = 'Internal Display Beta'
    item = ET.SubElement(channel, 'item')
    ET.SubElement(item, 'title').text = 'Internal Display ' + info['CFBundleShortVersionString'] + ' Beta'
    ET.SubElement(item, '{'+NS+'}version').text = info['CFBundleVersion']
    ET.SubElement(item, '{'+NS+'}shortVersionString').text = info['CFBundleShortVersionString']
    ET.SubElement(item, '{'+NS+'}channel').text = 'beta'
    ET.SubElement(item, '{'+NS+'}minimumSystemVersion').text = info['LSMinimumSystemVersion']
    ET.SubElement(item, 'internalDisplayCompatibility').text = contract['compatibility']
    ET.SubElement(item, 'description', {'{'+NS+'}descriptionFormat': 'html'}).text = release_notes_html(notes, info)
    ET.SubElement(item, 'enclosure', {'url':origin+contract['prefix']+archive.name,
        'length':str(archive.stat().st_size), 'type':'application/octet-stream', '{'+NS+'}edSignature':signature})
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)

def validate_bundle(app, source_info, architecture):
    """Bind the selected DMG to its reviewed architecture, metadata and helpers."""
    expected = contracts.expected_info(source_info, architecture)
    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    policy.require(info == expected, 'Release bundle metadata differs from its architecture configuration.')
    for name in ('InternalDisplay', 'PanelPower', 'KeyboardBacklight'):
        arches = run(['lipo', '-archs', app / 'Contents/MacOS' / name]).decode().strip().split()
        policy.require(arches == [architecture], 'Release executable has the wrong architecture.')
    run(['codesign', '--verify', '--deep', '--strict', app])
    return info


def notarize(app, work):
    # A dedicated ephemeral runner keychain is configured by the workflow.
    identity = os.environ['DEVELOPER_ID_IDENTITY']
    policy.require(identity.startswith('Developer ID Application:'), 'Developer ID Application identity is required.')
    targets = []
    for path in app.rglob('*'):
        if path.is_symlink(): continue
        if path.is_dir() and path.suffix in ('.app', '.xpc', '.framework'): targets.append(path)
        elif path.is_file() and path.read_bytes()[:4] in (b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'): targets.append(path)
    for path in sorted(targets, key=lambda p: len(p.parts), reverse=True) + [app]:
        run(['codesign', '--force', '--sign', identity, '--options', 'runtime', '--timestamp', '--preserve-metadata=entitlements', path])
    run(['codesign', '--verify', '--deep', '--strict', app])
    submission = work / 'notary.zip'
    run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', app, submission])
    result = json.loads(run(['xcrun', 'notarytool', 'submit', submission, '--keychain-profile', 'internal-display-ci', '--wait', '--output-format', 'json']))
    policy.require(result.get('status') == 'Accepted', 'Apple notarization was not accepted.')
    run(['xcrun', 'stapler', 'staple', app]); run(['xcrun', 'stapler', 'validate', app])
    run(['spctl', '--assess', '--type', 'execute', app])


def signing_tool(work, info):
    lock = json.loads((ROOT / 'Dependencies/Sparkle.json').read_text())
    downloaded = work / 'sparkle.tar.xz'
    run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https', '--proto-redir', '=https', lock['url'], '-o', downloaded])
    policy.require(policy.sha256(downloaded) == lock['sha256'], 'Sparkle signing tool checksum differs.')
    with tarfile.open(downloaded) as tar: tar.extractall(work / 'sparkle', filter='data')
    key = (os.environ['SPARKLE_PRIVATE_KEY'] + '\n').encode()
    seed = base64.b64decode(key.strip(), validate=True)
    policy.require(len(seed) == 32, 'Use the current Sparkle 32-byte seed format.')
    public = run(['openssl', 'pkey', '-inform', 'DER', '-pubout', '-outform', 'DER'],
                 input=bytes.fromhex('302e020100300506032b657004220420') + seed)
    policy.require(base64.b64encode(public[-32:]).decode() == info.get('SUPublicEDKey'), 'Signing key differs from the bundled public key.')
    return work / 'sparkle/bin/sign_update', key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', required=True); parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--mode', choices=('sparkle-beta', 'notarized'), required=True)
    args = parser.parse_args()
    policy.require(re.fullmatch(r'v\d+\.\d+\.\d+-beta\.1', args.tag), 'Invalid beta tag.')
    client = policy.GitHub(); prefix = 'repos/' + policy.REPOSITORY
    release = client.api('GET', prefix + '/releases/tags/' + args.tag)
    commit = run(['git', 'rev-parse', args.tag + '^{commit}']).decode().strip()
    policy.require(run(['git', 'rev-parse', 'HEAD']).decode().strip() == commit, 'Checkout is not the release revision.')
    runs = policy.pages(client, prefix + '/actions/workflows/app-ci.yml/runs?event=push&head_sha=' + commit, 'workflow_runs')
    validate_release(release, commit, runs)
    info = plistlib.loads((ROOT / 'Resources/Info.plist').read_bytes())
    policy.require(info == contracts.expected_info(info, 'arm64'), 'Reviewed production updater configuration is missing.')
    policy.require(info.get('SURequireSignedFeed') is True and info.get('SUVerifyUpdateBeforeExtraction') is True,
                   'Signed feed and pre-extraction verification are required.')
    policy.require(args.tag == 'v' + info['CFBundleShortVersionString'] + '-beta.1', 'Tag differs from source version.')
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp); original = work / 'release'; original.mkdir()
        run(['gh', 'release', 'download', args.tag, '--repo', policy.REPOSITORY, '--dir', original])
        # Validate the complete asset set and immutable provenance before selecting either DMG.
        package = policy.validate_package(original, commit)
        policy.verify_assets(policy.pages(client, prefix + f'/releases/{release["id"]}/assets'), package, complete=True)
        release_provenance(client, release, commit, package)
        packages = {'arm64': package, 'x86_64': policy._validate_architecture(original, commit, intel=True)}
        tool, key = signing_tool(work, info)
        for architecture, selected in packages.items():
            contract = contracts.contract_for(architecture)
            directory = work / architecture; directory.mkdir()
            destination = args.output / architecture; destination.mkdir()
            mount = directory / 'mount'; mount.mkdir()
            run(['hdiutil', 'attach', '-readonly', '-nobrowse', '-mountpoint', mount, original / selected['metadata']['filename']])
            app = directory / 'Internal Display.app'
            try: run(['ditto', mount / 'Internal Display.app', app])
            finally: run(['hdiutil', 'detach', mount])
            bundle_info = validate_bundle(app, info, architecture)
            if args.mode == 'notarized': notarize(app, directory)
            archive = destination / f'Internal-Display-{info["CFBundleShortVersionString"]}-beta-build-{info["CFBundleVersion"]}{contract["suffix"]}.zip'
            run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', app, archive])
            signature = run([tool, '--ed-key-file', '-', '-p', archive], input=key).decode().strip()
            run([tool, '--verify', '--ed-key-file', '-', archive, signature], input=key)
            appcast = destination / 'appcast.xml'
            appcast.write_bytes(feed(archive, bundle_info, signature, contracts.ORIGIN, selected['notes'], architecture))
            run([tool, '--ed-key-file', '-', appcast], input=key)
            run([tool, '--verify', '--ed-key-file', '-', appcast], input=key)
            manifest = {'schema': 1, 'commit': commit, 'tag': args.tag, 'build': int(info['CFBundleVersion']),
                        'version': info['CFBundleShortVersionString'], 'archive': archive.name,
                        'sha256': policy.sha256(archive), 'feed_sha256': policy.sha256(appcast),
                        'origin': contracts.ORIGIN, 'compatibility': contract['compatibility']}
            (destination / 'update.json').write_text(json.dumps(manifest, sort_keys=True, indent=2) + '\n')
    print('Both verified signed beta delivery packages prepared; neither feed promoted.')


if __name__ == '__main__':
    try: main()
    except Exception:
        print('Beta delivery preparation failed. No feed was promoted; inspect configuration and retry with the original artifacts.', file=sys.stderr)
        sys.exit(1)
