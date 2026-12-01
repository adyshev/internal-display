#!/usr/bin/env python3
"""Check committed release metadata without changing Git or running the app."""
import argparse
import json
import os
import plistlib
import re
import subprocess
import sys
from xml.parsers.expat import ExpatError

APPROVED_BOOTSTRAP = 'cb5e4ea39a42b0b93fca531e9d5361439b4e73dd'
APPROVED_BOOTSTRAP_README = ('# internal-display\n'
                             'Control your MacBook’s built-in display. Free beta for macOS, open source under MIT.\n').encode('utf-8')
IMPORTED_METADATA = ('1.8.5', (1, 8, 5), 40)
METADATA_PATH = 'Resources/Info.plist'


class PolicyError(Exception):
    pass


def git(*arguments, allow_failure=False):
    result = subprocess.run(['git', *arguments], capture_output=True)
    if result.returncode and not allow_failure:
        # Do not copy arbitrary Git output or local paths into CI errors.
        raise PolicyError('Required Git history could not be read.')
    return result


def metadata(revision):
    result = git('show', f'{revision}:{METADATA_PATH}', allow_failure=True)
    if result.returncode:
        return None
    try:
        info = plistlib.loads(result.stdout)
        version = info['CFBundleShortVersionString']
        build = info['CFBundleVersion']
        if not isinstance(version, str) or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', version):
            raise ValueError()
        if not isinstance(build, str) or not re.fullmatch(r'[1-9]\d*', build):
            raise ValueError()
        return version, tuple(map(int, version.split('.'))), int(build)
    except (KeyError, TypeError, ValueError, plistlib.InvalidFileException, ExpatError):
        raise PolicyError('Release metadata must contain a numeric three-part version and positive build number.') from None


def check(base, head):
    if any(not re.fullmatch(r'[0-9a-f]{40}', revision) for revision in (base, head)):
        raise PolicyError('Base and head must be explicit full commit SHAs.')
    if git('rev-parse', 'HEAD').stdout.decode().strip() != head:
        raise PolicyError('The checkout does not match the requested head commit.')
    if base == head or git('merge-base', '--is-ancestor', base, head, allow_failure=True).returncode:
        raise PolicyError('Update the branch to include the tested base before merging.')
    current = metadata(head)
    if current is None:
        raise PolicyError('The head commit has no application metadata.')
    previous = metadata(base)
    if previous is None:
        files = git('ls-tree', '-r', '--name-only', base).stdout
        readme = git('show', f'{base}:README.md', allow_failure=True)
        if base != APPROVED_BOOTSTRAP or files != b'README.md\n' or readme.returncode or readme.stdout != APPROVED_BOOTSTRAP_README:
            raise PolicyError('Missing base metadata is allowed only for the approved README-only bootstrap.')
        if current != IMPORTED_METADATA:
            raise PolicyError('The source import must retain version 1.8.5 and build 40.')
        return current
    elif current == previous:
        return current
    elif current[1] <= previous[1] or current[2] <= previous[2]:
        raise PolicyError('Release PRs must increase both the version and build number.')

    if previous is not None:
        try:
            plan = json.loads(git('show', f'{head}:release-plan.json').stdout)
            major, minor, patch = previous[1]
            expected = {'patch': (major, minor, patch + 1),
                        'minor': (major, minor + 1, 0), 'major': (major + 1, 0, 0)}
            if (plan.get('version') != current[0] or plan.get('build') != current[2]
                    or expected.get(plan.get('type')) != current[1]):
                raise ValueError()
        except (PolicyError, ValueError, TypeError, AttributeError):
            raise PolicyError('A release plan must match the version/build and a single patch, minor or major increment.') from None

    for tag in git('for-each-ref', '--format=%(refname)', 'refs/tags').stdout.decode().splitlines():
        target = git('rev-parse', '--verify', f'{tag}^{{commit}}', allow_failure=True)
        if target.returncode:
            raise PolicyError('A release tag does not identify a commit.')
        if target.stdout.decode().strip() == head:
            # A rerun on the same immutable released commit is valid.
            continue
        tagged = metadata(tag)
        if tag.removeprefix('refs/tags/') in (current[0], 'v' + current[0]) or (
                tagged is not None and (tagged[0] == current[0] or tagged[2] == current[2])):
            raise PolicyError('The version or build number already belongs to another tagged commit.')
    return current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--head', required=True)
    arguments = parser.parse_args()
    try:
        version, _, build = check(arguments.base, arguments.head)
    except PolicyError as error:
        print(f'Version policy failed: {error}', file=sys.stderr)
        return 1
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            previous = metadata(arguments.base)
            release = previous is not None and previous != metadata(arguments.head)
            output.write(f'release={str(release).lower()}\n')
    print(f'Version policy passed: {version} (build {build}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
