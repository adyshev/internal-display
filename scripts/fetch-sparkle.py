#!/usr/bin/env python3
"""Fetch a pinned dependency, verifying its archive and complete framework tree."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / 'Dependencies/Sparkle.json').read_text())
FRAMEWORK = ROOT / 'build/dependencies' / ('sparkle-' + LOCK['version']) / 'Sparkle.framework'

def verify_framework(root):
    actual = {}
    for path in root.rglob('*'):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            target = os.readlink(path)
            if not path.resolve().is_relative_to(root.resolve()):
                raise ValueError('Framework link escapes its bundle.')
            actual[name] = {'link': target}
        elif path.is_dir(): actual[name] = {'directory': True}
        elif path.is_file() and path.stat().st_nlink == 1:
            actual[name] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'executable': bool(path.stat().st_mode & 0o111)}
        else: raise ValueError('Unexpected framework entry.')
    if actual != LOCK['framework']: raise ValueError('Framework differs from reviewed dependency lock.')

def main():
    if FRAMEWORK.exists():
        verify_framework(FRAMEWORK)
        return
    FRAMEWORK.parent.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FRAMEWORK.parent.parent) as temporary:
        work = Path(temporary); archive = work / 'download.tar.xz'
        subprocess.run(['curl', '--fail', '--location', '--silent', '--show-error', '--proto', '=https', '--proto-redir', '=https',
                        '--max-time', '120', LOCK['url'], '-o', str(archive)], check=True, capture_output=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != LOCK['sha256']: raise ValueError('Dependency checksum mismatch.')
        with tarfile.open(archive) as stream:
            stream.extractall(work / 'extracted', filter='data')
        verify_framework(work / 'extracted/Sparkle.framework')
        FRAMEWORK.parent.mkdir(exist_ok=True)
        shutil.copytree(work / 'extracted/Sparkle.framework', FRAMEWORK, symlinks=True)
        verify_framework(FRAMEWORK)

if __name__ == '__main__':
    try: main()
    except Exception:
        print('Pinned Sparkle dependency unavailable or failed verification.', file=sys.stderr)
        sys.exit(1)
