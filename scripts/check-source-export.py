#!/usr/bin/env python3
"""Reject common accidental private inputs without echoing their contents.

This is a narrow repository hygiene gate, not a complete secret/PII detector.
Review every diff and any new file format before publishing.
"""
from pathlib import Path, PurePosixPath
import hashlib
import re
import subprocess
import sys


RULES = {
    'personal home path': re.compile(r'/(?:Users|home)/[^\s/`"\']+'),
    'email address': re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
    'private key': re.compile(r'-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----'),
    'credential token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|sk_live_[A-Za-z0-9]{16,})\b'),
}
BLOCKED_PARTS = {'build', 'diagnostics', 'evidence', '__pycache__', '.aws', '.ssh', '.terraform'}
BLOCKED_SUFFIXES = {'.log', '.p12', '.p8', '.pem', '.key', '.zip', '.dmg', '.tfstate', '.tfplan', '.tfvars'}


# Public upstream copyright/license attribution is retained (trailing whitespace normalized). This exact
# reviewed file is not local/customer data; modified text loses the exception.
PUBLIC_LICENSE_HASHES = {
    'Dependencies/Sparkle-LICENSE.txt': '816be66341dd11b22806862dffd8392b240babaced1cdf24da2ff413ef00c3fd'
}


# Reviewed synthetic website UI renders used only by the product README.
PUBLIC_IMAGE_HASHES = {
    'docs/images/window-settings-dark.png': '3930777a5ac99280da214aa9870b58071c398145b91ab059946d25c6c8009728',
    'docs/images/window-settings-light.png': '5c85cb21c41fe10bc6c7d1845d6be1e3f3bf6ccccf42b045cf1767790f83c3d2',
    'docs/images/window-statistics-dark.png': '2df60b69617f74d008a858f8b59b4a095b1285f8996888b864691a99915c6865',
    'docs/images/window-statistics-light.png': 'f6d4b0ade55d6073b73bd78b7668660d48881038d50b73c46026ab4e6369858f',
}


def inspect(name, data, mode='100644'):
    path = PurePosixPath(name)
    issues = []
    if set(path.parts) & BLOCKED_PARTS or path.suffix in BLOCKED_SUFFIXES or path.name.startswith('.env') or path.name == 'LOCAL-CONTEXT.md' or '.tfstate' in path.name or path.name.endswith('.tfvars.json'):
        issues.append('local/private file')
    if mode not in {'100644', '100755'}:
        issues.append('symlink or unsupported Git object')
    if PUBLIC_IMAGE_HASHES.get(name) == hashlib.sha256(data).hexdigest():
        return issues
    try:
        content = data.decode('utf-8')
    except UnicodeDecodeError:
        return issues + ['unreviewed binary file']
    if '\0' in content:
        issues.append('unreviewed binary file')
    for label, rule in RULES.items():
        for match in rule.finditer(content):
            if label == 'email address':
                if PUBLIC_LICENSE_HASHES.get(name) == hashlib.sha256(data).hexdigest():
                    continue
            issues.append(label)
            break
    return issues


def main():
    root = Path(__file__).resolve().parents[1]
    entries = subprocess.check_output(['git', 'ls-files', '--stage', '-z'], cwd=root).split(b'\0')
    failures = []
    count = 0
    for entry in filter(None, entries):
        metadata, raw_name = entry.split(b'\t', 1)
        mode, _, stage = metadata.decode().split()
        if stage != '0':
            failures.append('Unresolved index entry')
            continue
        name = raw_name.decode('utf-8')
        path = root / name
        data = path.read_bytes() if mode in {'100644', '100755'} else b''
        issues = inspect(name, data, mode)
        # File paths can themselves be sensitive. Output only a count and rules.
        failures.extend(issues)
        count += 1
    if failures:
        print('Source export rejected: ' + ', '.join(sorted(set(failures))), file=sys.stderr)
        return 1
    print(f'Source export checked: {count} tracked text files; manual review still required.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
