#!/usr/bin/env python3
"""Publish or resume a verified beta prerelease from the exact verified CI artifact."""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
from xml.parsers.expat import ExpatError

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'adyshev/internal-display'
WORKFLOW = '.github/workflows/app-ci.yml'
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')


class PublishError(Exception):
    """Only fixed, non-sensitive error descriptions may leave this script."""


def require(condition, message):
    if not condition:
        raise PublishError(message)


def digest(value):
    require(isinstance(value, str), 'Artifact digest is missing or invalid.')
    value = value.removeprefix('sha256:')
    require(DIGEST.fullmatch(value), 'Artifact digest is missing or invalid.')
    return value


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace('Z', '+00:00'))
        require(result.tzinfo is not None, 'GitHub evidence has an invalid timestamp.')
        return result
    except (AttributeError, TypeError, ValueError):
        raise PublishError('GitHub evidence has an invalid timestamp.') from None


def sha256(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def validate_environment(args, environment=os.environ):
    expected = {
        'GITHUB_ACTIONS': 'true', 'GITHUB_EVENT_NAME': 'push',
        'GITHUB_REF': 'refs/heads/main', 'GITHUB_REPOSITORY': REPOSITORY,
        'GITHUB_SHA': args.commit, 'GITHUB_RUN_ID': str(args.run_id),
        'GITHUB_RUN_ATTEMPT': str(args.run_attempt),
    }
    require(args.repository == REPOSITORY and all(environment.get(key) == value for key, value in expected.items()),
            'Publishing is restricted to this repository\'s main push CI context.')
    require(bool(environment.get('GH_TOKEN')), 'The CI token is unavailable.')
    require(SHA.fullmatch(args.commit) and SHA.fullmatch(args.base) and args.commit != args.base,
            'Explicit distinct base and commit SHAs are required.')
    require(all(type(value) is int and value > 0 for value in (args.run_id, args.run_attempt, args.artifact_id)),
            'Positive CI run, attempt and artifact identifiers are required.')
    digest(args.artifact_digest)


def _validate_architecture(directory, commit, root=ROOT, intel=False):
    directory, root = Path(directory), Path(root)
    require(directory.is_dir() and not directory.is_symlink(), 'Expected a regular artifact directory.')
    suffix = '-Intel' if intel else ''
    metadata_name = 'release-intel.json' if intel else 'release.json'
    notes_name = 'RELEASE-NOTES' + suffix + '.md'
    checksum_name = 'SHA256SUMS' + suffix
    entries = [p for p in directory.iterdir() if (p.name == 'release-intel.json' or '-Intel' in p.name) == intel]
    require(len(entries) == 4 and all(stat.S_ISREG(path.lstat().st_mode) and path.stat().st_nlink == 1 for path in entries),
            'Release artifacts must contain exactly four regular, unlinked files.')
    require({metadata_name, checksum_name, notes_name} <= {path.name for path in entries},
            'Required release metadata is missing.')
    require((directory / metadata_name).stat().st_size <= 16384 and
            (directory / notes_name).stat().st_size <= 131072 and
            (directory / checksum_name).stat().st_size <= 1024, 'Release metadata is unexpectedly large.')
    try:
        info = plistlib.loads((root / 'Resources/Info.plist').read_bytes())
        data = json.loads((directory / metadata_name).read_text(encoding='utf-8'))
        notes = (directory / notes_name).read_text(encoding='utf-8')
    except (ValueError, UnicodeError, OSError, plistlib.InvalidFileException, ExpatError):
        raise PublishError('Release metadata could not be read.') from None
    version, build = info.get('CFBundleShortVersionString'), info.get('CFBundleVersion')
    require(isinstance(version, str) and re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)', version)
            and isinstance(build, str) and re.fullmatch(r'[1-9][0-9]*', build), 'Application version metadata is invalid.')
    filename = f'Internal-Display-{version}-beta-build-{build}{suffix}.dmg'
    expected = {'schema': 1, 'version': version, 'build': build, 'commit': commit,
                'filename': filename, 'distribution': 'beta', 'signing': 'adhoc', 'notarized': False}
    if intel:
        expected['architecture'] = 'x86_64'
    require(isinstance(data, dict) and set(data) == set(expected) | {'sha256'} and
            all(data.get(key) == value for key, value in expected.items()) and
            type(data['schema']) is int and data['notarized'] is False,
            'Release metadata does not match the tested beta build.')
    require({path.name for path in entries} == {filename, metadata_name, checksum_name, notes_name},
            'Release artifact names do not match the application version.')
    hashes = {path.name: sha256(path) for path in entries}
    require(directory.joinpath(filename).stat().st_size > 0 and data['sha256'] == hashes[filename], 'DMG checksum does not match.')
    require((directory / checksum_name).read_bytes() == f'{hashes[filename]}  {filename}\n'.encode(),
            'Checksum manifest does not match the DMG.')
    # Reuse the changelog policy, and compare bytes rather than accepting edited notes.
    spec = importlib.util.spec_from_file_location('_release_notes_policy', ROOT / 'scripts/release-notes.py')
    policy = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = policy
    spec.loader.exec_module(policy)
    try:
        expected_notes = policy.current_entry(root).text
    except policy.PolicyError:
        raise PublishError('The committed changelog is invalid.') from None
    require(notes == expected_notes and '\0' not in notes, 'Release notes differ from the reviewed changelog.')
    return {'directory': directory, 'metadata': data, 'notes': notes, 'hashes': hashes,
            'sizes': {path.name: path.stat().st_size for path in entries}}


def validate_package(directory, commit, root=ROOT):
    package = _validate_architecture(directory, commit, root)
    declared = Path(root) / 'Resources/ReleaseArchitectures.json'
    dual = declared.exists()
    if dual:
        require(json.loads(declared.read_text()) == ['arm64', 'x86_64'], 'Unsupported release architectures.')
        intel = _validate_architecture(directory, commit, root, intel=True)
        package['hashes'].update(intel['hashes'])
        package['sizes'].update(intel['sizes'])
    require({p.name for p in Path(directory).iterdir()} == set(package['hashes']), 'Unexpected or missing architecture assets.')
    return package


class GitHub:
    def api(self, method, path, payload=None, missing=False):
        # This supported version retains merge_commit_sha for exact merge evidence.
        arguments = ['gh', 'api', '--hostname', 'github.com', '--include', '--method', method,
                     '-H', 'Accept: application/vnd.github+json', '-H', 'X-GitHub-Api-Version: 2022-11-28', path]
        if payload is not None:
            arguments.extend(['--input', '-'])
        result = subprocess.run(arguments, input=json.dumps(payload) if payload is not None else None,
                                capture_output=True, text=True, timeout=90)
        match = re.match(r'HTTP/\S+ (\d+) [^\n]*\n', result.stdout)
        status = int(match.group(1)) if match else None
        if status == 404 and missing:
            return None
        require(result.returncode == 0 and status is not None and 200 <= status < 300,
                'GitHub request did not confirm success; retain the original artifact and inspect CI permissions.')
        try:
            return json.loads(re.split(r'\r?\n\r?\n', result.stdout, maxsplit=1)[1])
        except (ValueError, IndexError):
            raise PublishError('GitHub returned an invalid response.') from None

    def upload(self, repository, tag, path):
        result = subprocess.run(['gh', 'release', 'upload', tag, str(path), '--repo', repository],
                                env=dict(os.environ, GH_HOST='github.com', GH_PROMPT_DISABLED='1'),
                                capture_output=True, timeout=180)
        require(result.returncode == 0,
                'Asset upload did not confirm success; retry the failed release job with the original artifact.')


def pages(client, path, key=None):
    values = []
    separator = '&' if '?' in path else '?'
    for page in range(1, 101):
        response = client.api('GET', f'{path}{separator}per_page=100&page={page}')
        items = response.get(key) if key else response
        require(isinstance(items, list), 'GitHub returned an invalid list response.')
        values.extend(items)
        if len(items) < 100:
            return values
    raise PublishError('GitHub evidence exceeded the bounded pagination limit.')


def latest_ci_job(client, prefix, run_id, attempt):
    require(type(attempt) is int and 1 <= attempt <= 100, 'CI retry history exceeds the supported review limit.')
    for candidate in range(attempt, 0, -1):
        jobs = pages(client, f'{prefix}/actions/runs/{run_id}/attempts/{candidate}/jobs', 'jobs')
        matches = [job for job in jobs if job.get('name') == 'app-ci']
        if matches:
            require(len(matches) == 1 and matches[0].get('status') == 'completed' and
                    matches[0].get('conclusion') == 'success', 'The latest applicable app-ci job did not pass.')
            return matches[0], candidate
    raise PublishError('No successful app-ci job exists for this run.')


def verify_artifact(artifact, repository_id, run_id, head, base, attempt, pull_request, job):
    owner = artifact.get('workflow_run', {})
    require(type(artifact.get('id')) is int and artifact['id'] > 0 and artifact.get('expired') is False and
            owner.get('id') == run_id and owner.get('head_sha') == head and
            owner.get('repository_id') == repository_id and owner.get('head_repository_id') == repository_id and
            artifact.get('name') == f'internal-display-{head}-{base}-{run_id}-{attempt}-pr-{pull_request}' and
            timestamp(job.get('started_at')) <= timestamp(artifact.get('created_at')) <= timestamp(job.get('completed_at')),
            'Artifact provenance does not match the successful CI job.')
    digest(artifact.get('digest'))


def verify_remote(client, args):
    prefix = f'repos/{args.repository}'
    repository = client.api('GET', prefix)
    require(repository.get('private') is False and repository.get('full_name') == REPOSITORY and
            repository.get('default_branch') == 'main' and type(repository.get('id')) is int and repository['id'] > 0,
            'Publishing requires the expected public canonical repository and main branch.')
    run = client.api('GET', f'{prefix}/actions/runs/{args.run_id}')
    require(run.get('id') == args.run_id and run.get('run_attempt') == args.run_attempt and
            run.get('event') == 'push' and run.get('head_branch') == 'main' and
            run.get('head_sha') == args.commit and run.get('path') == WORKFLOW and
            type(run.get('workflow_id')) is int and run['workflow_id'] > 0 and
            run.get('repository', {}).get('id') == repository.get('id') and
            run.get('head_repository', {}).get('id') == repository.get('id'),
            'The publishing run does not match the tested main commit.')
    job, job_attempt = latest_ci_job(client, prefix, args.run_id, args.run_attempt)
    require(job.get('head_sha') == args.commit and job.get('run_id') == args.run_id,
            'The successful CI job belongs to another revision.')
    artifact = client.api('GET', f'{prefix}/actions/artifacts/{args.artifact_id}')
    verify_artifact(artifact, repository['id'], args.run_id, args.commit, args.base, job_attempt, 0, job)
    require(artifact.get('id') == args.artifact_id and digest(artifact.get('digest')) == digest(args.artifact_digest),
            'The downloaded artifact differs from the successful CI output.')
    commit = client.api('GET', f'{prefix}/commits/{args.commit}')
    parents = commit.get('parents', [])
    require(commit.get('sha') == args.commit and len(parents) in (1, 2) and parents[0].get('sha') == args.base,
            'The merged commit does not have the expected tested base parent.')
    comparison = client.api('GET', f'{prefix}/compare/{args.commit}...main')
    require(comparison.get('status') in ('identical', 'ahead') and
            comparison.get('merge_base_commit', {}).get('sha') == args.commit,
            'The tested commit is no longer part of main history.')
    associated = pages(client, f'{prefix}/commits/{args.commit}/pulls')
    candidates = [item for item in associated if item.get('merge_commit_sha') == args.commit and
                  item.get('base', {}).get('ref') == 'main' and item.get('merged_at')]
    require(len(candidates) == 1, 'Exactly one merged main pull request must identify this commit.')
    number = candidates[0].get('number')
    require(type(number) is int and number > 0, 'The associated pull request is invalid.')
    pr = client.api('GET', f'{prefix}/pulls/{number}')
    head = pr.get('head', {}).get('sha')
    require(pr.get('merged') is True and pr.get('state') == 'closed' and pr.get('merge_commit_sha') == args.commit and
            pr.get('base', {}).get('ref') == 'main' and pr.get('base', {}).get('repo', {}).get('full_name') == REPOSITORY and
            isinstance(head, str) and SHA.fullmatch(head), 'The associated pull request does not match the merge.')
    if len(parents) == 2:
        require(parents[1].get('sha') == head, 'The merge parent differs from the reviewed PR head.')
    runs = pages(client, f'{prefix}/actions/workflows/app-ci.yml/runs?event=pull_request&head_sha={head}', 'workflow_runs')
    matching = [item for item in runs if item.get('path') == WORKFLOW and item.get('workflow_id') == run.get('workflow_id') and
                item.get('event') == 'pull_request' and item.get('head_sha') == head and
                item.get('repository', {}).get('id') == repository['id'] and
                item.get('head_repository', {}).get('id') == repository['id']]
    require(bool(matching), 'No CI run records the final PR head.')
    tested = max(matching, key=lambda item: (timestamp(item.get('created_at')), item['id']))
    require(tested.get('status') == 'completed' and tested.get('conclusion') == 'success' and
            timestamp(tested.get('updated_at')) <= timestamp(pr.get('merged_at')),
            'The latest PR run did not pass before the merge.')
    bindings = [pull for pull in tested.get('pull_requests', []) if pull.get('number') == number]
    require(len(bindings) <= 1 and all(pull.get('head', {}).get('sha') == head and
            pull.get('base', {}).get('sha') == args.base and pull.get('base', {}).get('ref') == 'main' for pull in bindings),
            'PR CI used a stale head or base.')
    pr_job, pr_attempt = latest_ci_job(client, prefix, tested['id'], tested['run_attempt'])
    require(pr_job.get('head_sha') == head and pr_job.get('run_id') == tested['id'] and
            timestamp(pr_job.get('completed_at')) <= timestamp(pr.get('merged_at')),
            'The successful PR job did not validate the reviewed head before merging.')
    # GitHub can remove run.pull_requests after merging; the immutable artifact
    # name preserves the reviewed workflow's exact head/base/PR/attempt binding.
    artifacts = pages(client, f'{prefix}/actions/runs/{tested["id"]}/artifacts', 'artifacts')
    expected_name = f'internal-display-{head}-{args.base}-{tested["id"]}-{pr_attempt}-pr-{number}'
    bound = [item for item in artifacts if item.get('name') == expected_name]
    require(len(bound) == 1, 'The latest PR CI is missing its exact head and base artifact.')
    verify_artifact(bound[0], repository['id'], tested['id'], head, args.base, pr_attempt, number, pr_job)
    require(timestamp(bound[0].get('created_at')) <= timestamp(pr.get('merged_at')),
            'The PR artifact was not created before merging.')
    return {'pull_request': number, 'ci_attempt': job_attempt}


def verify_tag(client, prefix, tag, commit, required=False):
    reference = client.api('GET', f'{prefix}/git/ref/tags/{tag}', missing=True)
    if reference is None:
        require(not required, 'Published beta tag is missing.')
        return
    value = reference.get('object', {})
    for _ in range(8):
        require(isinstance(value.get('sha'), str) and SHA.fullmatch(value['sha']), 'Existing release tag has invalid identity.')
        if value.get('type') == 'commit':
            require(value['sha'] == commit, 'Existing release tag identifies a different commit.')
            return
        require(value.get('type') == 'tag', 'Existing release tag does not resolve to a commit.')
        value = client.api('GET', f'{prefix}/git/tags/{value["sha"]}').get('object', {})
    raise PublishError('Existing release tag exceeds the bounded peeling depth.')


def release_body(args, package, evidence):
    binding = {
        'schema': 1, 'commit': args.commit, 'run_id': args.run_id,
        'ci_attempt': evidence['ci_attempt'], 'pull_request': evidence['pull_request'],
        'artifact_id': args.artifact_id, 'artifact_digest': digest(args.artifact_digest),
        'files': {name: {'sha256': package['hashes'][name], 'size': package['sizes'][name]}
                  for name in sorted(package['hashes'])},
    }
    return ('Beta — ad-hoc signed, not notarized.\n'
            'Website distribution readiness is tracked separately from this release.\n\n' + package['notes'] +
            '\n<!-- immutable-artifact-binding\n' + json.dumps(binding, sort_keys=True, indent=2) + '\n-->\n')


def verify_release(release, tag, commit, body, draft=None):
    require(type(release.get('draft')) is bool and (draft is None or release['draft'] is draft) and release.get('prerelease') is True and
            release.get('tag_name') == tag and release.get('target_commitish') == commit and
            release.get('body') == body and type(release.get('id')) is int and release['id'] > 0,
            'Existing release differs from the original beta release; no changes were made.')


def verify_assets(assets, package, complete=False):
    names = [asset.get('name') for asset in assets]
    require(len(names) == len(set(names)) and set(names) <= set(package['hashes']), 'Release contains duplicate or unexpected assets.')
    for asset in assets:
        name = asset['name']
        require(asset.get('state') == 'uploaded' and asset.get('size') == package['sizes'][name] and
                asset.get('digest') == 'sha256:' + package['hashes'][name],
                'An existing release asset differs or is incomplete; it will not be overwritten.')
    if complete:
        require(set(names) == set(package['hashes']), 'Release is missing a verified artifact.')
    return set(names)


def publish(client, args, package):
    require(package['metadata'].get('version') != '1.8.5' and
            str(package['metadata'].get('build')) != '40',
            'The source import cannot publish or replace existing 1.8.5 assets.')
    evidence = verify_remote(client, args)
    prefix = f'repos/{args.repository}'
    tag = 'v' + package['metadata']['version'] + '-beta.1'
    body = release_body(args, package, evidence)
    verify_tag(client, prefix, tag, args.commit)
    releases = [release for release in pages(client, f'{prefix}/releases') if release.get('tag_name') == tag]
    require(len(releases) <= 1, 'Multiple releases claim the same version.')
    if releases:
        release = releases[0]
    else:
        release = client.api('POST', f'{prefix}/releases', {
            'tag_name': tag, 'target_commitish': args.commit,
            'name': f'Internal Display {package["metadata"]["version"]} (build {package["metadata"]["build"]}) — Beta',
            'body': body, 'draft': True, 'prerelease': True, 'make_latest': 'false', 'generate_release_notes': False,
        })
    verify_release(release, tag, args.commit, body)
    endpoint = f'{prefix}/releases/{release["id"]}'
    if release['draft'] is False:
        verify_tag(client, prefix, tag, args.commit, required=True)
        verify_assets(pages(client, endpoint + '/assets'), package, complete=True)
        return tag
    for name in sorted(package['hashes']):
        verify_release(client.api('GET', endpoint), tag, args.commit, body, draft=True)
        present = verify_assets(pages(client, endpoint + '/assets'), package)
        if name not in present:
            path = package['directory'] / name
            require(path.is_file() and not path.is_symlink() and path.stat().st_size == package['sizes'][name] and
                    sha256(path) == package['hashes'][name], 'Local artifact bytes changed before upload.')
            client.upload(args.repository, tag, path)
    verify_tag(client, prefix, tag, args.commit)
    verify_release(client.api('GET', endpoint), tag, args.commit, body, draft=True)
    verify_assets(pages(client, endpoint + '/assets'), package, complete=True)
    published = client.api('PATCH', endpoint, {'draft': False, 'prerelease': True, 'make_latest': 'false'})
    verify_release(published, tag, args.commit, body, draft=False)
    verify_tag(client, prefix, tag, args.commit, required=True)
    verify_assets(pages(client, endpoint + '/assets'), package, complete=True)
    return tag


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--repository', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--base', required=True)
    parser.add_argument('--run-id', required=True, type=int)
    parser.add_argument('--run-attempt', required=True, type=int)
    parser.add_argument('--artifact-id', required=True, type=int)
    parser.add_argument('--artifact-digest', required=True)
    args = parser.parse_args()
    try:
        validate_environment(args)
        checked_out = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, timeout=10)
        require(checked_out.returncode == 0 and checked_out.stdout.strip() == args.commit,
                'The checkout differs from the tested release commit.')
        package = validate_package(args.directory, args.commit)
        tag = publish(GitHub(), args, package)
    except PublishError as error:
        print(f'Beta release blocked: {error}', file=sys.stderr)
        return 1
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        print('Beta release blocked: invalid evidence or an operation could not complete.', file=sys.stderr)
        return 1
    print(f'Published verified beta {tag}; website distribution is managed separately.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
