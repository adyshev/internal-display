"""Regression checks for specification traceability and immutable release notes."""
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('spec_policy', ROOT / 'scripts/check-specs.py')
POLICY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY)
NOTES = POLICY.NOTES


def entry(version='1.5.4', build=17):
    return f'## [{version}] — build {build}\n\n' + '\n\n'.join(
        f'### {section}\n\n- Descriptive release information covering a concrete behavior.' for section in NOTES.SECTIONS) + '\n'


class SpecAndChangelogPolicy(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spec-policy-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'specs').mkdir()
        (self.root / 'Sources').mkdir()
        (self.root / 'tests').mkdir()
        (self.root / 'Resources').mkdir()
        (self.root / 'Sources/example.c').write_text('/* synthetic source */\n')
        (self.root / 'tests/example.py').write_text('# synthetic test\n')
        self.metadata()
        self.changelog()
        self.records = []
        self.add_spec('ID-001')
        self.add_spec('ID-002', ['ID-001'], code=[])
        self.add_spec('ID-003', ['ID-002'], code=[])
        self.write_index()

    def metadata(self, version='1.5.4', build=17):
        (self.root / 'Resources/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleShortVersionString': version, 'CFBundleVersion': str(build)}))

    def changelog(self, contents=None):
        (self.root / 'CHANGELOG.md').write_text('# Changelog\n\n' + (entry() if contents is None else contents))

    def add_spec(self, identifier, dependencies=None, code=None):
        document = f'specs/{identifier}.md'
        (self.root / document).write_text(f'# {identifier} — Synthetic behavior\n\n' + '\n\n'.join(
            f'## {heading}\n\nConcrete contract and scope for synthetic test fixtures.' for heading in POLICY.SECTIONS))
        self.records.append(dict(id=identifier, title='Synthetic behavior', status='proposed', document=document,
                                 depends_on=dependencies or [], code=['Sources/example.c'] if code is None else code,
                                 tests=['tests/example.py'] if code is None else []))

    def write_index(self):
        (self.root / 'specs/index.json').write_text(json.dumps({'schema_version': 1, 'specs': self.records}))

    def fail_specs(self, expression):
        self.write_index()
        with self.assertRaisesRegex(POLICY.PolicyError, expression):
            POLICY.check_specs(self.root)

    def test_impact_follows_dependants_not_prerequisites(self):
        specs = POLICY.check_specs(self.root)
        self.assertEqual(POLICY.impact(specs, 'Sources/example.c'),
                         {'direct': ['ID-001'], 'transitive': ['ID-002', 'ID-003']})
        self.assertEqual(POLICY.impact(specs, 'specs/ID-003.md'),
                         {'direct': ['ID-003'], 'transitive': []})
        self.assertEqual(POLICY.impact(specs, 'deleted-file.md'), {'direct': [], 'transitive': []})
        with self.assertRaises(POLICY.PolicyError):
            POLICY.impact(specs, '../outside.md')

    def test_unknown_dependency_and_cycle_fail(self):
        self.records[0]['depends_on'] = ['ID-099']
        self.fail_specs('unknown spec ID')
        self.records[0]['depends_on'] = ['ID-003']
        self.fail_specs('contains a cycle')
        self.records[0]['depends_on'] = ['ID-001']
        self.fail_specs('contains a cycle')

    def test_missing_escaping_and_absolute_references_fail(self):
        for reference in ('Sources/missing.c', '../outside.c', '/outside.c', 'Sources\\example.c', './Sources/example.c'):
            with self.subTest(reference=reference):
                self.records[0]['code'] = [reference]
                self.fail_specs('reference')
        with tempfile.TemporaryDirectory(prefix='spec-policy-outside-') as outside:
            target = Path(outside) / 'external.c'
            target.write_text('outside repository')
            (self.root / 'Sources/escape.c').symlink_to(target)
            self.records[0]['code'] = ['Sources/escape.c']
            self.fail_specs('escapes the repository')

    def test_duplicate_unknown_and_invalid_record_fields_fail(self):
        self.records[0]['status'] = 'completed'
        self.fail_specs('allowed status')
        self.records[0]['status'] = 'proposed'
        self.records[0]['unexpected'] = True
        self.fail_specs('unknown fields')
        del self.records[0]['unexpected']
        self.records[1]['id'] = 'ID-001'
        self.fail_specs('unique identifiers')

    def test_implemented_specs_need_code_and_test_evidence(self):
        self.records[1]['status'] = 'implemented'
        self.fail_specs('require code and test references')
        self.records[1]['status'] = 'validated'
        self.fail_specs('require code and test references')

    def test_spec_document_id_and_sections_are_checked(self):
        path = self.root / self.records[0]['document']
        original = path.read_text()
        path.write_text(original.replace('# ID-001', '# ID-099'))
        self.fail_specs('heading')
        path.write_text(original.replace('## Behavior', '## Unrelated'))
        self.fail_specs('template sections')
        path.write_text(original.replace('Concrete contract and scope for synthetic test fixtures.', '', 1))
        self.fail_specs('concrete descriptions')

    def test_current_release_matches_exact_version_and_build(self):
        self.assertEqual(NOTES.current_entry(self.root).text, entry())
        self.metadata('1.5.5', 17)
        with self.assertRaisesRegex(POLICY.PolicyError, 'match.*exactly'):
            NOTES.current_entry(self.root)
        self.metadata('1.5.4', 18)
        with self.assertRaisesRegex(POLICY.PolicyError, 'match.*exactly'):
            NOTES.current_entry(self.root)

    def test_empty_placeholder_short_or_missing_sections_fail(self):
        for change in ('', '- TODO: write final release notes.', '- None.'):
            with self.subTest(change=change):
                self.changelog(entry().replace('- Descriptive release information covering a concrete behavior.', change, 1))
                with self.assertRaisesRegex(POLICY.PolicyError, 'descriptive bullets'):
                    NOTES.current_entry(self.root)
        self.changelog(entry().replace('### Fixed', '### Repairs'))
        with self.assertRaisesRegex(POLICY.PolicyError, 'sections in order'):
            NOTES.current_entry(self.root)

    def test_duplicate_out_of_order_or_malformed_versions_fail(self):
        for extra in (entry(), entry('1.5.5', 18), entry('1.5.3', 17)):
            with self.subTest(extra=extra.splitlines()[0]):
                self.changelog(entry() + '\n' + extra)
                with self.assertRaisesRegex(POLICY.PolicyError, 'decreasing'):
                    NOTES.current_entry(self.root)
        self.changelog(entry().replace('1.5.4', '1.05.4'))
        with self.assertRaisesRegex(POLICY.PolicyError, 'release headings'):
            NOTES.current_entry(self.root)

    def test_release_notes_do_not_include_other_versions(self):
        self.changelog(entry() + '\n' + entry('1.5.3', 16))
        self.assertEqual(NOTES.current_entry(self.root).text, entry())

    def git(self, *args):
        synthetic_email = 'test' + '@' + 'example.invalid'
        environment = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1',
                           GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL=synthetic_email,
                           GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL=synthetic_email)
        return subprocess.run(['git', *args], cwd=self.root, env=environment, capture_output=True,
                              text=True, check=True).stdout.strip()

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'Synthetic base')
        return self.git('rev-parse', 'HEAD')

    def test_history_requires_new_entry_and_preserves_previous_notes(self):
        self.git('init', '-q')
        base = self.commit()
        POLICY.check_history(base, self.root)
        self.changelog(entry().replace('concrete behavior', 'altered behavior'))
        with self.assertRaises(POLICY.PolicyError):
            POLICY.check_history(base, self.root)
        self.changelog(entry())
        self.metadata('1.5.5', 18)
        self.changelog(entry('1.5.5', 18) + '\n' + entry())
        POLICY.check_history(base, self.root)
        self.changelog(entry('1.5.5', 18) + '\n' + entry().replace('concrete behavior', 'different behavior'))
        with self.assertRaisesRegex(POLICY.PolicyError, 'preserve all previous'):
            POLICY.check_history(base, self.root)
        with self.assertRaisesRegex(POLICY.PolicyError, 'full commit SHA'):
            POLICY.check_history('main', self.root)

    def test_only_approved_exact_readme_bootstrap_skips_history(self):
        self.git('init', '-q')
        (self.root / 'README.md').write_text('# internal-display\nControl your MacBook’s built-in display. Free beta for macOS, open source under MIT.\n')
        self.git('add', 'README.md')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'Synthetic initial README')
        base = self.git('rev-parse', 'HEAD')
        with self.assertRaisesRegex(POLICY.PolicyError, 'approved README-only'):
            POLICY.check_history(base, self.root)
        with patch.object(POLICY, 'APPROVED_BOOTSTRAP', base):
            POLICY.check_history(base, self.root)
        (self.root / 'README.md').write_text('# Different README\n')
        self.git('add', 'README.md')
        self.git('-c', 'commit.gpgsign=false', 'commit', '-qm', 'Synthetic changed README')
        other = self.git('rev-parse', 'HEAD')
        with patch.object(POLICY, 'APPROVED_BOOTSTRAP', other):
            with self.assertRaisesRegex(POLICY.PolicyError, 'approved README-only'):
                POLICY.check_history(other, self.root)


if __name__ == '__main__':
    unittest.main()
