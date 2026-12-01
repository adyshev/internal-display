"""Packaging tests use fake files/tools; optional real DMG test never launches app."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('package_dmg', ROOT / 'scripts/package-dmg.py')
dmg = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dmg)
COMMIT = 'a' * 40
NOTICES = {
    'Contents/Resources/LICENSE': ROOT / 'LICENSE',
    'Contents/Resources/THIRD-PARTY-NOTICES.md': ROOT / 'THIRD-PARTY-NOTICES.md',
    'Contents/Resources/Sparkle-LICENSE.txt': ROOT / 'Dependencies/Sparkle-LICENSE.txt',
}


def fake_bundle(parent, architecture=None):
    app = parent / dmg.APP_NAME
    files, directories, links = dmg.bundle_layout(architecture)
    for directory in sorted(directories, key=len):
        (app / directory).mkdir(parents=True, exist_ok=True)
    for name in files:
        path = app / name
        path.write_bytes(b'synthetic signed bytes')
        entry = dmg.FRAMEWORK_ENTRIES.get(name.removeprefix(dmg.FRAMEWORK_PREFIX), {}) if name.startswith(dmg.FRAMEWORK_PREFIX) else {}
        path.chmod(0o755 if name.startswith('Contents/MacOS/') or entry.get('executable') else 0o644)
    for name, source in NOTICES.items():
        (app / name).write_bytes(source.read_bytes())
    for name, target in links.items():
        (app / name).symlink_to(target)
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps({
        'CFBundleIdentifier': dmg.BUNDLE_ID, 'CFBundleName': 'Internal Display',
        'CFBundleExecutable': 'InternalDisplay', 'CFBundlePackageType': 'APPL',
        'CFBundleShortVersionString': '1.2.3', 'CFBundleVersion': '4',
        'IDUpdateDistributionReady': True,
        'LSMinimumSystemVersion': '12.0' if architecture == 'x86_64' else '26.0',
        'SUFeedURL': 'https://updates.display.heet.me/updates/beta/' + ('intel/' if architecture == 'x86_64' else '') + 'appcast.xml',
        'SURequireSignedFeed': True, 'SUVerifyUpdateBeforeExtraction': True,
        'SUSignedFeedFailureExpirationInterval': 0, 'SUEnableSystemProfiling': False,
    }))
    return app


class FakeTools:
    def __init__(self, fail=None, extra_file=False, signature='adhoc'):
        self.calls = []
        self.fail = fail
        self.extra_file = extra_file
        self.signature = signature
        self.stage = None

    def __call__(self, command, label, timeout=120):
        self.calls.append(command)
        if command[1] == self.fail:
            raise dmg.PackageError(f'{label} failed.')
        if command[0] == '/usr/bin/codesign':
            return types.SimpleNamespace(stderr=f'Signature={self.signature}\n', stdout='', returncode=0)
        action = command[1]
        if action == 'create':
            self.stage = Path(command[command.index('-srcfolder') + 1])
            Path(command[-1]).write_bytes(b'synthetic disk image')
        elif action == 'attach':
            mount = Path(command[command.index('-mountpoint') + 1])
            shutil.copytree(self.stage, mount, dirs_exist_ok=True, symlinks=True)
            if self.extra_file:
                (mount / 'unexpected.txt').write_text('synthetic unreviewed content')
        elif action == 'detach':
            mount = Path(command[-1])
            for path in mount.iterdir():
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                else:
                    path.unlink()
        return types.SimpleNamespace(stderr='', stdout='', returncode=0)


class DMGPackaging(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='internal-display-package-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = fake_bundle(self.root)
        entries = {key: dict(value, sha256=hashlib.sha256(b'synthetic signed bytes').hexdigest()) if 'sha256' in value else value
                   for key, value in dmg.FRAMEWORK_ENTRIES.items()}
        patcher = mock.patch.object(dmg, 'FRAMEWORK_ENTRIES', entries)
        patcher.start(); self.addCleanup(patcher.stop)
        self.notes = self.root / 'notes.md'
        self.note_bytes = '# Internal test\n\nChanges — clear release notes.\n'.encode('utf-8')
        self.notes.write_bytes(self.note_bytes)
        self.output = self.root / 'new release'
        self.tools = FakeTools()

    def package(self):
        return dmg.package(self.app, self.output, COMMIT, self.notes, self.tools)

    def change_info(self, key, value):
        path = self.app / 'Contents/Info.plist'
        info = plistlib.loads(path.read_bytes())
        info[key] = value
        path.write_bytes(plistlib.dumps(info))

    def test_intel_package_checks_architecture_and_uses_distinct_names(self):
        shutil.rmtree(self.app)
        self.app = fake_bundle(self.root, 'x86_64')
        def runner(command, label, timeout=120):
            if command[0] == '/usr/bin/lipo':
                return types.SimpleNamespace(stdout='x86_64\n', stderr='', returncode=0)
            return self.tools(command, label, timeout)
        data = dmg.package(self.app, self.output, COMMIT, self.notes, runner, architecture='x86_64')
        self.assertEqual(data['architecture'], 'x86_64')
        self.assertTrue(data['filename'].endswith('-Intel.dmg'))
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {data['filename'], 'release-intel.json', 'SHA256SUMS-Intel', 'RELEASE-NOTES-Intel.md'})

    def test_wrong_architecture_is_rejected_before_packaging(self):
        shutil.rmtree(self.app)
        self.app = fake_bundle(self.root, 'x86_64')
        def runner(command, label, timeout=120):
            if command[0] == '/usr/bin/lipo':
                return types.SimpleNamespace(stdout='arm64\n', stderr='', returncode=0)
            return self.tools(command, label, timeout)
        with self.assertRaises(dmg.PackageError):
            dmg.package(self.app, self.output, COMMIT, self.notes, runner, architecture='x86_64')
        self.assertFalse(self.output.exists())

    def test_architecture_profile_cannot_select_another_feed(self):
        with self.assertRaisesRegex(dmg.PackageError, 'update configuration'):
            dmg.bundle_metadata(self.app, 'x86_64')
        shutil.rmtree(self.app)
        self.app = fake_bundle(self.root, 'x86_64')
        self.assertEqual(dmg.bundle_metadata(self.app, 'x86_64'), ('1.2.3', '4'))
        for architecture in (None, 'arm64'):
            with self.assertRaisesRegex(dmg.PackageError, 'update configuration'):
                dmg.bundle_metadata(self.app, architecture)
        for unexpected in ('Contents/Frameworks/Unexpected.framework',):
            path = self.app / unexpected
            path.write_bytes(b'unreviewed dependency')
            with self.assertRaisesRegex(dmg.PackageError, 'allowlist'):
                dmg.bundle_metadata(self.app, 'x86_64')
            path.unlink()

    def test_both_architectures_require_secure_update_configuration(self):
        for architecture in ('arm64', 'x86_64'):
            shutil.rmtree(self.app)
            self.app = fake_bundle(self.root, architecture)
            original = (self.app / 'Contents/Info.plist').read_bytes()
            invalid = [('IDUpdateDistributionReady', value) for value in (False, '', 0, 1)]
            invalid += [('SURequireSignedFeed', False), ('SUVerifyUpdateBeforeExtraction', False),
                        ('SUSignedFeedFailureExpirationInterval', 60),
                        ('SUSignedFeedFailureExpirationInterval', False),
                        ('SUEnableSystemProfiling', True), ('LSMinimumSystemVersion', '10.15.7'),
                        ('SUFeedURL', 'https://elsewhere.example.test/appcast.xml')]
            for key, value in invalid:
                with self.subTest(architecture=architecture, key=key, value=value):
                    self.change_info(key, value)
                    with self.assertRaisesRegex(dmg.PackageError, 'update configuration'):
                        dmg.bundle_metadata(self.app, architecture)
                    (self.app / 'Contents/Info.plist').write_bytes(original)

    def test_intel_requires_the_locked_sparkle_framework(self):
        shutil.rmtree(self.app)
        self.app = fake_bundle(self.root, 'x86_64')
        entry = next(name for name, value in dmg.FRAMEWORK_ENTRIES.items() if 'sha256' in value)
        path = self.app / (dmg.FRAMEWORK_PREFIX + entry)
        path.write_bytes(b'changed dependency')
        with self.assertRaisesRegex(dmg.PackageError, 'pinned framework'):
            dmg.bundle_metadata(self.app, 'x86_64')
        shutil.rmtree(self.app / 'Contents/Frameworks/Sparkle.framework')
        with self.assertRaisesRegex(dmg.PackageError, 'allowlist'):
            dmg.bundle_metadata(self.app, 'x86_64')

    def test_success_has_exact_artifacts_metadata_checksum_and_verbatim_notes(self):
        source_before = {p.relative_to(self.app): p.read_bytes() for p in self.app.rglob('*') if p.is_file()}
        metadata = self.package()
        filename = 'Internal-Display-1.2.3-beta-build-4.dmg'
        digest = hashlib.sha256((self.output / filename).read_bytes()).hexdigest()
        self.assertEqual({p.name for p in self.output.iterdir()},
                         {filename, 'SHA256SUMS', 'release.json', 'RELEASE-NOTES.md'})
        self.assertEqual(metadata, {
            'schema': 1, 'version': '1.2.3', 'build': '4', 'commit': COMMIT,
            'filename': filename, 'sha256': digest, 'distribution': 'beta',
            'signing': 'adhoc', 'notarized': False,
        })
        self.assertEqual(json.loads((self.output / 'release.json').read_text()), metadata)
        self.assertEqual((self.output / 'SHA256SUMS').read_text(), f'{digest}  {filename}\n')
        self.assertEqual((self.output / 'RELEASE-NOTES.md').read_bytes(), self.note_bytes)
        self.assertEqual({p.relative_to(self.app): p.read_bytes() for p in self.app.rglob('*') if p.is_file()},
                         source_before)

    def test_tool_calls_only_signatures_and_readonly_nonbrowsing_image_operations(self):
        self.package()
        self.assertEqual({c[0] for c in self.tools.calls}, {'/usr/bin/codesign', '/usr/bin/hdiutil'})
        image_commands = [c for c in self.tools.calls if c[0] == '/usr/bin/hdiutil']
        self.assertEqual([c[1] for c in image_commands], ['create', 'verify', 'attach', 'detach'])
        create, _, attach, _ = image_commands
        self.assertEqual(create[create.index('-format') + 1], 'UDZO')
        self.assertIn('-nospotlight', create)
        self.assertNotIn('-ov', create)
        for option in ('-readonly', '-nobrowse', '-noautoopen', '-noautofsck', '-mountpoint'):
            self.assertIn(option, attach)
        self.assertEqual(sum(c[1] == '--verify' for c in self.tools.calls), 12)
        self.assertEqual(sum(c[1] == '--display' for c in self.tools.calls), 12)

    def test_required_notices_survive_staging_and_readonly_image_verification(self):
        observed = []
        expected = {name: source.read_bytes() for name, source in NOTICES.items()}

        def runner(command, label, timeout=120):
            result = self.tools(command, label, timeout)
            if command[0] == '/usr/bin/hdiutil' and command[1] in ('create', 'attach'):
                folder = self.tools.stage if command[1] == 'create' else Path(command[command.index('-mountpoint') + 1])
                observed.append({name: (folder / dmg.APP_NAME / name).read_bytes() for name in NOTICES})
            return result

        dmg.package(self.app, self.output, COMMIT, self.notes, runner)
        self.assertEqual(observed, [expected, expected])

    def test_both_architectures_require_complete_unmodified_notices(self):
        for architecture in ('arm64', 'x86_64'):
            shutil.rmtree(self.app)
            self.app = fake_bundle(self.root, architecture)
            for name, source in NOTICES.items():
                with self.subTest(architecture=architecture, notice=name):
                    path = self.app / name
                    path.unlink()
                    with self.assertRaisesRegex(dmg.PackageError, 'allowlist'):
                        dmg.bundle_metadata(self.app, architecture)
                    path.write_bytes(b'Changed license notice')
                    with self.assertRaisesRegex(dmg.PackageError, 'notice'):
                        dmg.bundle_metadata(self.app, architecture)
                    path.write_bytes(source.read_bytes())
                    self.assertEqual(dmg.bundle_metadata(self.app, architecture), ('1.2.3', '4'))

    def test_mounted_notice_tampering_detaches_and_withholds_release_metadata(self):
        for index, name in enumerate(NOTICES):
            with self.subTest(notice=name):
                output = self.root / f'tampered-notice-{index}'

                def runner(command, label, timeout=120):
                    result = self.tools(command, label, timeout)
                    if command[0] == '/usr/bin/hdiutil' and command[1] == 'attach':
                        mount = Path(command[command.index('-mountpoint') + 1])
                        (mount / dmg.APP_NAME / name).write_bytes(b'Changed mounted notice')
                    return result

                with self.assertRaisesRegex(dmg.PackageError, 'notice'):
                    dmg.package(self.app, output, COMMIT, self.notes, runner)
                self.assertEqual(self.tools.calls[-1][1], 'detach')
                self.assertFalse((output / 'release.json').exists())
                self.assertFalse((output / 'SHA256SUMS').exists())

    def test_existing_output_is_not_changed(self):
        self.output.mkdir()
        sentinel = self.output / 'keep'
        sentinel.write_bytes(b'unchanged')
        with self.assertRaisesRegex(dmg.PackageError, 'Output already exists'):
            self.package()
        self.assertEqual(sentinel.read_bytes(), b'unchanged')
        self.assertEqual(list(self.output.iterdir()), [sentinel])
        self.assertFalse(any(c[0] == '/usr/bin/hdiutil' for c in self.tools.calls))

    def test_pinned_framework_tampering_is_rejected(self):
        entry = next(name for name, value in dmg.FRAMEWORK_ENTRIES.items() if 'sha256' in value)
        path = self.app / (dmg.FRAMEWORK_PREFIX + entry)
        path.write_bytes(b'changed dependency')
        with self.assertRaisesRegex(dmg.PackageError, 'pinned framework'):
            dmg.bundle_metadata(self.app)

    def test_output_symlink_and_output_inside_bundle_are_refused(self):
        self.output.symlink_to(self.root / 'absent')
        with self.assertRaisesRegex(dmg.PackageError, 'Output already exists'):
            self.package()
        self.output.unlink()
        self.output = self.app / 'export'
        with self.assertRaisesRegex(dmg.PackageError, 'outside the input bundle'):
            self.package()
        self.assertFalse(self.output.exists())

    def test_output_creation_race_is_refused(self):
        original = Path.mkdir

        def raced(path, *args, **kwargs):
            if path == self.output:
                original(path)
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, 'mkdir', raced):
            with self.assertRaisesRegex(dmg.PackageError, 'Output already exists'):
                self.package()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_wrong_bundle_identity_and_bad_versions_are_refused(self):
        for key, value in (
            ('CFBundleIdentifier', 'invalid.application'),
            ('CFBundleExecutable', 'Unexpected'), ('CFBundlePackageType', 'BNDL'),
            ('CFBundleShortVersionString', '1.2/other'),
            ('CFBundleShortVersionString', '01.2.3'),
            ('CFBundleVersion', '0'), ('CFBundleVersion', 4),
        ):
            with self.subTest(key=key, value=value):
                original = (self.app / 'Contents/Info.plist').read_bytes()
                self.change_info(key, value)
                with self.assertRaises(dmg.PackageError):
                    self.package()
                self.assertFalse(self.output.exists())
                (self.app / 'Contents/Info.plist').write_bytes(original)

    def test_extra_or_missing_bundle_contents_are_refused(self):
        extra = self.app / 'Contents/diagnostic.txt'
        extra.write_bytes(b'synthetic private content')
        with self.assertRaisesRegex(dmg.PackageError, 'allowlist'):
            self.package()
        extra.unlink()
        (self.app / 'Contents/MacOS/PanelPower').unlink()
        with self.assertRaisesRegex(dmg.PackageError, 'allowlist'):
            self.package()

    def test_bundle_symlinks_hardlinks_and_nonexecutable_helpers_are_refused(self):
        target = self.app / 'Contents/MacOS/PanelPower'
        target.chmod(0o644)
        with self.assertRaisesRegex(dmg.PackageError, 'execute permission'):
            self.package()
        target.chmod(0o755)
        hardlink = self.root / 'extra link'
        os.link(target, hardlink)
        with self.assertRaisesRegex(dmg.PackageError, 'hard links'):
            self.package()
        hardlink.unlink()
        target.unlink()
        target.symlink_to(self.app / 'Contents/MacOS/InternalDisplay')
        with self.assertRaisesRegex(dmg.PackageError, 'bundle link|links and special'):
            self.package()

    def test_malformed_plist_is_refused(self):
        for content in (b'invalid plist', b'<?xml version="1.0"?><plist><dict>'):
            (self.app / 'Contents/Info.plist').write_bytes(content)
            with self.assertRaisesRegex(dmg.PackageError, 'metadata is invalid'):
                self.package()

    def test_invalid_commit_and_notes_are_refused_before_commands(self):
        for commit in ('short', 'A' * 40, '../' + 'a' * 40):
            with self.assertRaisesRegex(dmg.PackageError, 'Commit'):
                dmg.package(self.app, self.output, commit, self.notes, self.tools)
        for content in (b'', b' \n', b'\x00', b'\xff'):
            self.notes.write_bytes(content)
            with self.assertRaises(dmg.PackageError):
                self.package()
        self.assertEqual(self.tools.calls, [])

    def test_nonadhoc_and_invalid_signatures_cannot_be_packaged(self):
        for tools in (FakeTools(signature='different'), FakeTools(fail='--verify')):
            self.tools = tools
            with self.assertRaises(dmg.PackageError):
                self.package()
            self.assertFalse(self.output.exists())

    def test_create_verify_and_attach_failures_never_emit_release_metadata(self):
        for action in ('create', 'verify', 'attach'):
            with self.subTest(action=action):
                self.output = self.root / action
                self.tools = FakeTools(fail=action)
                with self.assertRaises(dmg.PackageError):
                    self.package()
                self.assertFalse((self.output / 'release.json').exists())
                self.assertFalse((self.output / 'SHA256SUMS').exists())
                self.assertFalse(any(p.name.startswith('.package-') for p in self.output.iterdir()))
                if action == 'attach':
                    self.assertEqual(self.tools.calls[-1][1], 'detach')

    def test_unexpected_mounted_file_detaches_and_withholds_metadata(self):
        self.tools = FakeTools(extra_file=True)
        with self.assertRaisesRegex(dmg.PackageError, 'unexpected files'):
            self.package()
        self.assertEqual(self.tools.calls[-1][1], 'detach')
        self.assertFalse((self.output / 'release.json').exists())

    def test_detach_failure_retains_mount_and_withholds_metadata(self):
        self.tools = FakeTools(fail='detach')
        with self.assertRaisesRegex(dmg.PackageError, 'manual recovery'):
            self.package()
        work = list(self.output.glob('.package-*'))
        self.assertEqual(len(work), 1)
        self.assertTrue((work[0] / 'mount' / dmg.APP_NAME).is_dir())
        self.assertFalse((self.output / 'release.json').exists())

    def test_tool_failure_does_not_echo_diagnostics(self):
        diagnostic = 'synthetic private diagnostic payload'
        result = subprocess.CompletedProcess([], 1, stdout=diagnostic, stderr=diagnostic)
        with mock.patch.object(subprocess, 'run', return_value=result):
            with self.assertRaises(dmg.PackageError) as raised:
                dmg.run_tool(['/usr/bin/codesign'], 'Verification')
        self.assertEqual(str(raised.exception), 'Verification failed.')
        self.assertNotIn(diagnostic, str(raised.exception))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('RUN_DMG_INTEGRATION') == '1',
                     'explicit RUN_DMG_INTEGRATION=1 on macOS required; never launches app')
class DMGIntegration(unittest.TestCase):
    def test_fresh_build_packages_verifies_and_detaches_without_launching(self):
        with tempfile.TemporaryDirectory(prefix='internal-display-dmg-integration-') as directory:
            root = Path(directory)
            build = subprocess.run(['bash', str(ROOT / 'build.sh'), str(root / 'fresh build')],
                                   capture_output=True, text=True, timeout=180)
            self.assertEqual(build.returncode, 0, 'Fresh test build failed.')
            notes = root / 'notes.md'
            notes.write_text('# Packaging validation\n\nInternal build; no hardware trial.\n')
            output = root / 'release'
            metadata = dmg.package(root / 'fresh build' / dmg.APP_NAME, output, COMMIT, notes)
            self.assertEqual(metadata['distribution'], 'beta')
            self.assertFalse(metadata['notarized'])
            self.assertEqual(len(list(output.iterdir())), 4)
            self.assertEqual(hashlib.sha256((output / metadata['filename']).read_bytes()).hexdigest(),
                             metadata['sha256'])


if __name__ == '__main__':
    unittest.main()
