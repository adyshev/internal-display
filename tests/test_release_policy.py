"""Exercise version gates against isolated Git histories, without credentials."""
import contextlib
import json
import importlib.util
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_policy', ROOT / 'scripts/check-version.py')
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)


class ReleaseVersionPolicy(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='release-policy-test-')
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        synthetic_email = 'test' + '@' + 'example.invalid'
        self.environment = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                                GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL=synthetic_email,
                                GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL=synthetic_email)
        self.git('init', '-q')

    def git(self, *arguments):
        result = subprocess.run(['git', *arguments], cwd=self.folder, env=self.environment,
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()

    def commit(self, version=None, build=None):
        if version is None:
            (self.folder / 'README.md').write_text('# internal-display\nControl your MacBook’s built-in display. Free beta for macOS, open source under MIT.\n')
        else:
            resources = self.folder / 'Resources'
            resources.mkdir(exist_ok=True)
            (resources / 'Info.plist').write_bytes(plistlib.dumps({
                'CFBundleShortVersionString': version, 'CFBundleVersion': str(build),
            }))
        if version is not None:
            release_type = 'major' if version.endswith('.0.0') else ('minor' if version.endswith('.0') else 'patch')
            (self.folder / 'release-plan.json').write_text(json.dumps({'type':release_type,'version':version,'build':build}))
        self.git('add', '.')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', 'Test revision')
        return self.git('rev-parse', 'HEAD')

    @contextlib.contextmanager
    def repository(self):
        previous = Path.cwd()
        try:
            os.chdir(self.folder)
            with patch.dict(os.environ, self.environment, clear=True):
                yield
        finally:
            os.chdir(previous)

    def check(self, base, head, message=None):
        with self.repository():
            if message:
                with self.assertRaisesRegex(POLICY.PolicyError, message):
                    POLICY.check(base, head)
            else:
                return POLICY.check(base, head)

    def test_ordinary_increment_reuses_published_version_without_releasing(self):
        base = self.commit('1.6.12', 32)
        self.git('tag', 'v1.6.12-beta.1', base)
        self.assertEqual(self.check(base, self.commit('1.6.12', 32))[0], '1.6.12')

    def test_release_requires_matching_explicit_semantic_plan(self):
        base = self.commit('1.6.12', 32)
        for version in ('1.6.13', '1.7.0', '2.0.0'):
            self.check(base, self.commit(version, 33))
        self.check(base, self.commit('1.6.14', 33), 'release plan')
        head = self.commit('1.6.13', 33)
        self.git('rm', 'release-plan.json')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'Remove plan')
        self.check(base, self.git('rev-parse', 'HEAD'), 'release plan')

    def test_both_version_and_build_must_increase(self):
        base = self.commit('1.5.3', 16)
        for version, build in [('1.5.3', 17), ('1.5.4', 16), ('1.4.9', 18), ('1.5.5', 15)]:
            with self.subTest(version=version, build=build):
                self.check(base, self.commit(version, build), 'increase both')
        self.assertEqual(self.check(base, self.commit('1.5.4', 17))[0], '1.5.4')

    def test_bootstrap_identity_is_the_reviewed_public_commit(self):
        self.assertEqual(POLICY.APPROVED_BOOTSTRAP, 'cb5e4ea39a42b0b93fca531e9d5361439b4e73dd')

    def test_bootstrap_exception_requires_approved_commit_and_exact_tree(self):
        base = self.commit()
        head = self.commit('1.8.5', 40)
        self.check(base, head, 'approved README-only')
        with patch.object(POLICY, 'APPROVED_BOOTSTRAP', base):
            self.check(base, head)
        self.git('checkout', '-q', base)
        (self.folder / 'unexpected.txt').write_text('Extra file\n')
        invalid_base = self.commit()
        invalid_head = self.commit('1.8.5', 40)
        with patch.object(POLICY, 'APPROVED_BOOTSTRAP', invalid_base):
            self.check(invalid_base, invalid_head, 'approved README-only')

    def test_import_does_not_authorize_release_packaging(self):
        base = self.commit()
        head = self.commit('1.8.5', 40)
        output = self.folder / 'output'
        with self.repository(), patch.object(POLICY, 'APPROVED_BOOTSTRAP', base), \
                patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}), \
                patch('sys.argv', ['check-version.py', '--base', base, '--head', head]):
            self.assertEqual(POLICY.main(), 0)
        self.assertEqual(output.read_text(), 'release=false\n')

    def test_approved_import_requires_exact_version_and_readme(self):
        base = self.commit()
        for version, build in [('1.8.4', 39), ('1.8.5', 41), ('1.9.0', 41)]:
            with self.subTest(version=version, build=build), patch.object(POLICY, 'APPROVED_BOOTSTRAP', base):
                self.check(base, self.commit(version, build), 'import must retain')
        self.git('checkout', '-q', base)
        (self.folder / 'README.md').write_text('# Different bootstrap\n')
        self.git('add', '.')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'Changed bootstrap')
        changed = self.git('rev-parse', 'HEAD')
        with patch.object(POLICY, 'APPROVED_BOOTSTRAP', changed):
            self.check(changed, self.commit('1.8.5', 40), 'approved README-only')

    def test_current_head_and_base_ancestry_are_required(self):
        base = self.commit('1.5.3', 16)
        sibling = self.commit('1.5.4', 17)
        self.git('checkout', '-q', base)
        head = self.commit('1.6.0', 18)
        self.check(base, sibling, 'checkout does not match')
        self.check(sibling, head, 'include the tested base')
        self.check(head, head, 'include the tested base')
        self.check('--all', head, 'full commit SHAs')

    def test_versions_and_builds_cannot_reuse_other_tagged_commits(self):
        base = self.commit('1.5.3', 16)
        previous_release = self.commit('1.5.4', 17)
        self.git('tag', 'beta-test', previous_release)
        self.check(base, self.commit('1.5.4', 18), 'another tagged commit')
        self.check(base, self.commit('1.6.0', 17), 'another tagged commit')
        self.check(base, self.commit('1.6.0', 18))

    def test_version_tag_name_and_immutable_same_commit_rerun(self):
        base = self.commit('1.5.3', 16)
        self.git('tag', 'v1.5.4', base)
        self.check(base, self.commit('1.5.4', 17), 'another tagged commit')
        head = self.commit('1.6.0', 18)
        self.git('tag', 'v1.6.0', head)
        self.check(base, head)

    def test_missing_and_malformed_head_metadata_fail(self):
        base = self.commit('1.5.3', 16)
        for version, build in [('1.5', 17), ('1.05.4', 17), ('1.5.4', '17.1'), ('1.5.4', 0)]:
            with self.subTest(version=version, build=build):
                self.check(base, self.commit(version, build), 'three-part version')
        self.git('rm', '-q', 'Resources/Info.plist')
        self.check(base, self.commit(), 'head commit has no')


if __name__ == '__main__':
    unittest.main()
