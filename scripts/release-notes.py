#!/usr/bin/env python3
"""Validate the versioned changelog and extract the current release's notes."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import plistlib
import re
import sys
from xml.parsers.expat import ExpatError

ROOT = Path(__file__).resolve().parents[1]
HEADING = re.compile(r'^## \[(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\] — build ([1-9]\d*)$', re.MULTILINE)
SECTIONS = ('Added', 'Changed', 'Fixed', 'Known limitations')
PLACEHOLDER = re.compile(r'\b(?:TODO|TBD|FIXME|PLACEHOLDER)\b', re.IGNORECASE)


class PolicyError(Exception):
    """A safe, fixed-text release policy error."""


@dataclass(frozen=True)
class Entry:
    version: str
    build: int
    text: str


def metadata(root=ROOT):
    try:
        info = plistlib.loads((root / 'Resources/Info.plist').read_bytes())
        version, build = info['CFBundleShortVersionString'], info['CFBundleVersion']
        if not isinstance(version, str) or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', version):
            raise ValueError()
        if not isinstance(build, str) or not re.fullmatch(r'[1-9]\d*', build):
            raise ValueError()
        return version, int(build)
    except (OSError, KeyError, TypeError, ValueError, plistlib.InvalidFileException, ExpatError):
        raise PolicyError('Application version metadata is missing or invalid.') from None


def parse_changelog(text):
    headings = list(HEADING.finditer(text))
    if not headings or len(re.findall(r'^## ', text, re.MULTILINE)) != len(headings):
        raise PolicyError('Use release headings in the form ## [1.2.3] — build 4.')
    entries = []
    for index, match in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        body = text[match.end():end]
        sections = list(re.finditer(r'^### (.+)$', body, re.MULTILINE))
        if tuple(section.group(1) for section in sections) != SECTIONS:
            raise PolicyError('Every release needs Added, Changed, Fixed and Known limitations sections in order.')
        if body[:sections[0].start()].strip():
            raise PolicyError('Put release descriptions inside the named changelog sections.')
        for position, section in enumerate(sections):
            section_end = sections[position + 1].start() if position + 1 < len(sections) else len(body)
            content = body[section.end():section_end].strip()
            bullets = re.findall(r'^- (.+)', content, re.MULTILINE)
            if not bullets or PLACEHOLDER.search(content) or any(len(re.sub(r'[^A-Za-z]', '', bullet)) < 18 for bullet in bullets):
                raise PolicyError('Changelog sections require descriptive bullets, without empty or placeholder summaries.')
        entry = Entry('.'.join(match.groups()[:3]), int(match.group(4)), text[match.start():end].strip() + '\n')
        if entries and (tuple(map(int, entry.version.split('.'))) >= tuple(map(int, entries[-1].version.split('.'))) or entry.build >= entries[-1].build):
            raise PolicyError('Changelog releases must have unique, decreasing versions and build numbers.')
        entries.append(entry)
    return text[:headings[0].start()], entries


def current_entry(root=ROOT):
    try:
        text = (root / 'CHANGELOG.md').read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        raise PolicyError('The release changelog could not be read.') from None
    _, entries = parse_changelog(text)
    if (entries[0].version, entries[0].build) != metadata(root):
        raise PolicyError('The newest changelog entry must match the application version and build exactly.')
    return entries[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        entry = current_entry()
        args.output.write_text(entry.text, encoding='utf-8')
    except PolicyError as error:
        print(f'Release notes failed: {error}', file=sys.stderr)
        return 1
    except OSError:
        print('Release notes failed: the requested output could not be written.', file=sys.stderr)
        return 1
    print(f'Release notes prepared for {entry.version} (build {entry.build}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
