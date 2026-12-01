"""Validate release metadata and a fresh signed bundle without launching code."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BundleResources(unittest.TestCase):
    def test_metadata_preserves_identity_and_supported_runtime(self):
        with (ROOT / 'Resources/Info.plist').open('rb') as stream:
            info = plistlib.load(stream)
        self.assertEqual(info['CFBundleIdentifier'], 'local.dotfiles.InternalDisplay')
        self.assertEqual(info['CFBundleExecutable'], 'InternalDisplay')
        self.assertEqual(info['CFBundleIconFile'], 'AppIcon')
        self.assertEqual(info['CFBundleDisplayName'], 'Internal Display')
        self.assertEqual(info['CFBundleDevelopmentRegion'], 'en')
        self.assertEqual(info['LSApplicationCategoryType'], 'public.app-category.utilities')
        self.assertEqual(info['LSMinimumSystemVersion'], '26.0')
        self.assertRegex(info['CFBundleShortVersionString'], r'^\d+\.\d+\.\d+$')
        self.assertGreater(int(info['CFBundleVersion']), 0)
        self.assertIs(info['LSUIElement'], True)
        self.assertIs(info['SURequireSignedFeed'], True)
        self.assertIs(info['SUVerifyUpdateBeforeExtraction'], True)
        self.assertEqual(info['SUSignedFeedFailureExpirationInterval'], 0)
        self.assertIs(info['IDUpdateDistributionReady'], True)
        self.assertEqual(info['SUFeedURL'], 'https://updates.display.heet.me/updates/beta/appcast.xml')
        self.assertEqual(info['SUPublicEDKey'], 'OchlKH/RTuR8llzNAIsA1wTNG8ZHquyLs+hqzcK3nuU=')
        self.assertIs(info['SUEnableSystemProfiling'], False)
        self.assertIs(info['SUEnableAutomaticChecks'], False)
        self.assertIs(info['SUAutomaticallyUpdate'], False)
        self.assertNotIn('IDReportDistributionReady', info)
        self.assertNotIn('IDReportEndpoint', info)
        self.assertIs(info['LSMultipleInstancesProhibited'], True)

    def test_privacy_manifest_declares_only_audited_local_uses(self):
        with (ROOT / 'Resources/PrivacyInfo.xcprivacy').open('rb') as stream:
            privacy = plistlib.load(stream)
        self.assertIs(privacy['NSPrivacyTracking'], False)
        self.assertNotIn('NSPrivacyTrackingDomains', privacy)
        self.assertEqual(privacy['NSPrivacyCollectedDataTypes'], [])
        reasons = {
            entry['NSPrivacyAccessedAPIType']: entry['NSPrivacyAccessedAPITypeReasons']
            for entry in privacy['NSPrivacyAccessedAPITypes']
        }
        self.assertEqual(len(privacy['NSPrivacyAccessedAPITypes']), len(reasons))
        self.assertEqual(reasons, {
            'NSPrivacyAccessedAPICategoryUserDefaults': ['CA92.1'],
            'NSPrivacyAccessedAPICategorySystemBootTime': ['35F9.1'],
        })


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('xcrun'), 'macOS build tools required')
class SignedBundlePackaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='internal-display-bundle-')
        cls.output = Path(cls.temporary.name) / 'fresh build'
        cls.app = cls.output / 'Internal Display.app'
        build = subprocess.run(['bash', str(ROOT / 'build.sh'), str(cls.output)],
                               capture_output=True, text=True, timeout=180)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stdout + build.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_bundle_contains_only_executables_metadata_and_declared_resources(self):
        self.assertEqual((self.app / 'Contents/Info.plist').read_bytes(),
                         (ROOT / 'Resources/Info.plist').read_bytes())
        self.assertEqual((self.app / 'Contents/Resources/PrivacyInfo.xcprivacy').read_bytes(),
                         (ROOT / 'Resources/PrivacyInfo.xcprivacy').read_bytes())
        import importlib.util
        spec = importlib.util.spec_from_file_location('bundle_policy', ROOT / 'scripts/package-dmg.py')
        policy = importlib.util.module_from_spec(spec); spec.loader.exec_module(policy)
        policy.bundle_metadata(self.app)
        icon = (self.app / "Contents/Resources/AppIcon.icns").read_bytes()
        self.assertEqual(icon[:4], b"icns")
        self.assertEqual(int.from_bytes(icon[4:8], "big"), len(icon))
        for representation in (b"ic07", b"ic08", b"ic09", b"ic10", b"ic11", b"ic12", b"ic13", b"ic14"):
            self.assertIn(representation, icon)


    def test_signed_bundle_preserves_project_and_third_party_notices_verbatim(self):
        for source, bundled in (
            ('LICENSE', 'LICENSE'),
            ('THIRD-PARTY-NOTICES.md', 'THIRD-PARTY-NOTICES.md'),
            ('Dependencies/Sparkle-LICENSE.txt', 'Sparkle-LICENSE.txt'),
        ):
            with self.subTest(notice=bundled):
                self.assertEqual((self.app / 'Contents/Resources' / bundled).read_bytes(),
                                 (ROOT / source).read_bytes())

    def test_helpers_and_outer_bundle_have_valid_local_signatures(self):
        for relative in ('Contents/MacOS/KeyboardBacklight', 'Contents/MacOS/PanelPower', ''):
            with self.subTest(target=relative or 'app'):
                target = self.app / relative
                result = subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(target)],
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                signature = subprocess.run(['/usr/bin/codesign', '--display', '--verbose=2', str(target)],
                                           capture_output=True, text=True, timeout=10)
                self.assertEqual(signature.returncode, 0, signature.stderr)
                self.assertIn('Signature=adhoc', signature.stderr)

    def test_existing_bundle_is_refused_without_changes(self):
        before = {str(path.relative_to(self.app)): path.read_bytes()
                  for path in self.app.rglob('*') if path.is_file()}
        result = subprocess.run(['bash', str(ROOT / 'build.sh'), str(self.output)],
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Output already exists:', result.stderr)
        after = {str(path.relative_to(self.app)): path.read_bytes()
                 for path in self.app.rglob('*') if path.is_file()}
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
