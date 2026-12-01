#!/usr/bin/env python3
"""Check explicit spec dependencies, local references and changelog discipline."""
import argparse
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
APPROVED_BOOTSTRAP = 'cb5e4ea39a42b0b93fca531e9d5361439b4e73dd'
APPROVED_BOOTSTRAP_README = ('# internal-display\n'
                             'Control your MacBook’s built-in display. Free beta for macOS, open source under MIT.\n').encode('utf-8')
SPEC = importlib.util.spec_from_file_location('internal_display_release_notes', ROOT / 'scripts/release-notes.py')
NOTES = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = NOTES
SPEC.loader.exec_module(NOTES)
PolicyError = NOTES.PolicyError
FIELDS = {'id', 'title', 'status', 'document', 'depends_on', 'code', 'tests'}
SECTIONS = ('Problem', 'Behavior', 'Dependencies', 'Acceptance criteria', 'Validation evidence', 'Out of scope')


def local_reference(value, root):
    if not isinstance(value, str) or not value or '\\' in value:
        raise PolicyError('Spec references must be repository-relative file paths.')
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or str(path) != value:
        raise PolicyError('Spec references must be normalized repository-relative file paths.')
    target = root / value
    if not target.is_file() or not target.resolve().is_relative_to(root.resolve()):
        raise PolicyError('A spec reference is missing or escapes the repository.')
    return value


def check_specs(root=ROOT):
    try:
        data = json.loads((root / 'specs/index.json').read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        raise PolicyError('The spec dependency index could not be read.') from None
    if not isinstance(data, dict) or set(data) != {'schema_version', 'specs'} or type(data['schema_version']) is not int or data['schema_version'] != 1 or not isinstance(data['specs'], list) or not data['specs']:
        raise PolicyError('The spec dependency index has an unsupported schema.')
    specs = {}
    documents = set()
    for item in data['specs']:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise PolicyError('A spec record has missing or unknown fields.')
        identifier = item['id']
        if not isinstance(identifier, str) or not re.fullmatch(r'ID-[0-9]{3}', identifier) or identifier in specs:
            raise PolicyError('Spec IDs must be unique identifiers in the form ID-001.')
        if item['status'] not in ('proposed', 'implemented', 'validated') or not isinstance(item['title'], str) or len(item['title'].strip()) < 8:
            raise PolicyError('A spec needs a descriptive title and an allowed status.')
        document = local_reference(item['document'], root)
        if not document.startswith('specs/') or not document.endswith('.md') or document in documents:
            raise PolicyError('Each spec must own one unique Markdown document in specs/.')
        documents.add(document)
        for field in ('depends_on', 'code', 'tests'):
            values = item[field]
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values) or len(values) != len(set(values)):
                raise PolicyError('Spec references and dependencies must be lists of unique strings.')
        for value in item['code'] + item['tests']:
            local_reference(value, root)
        if item['status'] != 'proposed' and (not item['code'] or not item['tests']):
            raise PolicyError('Implemented or validated specs require code and test references.')
        try:
            text = (root / document).read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            raise PolicyError('A spec document could not be read.') from None
        if not text.startswith(f'# {identifier} — '):
            raise PolicyError('A spec document heading must begin with its indexed ID.')
        sections = list(re.finditer(r'^## (.+)$', text, re.MULTILINE))
        if tuple(section.group(1) for section in sections) != SECTIONS:
            raise PolicyError('A spec document must contain all template sections in order.')
        for number, section in enumerate(sections):
            end = sections[number + 1].start() if number + 1 < len(sections) else len(text)
            if len(text[section.end():end].strip()) < 20:
                raise PolicyError('Spec sections require concrete descriptions or explicit scope limits.')
        specs[identifier] = item
    for item in specs.values():
        if any(dependency not in specs for dependency in item['depends_on']):
            raise PolicyError('A spec depends on an unknown spec ID.')
    visiting, visited = set(), set()

    def visit(identifier):
        if identifier in visiting:
            raise PolicyError('The spec dependency graph contains a cycle.')
        if identifier in visited:
            return
        visiting.add(identifier)
        for dependency in specs[identifier]['depends_on']:
            visit(dependency)
        visiting.remove(identifier)
        visited.add(identifier)
    for identifier in specs:
        visit(identifier)
    return specs


def impact(specs, changed_path):
    if not isinstance(changed_path, str) or not changed_path or '\\' in changed_path or PurePosixPath(changed_path).is_absolute() or '..' in PurePosixPath(changed_path).parts or str(PurePosixPath(changed_path)) != changed_path:
        raise PolicyError('Impact queries require one normalized repository-relative path.')
    # Permit deleted paths; impact describes the checked-in map, not filesystem existence.
    direct = {identifier for identifier, item in specs.items() if changed_path in [item['document'], *item['code'], *item['tests']]}
    affected = set(direct)
    while True:
        added = {identifier for identifier, item in specs.items() if any(dependency in affected for dependency in item['depends_on'])} - affected
        if not added:
            return {'direct': sorted(direct), 'transitive': sorted(affected - direct)}
        affected.update(added)


def git(root, *arguments, optional=False):
    result = subprocess.run(['git', *arguments], cwd=root, capture_output=True)
    if result.returncode and not optional:
        raise PolicyError('Required changelog history could not be read.')
    return result


def check_history(base, root=ROOT):
    if not re.fullmatch(r'[0-9a-f]{40}', base):
        raise PolicyError('The changelog base must be an explicit full commit SHA.')
    current = NOTES.current_entry(root)
    old = git(root, 'show', f'{base}:CHANGELOG.md', optional=True)
    if old.returncode:
        tree = git(root, 'ls-tree', '-r', '--name-only', base).stdout
        readme = git(root, 'show', f'{base}:README.md', optional=True)
        if base != APPROVED_BOOTSTRAP or tree != b'README.md\n' or readme.returncode or readme.stdout != APPROVED_BOOTSTRAP_README:
            raise PolicyError('A missing previous changelog is allowed only for the approved README-only bootstrap.')
        return
    try:
        old_prefix, previous = NOTES.parse_changelog(old.stdout.decode('utf-8'))
        new_prefix, entries = NOTES.parse_changelog((root / 'CHANGELOG.md').read_text(encoding='utf-8'))
    except (OSError, UnicodeError):
        raise PolicyError('Changelog history could not be decoded.') from None
    if current == previous[0]:
        if entries != previous:
            raise PolicyError('Ordinary PRs must preserve all previous changelog entries; use UNRELEASED.md.')
        return
    if tuple(map(int, current.version.split('.'))) <= tuple(map(int, previous[0].version.split('.'))) or current.build <= previous[0].build:
        raise PolicyError('Release PRs need a new changelog entry with increased version and build.')
    if entries[1:] != previous:
        raise PolicyError('Append one new release at the top; preserve all previous changelog entries.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', help='Exact tested main commit; checks append-only changelog history.')
    parser.add_argument('--impact', help='Repository-relative changed file; prints direct and transitive spec IDs.')
    args = parser.parse_args()
    try:
        specs = check_specs()
        NOTES.current_entry()
        if args.base:
            check_history(args.base)
        if args.impact:
            print(json.dumps(impact(specs, args.impact), indent=2))
        else:
            print(f'Spec and changelog checks passed ({len(specs)} specs).')
    except PolicyError as error:
        print(f'Spec policy failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
