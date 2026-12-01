"""Adversarial publisher tests use synthetic files and an in-memory GitHub API."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('publish_release', ROOT / 'scripts/publish-release.py')
PUBLISH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PUBLISH)
COMMIT, BASE, HEAD = 'a' * 40, 'b' * 40, 'c' * 40
ARTIFACT_DIGEST = 'd' * 64
PREFIX = 'repos/' + PUBLISH.REPOSITORY
NOTES = '''## [1.5.4] — build 17

### Added
- Added a verified internal distribution package.

### Changed
- Changed the private release validation workflow.

### Fixed
- Fixed retry handling for unchanged release files.

### Known limitations
- Developer signing and public distribution remain unavailable.
'''


class FakeGitHub:
    def __init__(self):
        self.calls, self.uploads, self.releases, self.assets = [], [], [], []
        self.fail_after_upload = False
        self.fail_after_create = False
        self.data = {
            PREFIX: {'id': 1, 'private': False, 'full_name': PUBLISH.REPOSITORY, 'default_branch': 'main'},
            PREFIX + '/actions/runs/20': {
                'id': 20, 'run_attempt': 1, 'event': 'push', 'head_branch': 'main', 'head_sha': COMMIT,
                'path': PUBLISH.WORKFLOW, 'workflow_id': 40, 'repository': {'id': 1}, 'head_repository': {'id': 1},
            },
            PREFIX + '/actions/runs/20/attempts/1/jobs': {'jobs': [{
                'name': 'app-ci', 'status': 'completed', 'conclusion': 'success', 'run_id': 20,
                'head_sha': COMMIT, 'started_at': '2026-01-01T01:03:00Z', 'completed_at': '2026-01-01T01:05:00Z',
            }]},
            PREFIX + '/actions/artifacts/30': {
                'id': 30, 'expired': False, 'digest': 'sha256:' + ARTIFACT_DIGEST,
                'name': f'internal-display-{COMMIT}-{BASE}-20-1-pr-0', 'created_at': '2026-01-01T01:04:00Z',
                'workflow_run': {'id': 20, 'head_sha': COMMIT, 'repository_id': 1, 'head_repository_id': 1},
            },
            PREFIX + '/commits/' + COMMIT: {'sha': COMMIT, 'parents': [{'sha': BASE}, {'sha': HEAD}]},
            PREFIX + '/compare/' + COMMIT + '...main': {'status': 'ahead', 'merge_base_commit': {'sha': COMMIT}},
            PREFIX + '/commits/' + COMMIT + '/pulls': [{
                'number': 1, 'merge_commit_sha': COMMIT, 'base': {'ref': 'main'}, 'merged_at': '2026-01-01T01:02:00Z',
            }],
            PREFIX + '/pulls/1': {
                'number': 1, 'state': 'closed', 'merged': True, 'merge_commit_sha': COMMIT,
                'merged_at': '2026-01-01T01:02:00Z', 'head': {'sha': HEAD},
                'base': {'ref': 'main', 'repo': {'full_name': PUBLISH.REPOSITORY}},
            },
            PREFIX + '/actions/workflows/app-ci.yml/runs': {'workflow_runs': [{
                'id': 10, 'run_attempt': 1, 'workflow_id': 40, 'path': PUBLISH.WORKFLOW,
                'event': 'pull_request', 'head_sha': HEAD, 'status': 'completed', 'conclusion': 'success',
                'repository': {'id': 1}, 'head_repository': {'id': 1},
                'created_at': '2026-01-01T01:00:00Z', 'updated_at': '2026-01-01T01:01:00Z',
                'pull_requests': [{'number': 1, 'head': {'sha': HEAD}, 'base': {'sha': BASE, 'ref': 'main'}}],
            }]},
            PREFIX + '/actions/runs/10/attempts/1/jobs': {'jobs': [{
                'name': 'app-ci', 'status': 'completed', 'conclusion': 'success', 'run_id': 10,
                'head_sha': HEAD, 'started_at': '2026-01-01T01:00:00Z', 'completed_at': '2026-01-01T01:01:00Z',
            }]},
            PREFIX + '/actions/runs/10/artifacts': {'artifacts': [{
                'id': 29, 'expired': False, 'digest': 'sha256:' + 'e' * 64,
                'name': f'internal-display-{HEAD}-{BASE}-10-1-pr-1', 'created_at': '2026-01-01T01:00:30Z',
                'workflow_run': {'id': 10, 'head_sha': HEAD, 'repository_id': 1, 'head_repository_id': 1},
            }]},
        }

    def api(self, method, path, payload=None, missing=False):
        self.calls.append((method, path))
        key = path.split('?', 1)[0]
        if method == 'GET' and key == PREFIX + '/releases':
            return copy.deepcopy(self.releases)
        if method == 'POST' and key == PREFIX + '/releases':
            release = dict(copy.deepcopy(payload), id=50)
            self.releases.append(release)
            if self.fail_after_create:
                self.fail_after_create = False
                raise PUBLISH.PublishError('Synthetic uncertain create response.')
            return copy.deepcopy(release)
        if method == 'PATCH' and key == PREFIX + '/releases/50':
            assert len(self.assets) == 4
            self.releases[0].update(payload)
            self.data[PREFIX + '/git/ref/tags/v1.5.4-beta.1'] = {'object': {'type': 'commit', 'sha': COMMIT}}
            if getattr(self, 'fail_after_publish', False):
                self.fail_after_publish = False
                raise PUBLISH.PublishError('Synthetic uncertain publication response.')
            return copy.deepcopy(self.releases[0])
        if method == 'GET' and key == PREFIX + '/releases/50':
            return copy.deepcopy(self.releases[0])
        if method == 'GET' and key == PREFIX + '/releases/50/assets':
            return copy.deepcopy(self.assets)
        if key in self.data:
            return copy.deepcopy(self.data[key])
        if missing:
            return None
        raise AssertionError('Unexpected fake API call')

    def upload(self, repository, tag, path):
        assert repository == PUBLISH.REPOSITORY and tag == 'v1.5.4-beta.1'
        assert path.name not in [asset['name'] for asset in self.assets]
        self.uploads.append(path.name)
        self.assets.append({'name': path.name, 'state': 'uploaded', 'size': path.stat().st_size,
                            'digest': 'sha256:' + PUBLISH.sha256(path)})
        if self.fail_after_upload:
            self.fail_after_upload = False
            raise PUBLISH.PublishError('Synthetic uncertain upload response.')


class BetaPublisher(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='internal-release-test-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / 'Resources').mkdir()
        (self.root / 'Resources/Info.plist').write_bytes(plistlib.dumps({
            'CFBundleShortVersionString': '1.5.4', 'CFBundleVersion': '17',
        }))
        (self.root / 'CHANGELOG.md').write_text('# Changelog\n\n' + NOTES)
        self.directory = self.root / 'artifact'
        self.directory.mkdir()
        self.filename = 'Internal-Display-1.5.4-beta-build-17.dmg'
        (self.directory / self.filename).write_bytes(b'Synthetic package bytes; no application executable.')
        value = PUBLISH.sha256(self.directory / self.filename)
        self.metadata = {'schema': 1, 'version': '1.5.4', 'build': '17', 'commit': COMMIT,
                         'filename': self.filename, 'sha256': value, 'distribution': 'beta',
                         'signing': 'adhoc', 'notarized': False}
        (self.directory / 'release.json').write_text(json.dumps(self.metadata))
        (self.directory / 'SHA256SUMS').write_text(f'{value}  {self.filename}\n')
        (self.directory / 'RELEASE-NOTES.md').write_text(NOTES)
        self.args = argparse.Namespace(directory=self.directory, repository=PUBLISH.REPOSITORY,
                                       commit=COMMIT, base=BASE, run_id=20, run_attempt=1,
                                       artifact_id=30, artifact_digest=ARTIFACT_DIGEST)
        self.package = PUBLISH.validate_package(self.directory, COMMIT, self.root)
        self.client = FakeGitHub()

    def publish(self):
        return PUBLISH.publish(self.client, self.args, self.package)

    def reject(self, message=None):
        with self.assertRaises(PUBLISH.PublishError) as error:
            self.publish()
        if message:
            self.assertIn(message, str(error.exception))

    def test_dual_architecture_requires_both_complete_immutable_packages(self):
        (self.root / 'Resources/ReleaseArchitectures.json').write_text('["arm64", "x86_64"]')
        with self.assertRaises(PUBLISH.PublishError):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)
        data = json.loads((self.directory / 'release.json').read_text())
        data['filename'] = data['filename'].replace('.dmg', '-Intel.dmg')
        data['architecture'] = 'x86_64'
        payload = b'synthetic-intel-dmg'
        data['sha256'] = hashlib.sha256(payload).hexdigest()
        (self.directory / data['filename']).write_bytes(payload)
        (self.directory / 'release-intel.json').write_text(json.dumps(data))
        (self.directory / 'SHA256SUMS-Intel').write_text(f"{data['sha256']}  {data['filename']}\n")
        (self.directory / 'RELEASE-NOTES-Intel.md').write_text(NOTES)
        package = PUBLISH.validate_package(self.directory, COMMIT, self.root)
        self.assertEqual(len(package['hashes']), 8)
        self.assertEqual(package['metadata']['filename'], self.package['metadata']['filename'])
        (self.directory / data['filename']).write_bytes(b'changed')
        with self.assertRaises(PUBLISH.PublishError):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)

    def test_canonical_public_repository_is_pinned(self):
        self.assertEqual(PUBLISH.REPOSITORY, 'adyshev/internal-display')

    def test_imported_version_cannot_be_republished(self):
        self.package['metadata']['version'] = '1.8.5'
        self.package['metadata']['build'] = '40'
        self.reject('source import')
        self.assertEqual(self.client.uploads, [])
        self.assertEqual(self.client.releases, [])

    def test_publish_complete_beta_and_idempotent_retry(self):
        self.assertEqual(self.publish(), 'v1.5.4-beta.1')
        release = self.client.releases[0]
        self.assertIs(release['draft'], False)
        self.assertIs(release['prerelease'], True)
        self.assertEqual(release['make_latest'], 'false')
        self.assertIs(release['generate_release_notes'], False)
        self.assertEqual(release['target_commitish'], COMMIT)
        self.assertEqual(len(self.client.uploads), 4)
        self.publish()
        self.assertEqual(len(self.client.uploads), 4)
        self.assertEqual(sum(method == 'PATCH' for method, _ in self.client.calls), 1)
        self.assertFalse(any(method == 'DELETE' for method, _ in self.client.calls))

    def test_ambiguous_upload_resumes_original_artifact_in_new_attempt(self):
        self.client.fail_after_upload = True
        self.reject('uncertain')
        self.assertEqual(len(self.client.assets), 1)
        self.args.run_attempt = 2
        self.client.data[PREFIX + '/actions/runs/20']['run_attempt'] = 2
        self.client.data[PREFIX + '/actions/runs/20/attempts/2/jobs'] = {'jobs': []}
        self.publish()
        self.assertEqual(len(self.client.releases), 1)
        self.assertEqual(len(self.client.uploads), 4)

    def test_ambiguous_create_response_reuses_pinned_draft(self):
        self.client.fail_after_create = True
        self.reject('uncertain create')
        self.assertEqual(len(self.client.releases), 1)
        self.assertEqual(self.client.uploads, [])
        self.publish()
        self.assertEqual(len(self.client.releases), 1)
        self.assertEqual(len(self.client.uploads), 4)

    def test_newer_failed_or_pending_ci_cannot_reuse_earlier_success(self):
        self.args.run_attempt = 2
        self.client.data[PREFIX + '/actions/runs/20']['run_attempt'] = 2
        for status, conclusion in [('completed', 'failure'), ('in_progress', None)]:
            with self.subTest(status=status):
                self.client.data[PREFIX + '/actions/runs/20/attempts/2/jobs'] = {
                    'jobs': [{'name': 'app-ci', 'status': status, 'conclusion': conclusion}]}
                self.reject('latest applicable')
        self.assertEqual(self.client.uploads, [])

    def test_rebuilt_artifact_cannot_fill_existing_draft(self):
        self.client.fail_after_upload = True
        self.reject()
        self.args.artifact_id = 31
        rebuilt = copy.deepcopy(self.client.data[PREFIX + '/actions/artifacts/30'])
        rebuilt['id'] = 31
        self.client.data[PREFIX + '/actions/artifacts/31'] = rebuilt
        self.reject('original beta release')
        self.assertEqual(len(self.client.uploads), 1)

    def test_direct_push_unmerged_pr_and_wrong_merge_parent_are_rejected(self):
        original = copy.deepcopy(self.client.data)
        cases = [
            (PREFIX + '/commits/' + COMMIT + '/pulls', []),
            (PREFIX + '/pulls/1', dict(original[PREFIX + '/pulls/1'], merged=False)),
            (PREFIX + '/commits/' + COMMIT, {'sha': COMMIT, 'parents': [{'sha': 'f' * 40}]}),
            (PREFIX + '/commits/' + COMMIT, {'sha': COMMIT, 'parents': [{'sha': BASE}, {'sha': 'f' * 40}]}),
            (PREFIX + '/compare/' + COMMIT + '...main', {'status': 'diverged', 'merge_base_commit': {'sha': BASE}}),
        ]
        for key, value in cases:
            with self.subTest(case=key):
                self.client.data = copy.deepcopy(original)
                self.client.data[key] = value
                self.reject()
        self.assertEqual(self.client.releases, [])

    def test_stale_pr_base_newer_failed_run_and_foreign_workflow_are_rejected(self):
        key = PREFIX + '/actions/workflows/app-ci.yml/runs'
        original = copy.deepcopy(self.client.data[key])
        stale = copy.deepcopy(original)
        stale['workflow_runs'][0]['pull_requests'][0]['base']['sha'] = 'f' * 40
        self.client.data[key] = stale
        self.reject('stale head or base')
        newer = copy.deepcopy(original['workflow_runs'][0])
        newer.update(id=11, conclusion='failure', created_at='2026-01-01T01:00:30Z', pull_requests=[])
        self.client.data[key] = {'workflow_runs': [*original['workflow_runs'], newer]}
        self.reject('latest PR run')
        foreign = copy.deepcopy(original)
        foreign['workflow_runs'][0]['workflow_id'] = 99
        self.client.data[key] = foreign
        self.reject('No CI run')

    def test_merged_pr_with_empty_run_associations_uses_retained_artifact(self):
        self.client.data[PREFIX + '/actions/workflows/app-ci.yml/runs']['workflow_runs'][0]['pull_requests'] = []
        self.assertEqual(self.publish(), 'v1.5.4-beta.1')

    def test_missing_stale_or_wrong_pr_artifact_binding_is_rejected(self):
        key = PREFIX + '/actions/runs/10/artifacts'
        original = self.client.data[key]['artifacts'][0]
        self.client.data[PREFIX + '/actions/workflows/app-ci.yml/runs']['workflow_runs'][0]['pull_requests'] = []
        wrong_names = [f'internal-display-{HEAD}-10-1',
                       f'internal-display-{HEAD}-{"f" * 40}-10-1-pr-1',
                       f'internal-display-{HEAD}-{BASE}-10-2-pr-1',
                       f'internal-display-{HEAD}-{BASE}-10-1-pr-2']
        for artifacts in [[], [original, original], *[[dict(original, name=name)] for name in wrong_names]]:
            with self.subTest(artifact_count=len(artifacts)):
                self.client.data[key] = {'artifacts': artifacts}
                self.reject('exact head and base artifact')
        self.assertEqual(self.client.releases, [])

    def test_pr_artifact_owner_digest_expiry_and_timing_are_verified(self):
        key = PREFIX + '/actions/runs/10/artifacts'
        original = self.client.data[key]['artifacts'][0]
        owner = original['workflow_run']
        cases = [dict(original, expired=True), dict(original, digest=None),
                 dict(original, created_at='2026-01-01T00:59:00Z'),
                 dict(original, created_at='2026-01-01T01:02:30Z'),
                 *[dict(original, workflow_run=dict(owner, **{field: value})) for field, value in
                   [('id', 11), ('head_sha', COMMIT), ('repository_id', 2), ('head_repository_id', 2)]]]
        for artifact in cases:
            with self.subTest(artifact=artifact):
                self.client.data[key] = {'artifacts': [artifact]}
                self.reject()
        self.assertEqual(self.client.releases, [])

    def test_ci_must_pass_before_merge(self):
        key = PREFIX + '/actions/workflows/app-ci.yml/runs'
        self.client.data[key]['workflow_runs'][0]['updated_at'] = '2026-01-01T01:03:00Z'
        self.reject('before the merge')

    def test_public_canonical_repository_run_and_artifact_provenance_fail_closed(self):
        original = copy.deepcopy(self.client.data)
        cases = [(PREFIX, 'private', True),
                 (PREFIX, 'full_name', 'adyshev/internal-display-app'),
                 (PREFIX + '/actions/runs/20', 'event', 'pull_request'),
                 (PREFIX + '/actions/runs/20', 'head_sha', HEAD),
                 (PREFIX + '/actions/runs/20', 'path', '.github/workflows/other.yml'),
                 (PREFIX + '/actions/artifacts/30', 'expired', True),
                 (PREFIX + '/actions/artifacts/30', 'digest', 'sha256:' + 'f' * 64),
                 (PREFIX + '/actions/artifacts/30', 'name', 'wrong-artifact'),
                 (PREFIX + '/actions/artifacts/30', 'created_at', '2026-01-01T01:06:00Z')]
        for key, field, value in cases:
            with self.subTest(field=field, value=value):
                self.client.data = copy.deepcopy(original)
                self.client.data[key][field] = value
                self.reject()
        self.assertEqual(self.client.releases, [])

    def test_existing_tag_must_resolve_to_exact_commit(self):
        key = PREFIX + '/git/ref/tags/v1.5.4-beta.1'
        self.client.data[key] = {'object': {'type': 'commit', 'sha': HEAD}}
        self.reject('different commit')
        self.client.data[key] = {'object': {'type': 'tag', 'sha': 'e' * 40}}
        self.client.data[PREFIX + '/git/tags/' + 'e' * 40] = {'object': {'type': 'commit', 'sha': COMMIT}}
        self.publish()

    def test_published_release_and_changed_binding_are_never_edited(self):
        self.publish()
        self.client.releases[0]['prerelease'] = False
        self.reject('original beta release')
        self.client.releases[0]['prerelease'] = True
        self.client.releases[0]['draft'] = True
        self.client.releases[0]['body'] = 'Missing immutable artifact binding.'
        self.reject('original beta release')
        self.assertEqual(len(self.client.uploads), 4)

    def test_unknown_duplicate_different_and_starter_assets_are_rejected(self):
        self.publish()
        original = copy.deepcopy(self.client.assets)
        cases = [original + [dict(original[0])],
                 original + [dict(original[0], name='unexpected.bin')],
                 [dict(original[0], digest='sha256:' + 'f' * 64), *original[1:]],
                 [dict(original[0], state='starter', size=0), *original[1:]]]
        for assets in cases:
            self.client.assets = assets
            self.reject()
        self.assertEqual(len(self.client.uploads), 4)

    def test_symlinks_extra_files_changed_notes_and_checksum_are_rejected(self):
        extra = self.directory / 'unexpected.txt'
        extra.write_text('Synthetic extra file')
        with self.assertRaises(PUBLISH.PublishError):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)
        extra.unlink()
        image = self.directory / self.filename
        image.unlink()
        image.symlink_to(self.root / 'CHANGELOG.md')
        with self.assertRaises(PUBLISH.PublishError):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)
        image.unlink()
        image.write_bytes(b'Changed synthetic package bytes')
        with self.assertRaisesRegex(PUBLISH.PublishError, 'checksum'):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)

    def test_notes_are_bound_to_committed_changelog(self):
        (self.directory / 'RELEASE-NOTES.md').write_text(NOTES + '\nUnexpected edit.\n')
        with self.assertRaisesRegex(PUBLISH.PublishError, 'reviewed changelog'):
            PUBLISH.validate_package(self.directory, COMMIT, self.root)

    def test_malformed_plist_has_only_a_sanitized_error(self):
        (self.root / 'Resources/Info.plist').write_bytes(b'<plist><dict>')
        with self.assertRaises(PUBLISH.PublishError) as error:
            PUBLISH.validate_package(self.directory, COMMIT, self.root)
        self.assertEqual(str(error.exception), 'Release metadata could not be read.')

    def test_ambiguous_publication_is_readonly_on_retry(self):
        self.client.fail_after_publish = True
        self.reject('uncertain publication')
        before = len(self.client.calls)
        self.publish()
        self.assertTrue(all(method == 'GET' for method, _ in self.client.calls[before:]))
        self.assertEqual(len(self.client.uploads), 4)

    def test_published_beta_missing_asset_or_tag_is_not_repaired(self):
        self.publish()
        self.client.assets.pop()
        before = len(self.client.calls)
        self.reject('missing')
        self.assertTrue(all(method == 'GET' for method, _ in self.client.calls[before:]))
        del self.client.data[PREFIX + '/git/ref/tags/v1.5.4-beta.1']
        self.reject('tag is missing')

    def test_ci_environment_cannot_be_substituted(self):
        environment = {'GITHUB_ACTIONS': 'true', 'GITHUB_EVENT_NAME': 'push', 'GITHUB_REF': 'refs/heads/main',
                       'GITHUB_REPOSITORY': PUBLISH.REPOSITORY, 'GITHUB_SHA': COMMIT, 'GITHUB_RUN_ID': '20',
                       'GITHUB_RUN_ATTEMPT': '1', 'GH_TOKEN': 'synthetic-ci-token'}
        PUBLISH.validate_environment(self.args, environment)
        for field in environment:
            changed = dict(environment, **{field: ''})
            with self.subTest(field=field), self.assertRaises(PUBLISH.PublishError):
                PUBLISH.validate_environment(self.args, changed)

    def test_github_client_uses_json_stdin_and_suppresses_failure_details(self):
        response = argparse.Namespace(returncode=0, stdout='HTTP/2.0 201 Created\nContent-Type: application/json\n\n{"id":50}', stderr='')
        with patch.object(PUBLISH.subprocess, 'run', return_value=response) as run:
            result = PUBLISH.GitHub().api('POST', PREFIX + '/releases', {'draft': True})
            self.assertEqual(result, {'id': 50})
            arguments = run.call_args.args[0]
            self.assertIn('--input', arguments)
            self.assertIn('X-GitHub-Api-Version: 2022-11-28', arguments)
            self.assertEqual(json.loads(run.call_args.kwargs['input']), {'draft': True})
        response.returncode, response.stdout, response.stderr = 1, '', 'Synthetic response must remain private.'
        with patch.object(PUBLISH.subprocess, 'run', return_value=response):
            with self.assertRaises(PUBLISH.PublishError) as error:
                PUBLISH.GitHub().api('POST', PREFIX + '/releases', {'draft': True})
            self.assertNotIn(response.stderr, str(error.exception))


if __name__ == '__main__':
    unittest.main()
