"""Synthetic canaries exercise repository privacy checks without real data."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('source_export', Path(__file__).resolve().parents[1] / 'scripts/check-source-export.py')
export = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(export)


class SourceExport(unittest.TestCase):
    def test_personal_content_is_rejected_without_echoing_payload(self):
        for value in ('/' + 'Users/' + 'synthetic/file', 'example' + '@' + 'invalid.test',
                      'ghp_' + 'x' * 36, '-----BEGIN ' + 'PRIVATE KEY-----'):
            with self.subTest(kind=value.split('/')[0]):
                issues = export.inspect('docs/example.md', value.encode())
                self.assertTrue(issues)
                self.assertNotIn(value, str(issues))

    def test_personal_addresses_are_not_exempt_in_runtime_or_docs(self):
        address = b'person' + b'@invalid.test'
        for name in ('Sources/BugReporting.swift', 'docs/PRIVACY.md', 'Sources/unrelated.swift'):
            self.assertIn('email address', export.inspect(name, address))

    def test_only_exact_reviewed_readme_images_are_allowed(self):
        root = Path(__file__).resolve().parents[1]
        for name in ('window-settings-light.png', 'window-settings-dark.png',
                     'window-statistics-light.png', 'window-statistics-dark.png'):
            path = 'docs/images/' + name
            data = (root / path).read_bytes()
            self.assertEqual(export.inspect(path, data), [])
            self.assertTrue(export.inspect(path, data + b' changed'))
            self.assertTrue(export.inspect('docs/images/unreviewed.png', data))
            self.assertTrue(export.inspect(path, data, '120000'))

    def test_private_files_binary_and_symlinks_are_rejected(self):
        for name, content, mode in (
            ('diagnostics/local/session.txt', b'private', '100644'),
            ('docs/evidence/screen.png', b'fake', '100644'),
            ('.env.production', b'private', '100644'),
            ('signing.p12', b'private', '100644'),
            ('Sources/link', b'', '120000'),
            ('Sources/data', b'\xff\x00', '100644'),
        ):
            self.assertTrue(export.inspect(name, content, mode))

    def test_system_paths_models_and_repository_names_are_allowed(self):
        content = b'/System/Library/PrivateFrameworks Mac16,13 macOS 27.0.1 github.com/adyshev/internal-display-app'
        self.assertEqual(export.inspect('Sources/example.c', content), [])


class PublicLicenseBoundary(unittest.TestCase):
    def test_only_exact_upstream_license_is_exempt(self):
        data = (Path(__file__).resolve().parents[1] / 'Dependencies/Sparkle-LICENSE.txt').read_bytes()
        self.assertEqual(export.inspect('Dependencies/Sparkle-LICENSE.txt', data), [])
        self.assertIn('email address', export.inspect('Dependencies/Sparkle-LICENSE.txt', data + b' changed'))
        self.assertIn('email address', export.inspect('Sources/copy.txt', data))


if __name__ == '__main__':
    unittest.main()
