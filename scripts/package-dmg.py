#!/usr/bin/env python3
"""Package an existing local signed bundle as a beta DMG with explicit signing status.

This script never rebuilds, launches, installs or changes the app. No credentials
or user settings are read. A failed attempt retains its fresh output directory;
release metadata is written only after image verification and successful detach.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from xml.parsers.expat import ExpatError


ROOT = Path(__file__).resolve().parents[1]
BUNDLE_NOTICES = {
    'Contents/Resources/LICENSE': 'LICENSE',
    'Contents/Resources/THIRD-PARTY-NOTICES.md': 'THIRD-PARTY-NOTICES.md',
    'Contents/Resources/Sparkle-LICENSE.txt': 'Dependencies/Sparkle-LICENSE.txt',
}
APP_NAME = 'Internal Display.app'
BUNDLE_ID = 'local.dotfiles.InternalDisplay'
EXECUTABLES = {'InternalDisplay', 'KeyboardBacklight', 'PanelPower'}
BUNDLE_FILES = {
    'Contents/Info.plist', 'Contents/Resources/PrivacyInfo.xcprivacy',
    'Contents/Resources/AppIcon.icns',
    'Contents/_CodeSignature/CodeResources',
    *(f'Contents/MacOS/{name}' for name in EXECUTABLES),
}
BUNDLE_DIRS = {'Contents', 'Contents/MacOS', 'Contents/Resources', 'Contents/_CodeSignature'}
# The upstream framework remains byte-for-byte signed. Only the locked tree and
# exact internal relative symlinks are permitted; no broad Frameworks exception.
DEPENDENCY = json.loads((Path(__file__).resolve().parents[1] / 'Dependencies/Sparkle.json').read_text())
FRAMEWORK_ENTRIES = DEPENDENCY['framework']
FRAMEWORK_PREFIX = 'Contents/Frameworks/Sparkle.framework/'
BUNDLE_FILES |= BUNDLE_NOTICES.keys() | {FRAMEWORK_PREFIX + k for k, v in FRAMEWORK_ENTRIES.items() if 'sha256' in v}
BUNDLE_DIRS |= {'Contents/Frameworks', 'Contents/Frameworks/Sparkle.framework'} | {FRAMEWORK_PREFIX + k for k, v in FRAMEWORK_ENTRIES.items() if 'directory' in v}
BUNDLE_LINKS = {FRAMEWORK_PREFIX + k: v['link'] for k, v in FRAMEWORK_ENTRIES.items() if 'link' in v}

README = """Internal Display — beta build

This beta build is ad-hoc signed and is NOT notarized.
Publishing a version does not establish website distribution readiness.
Do not disable Gatekeeper or other macOS security protections to run it.

The image contains only Internal Display.app, an Applications shortcut and this notice.
It does not install or launch anything automatically. Do not run a second copy
alongside an installed app. Preserve the registered login-item location and
settings when deliberately replacing a build; restore and quit the old app first.

Strict compatibility guards remain enabled. This is not a hardware-safety
certification. Read the accompanying release notes before any coordinated trial.
"""


class PackageError(Exception):
    """A failure described without forwarding paths or tool diagnostics."""


def run_tool(arguments, label, timeout=120):
    try:
        result = subprocess.run(arguments, capture_output=True, text=True,
                                check=False, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise PackageError(f'{label} could not complete.') from error
    if result.returncode:
        raise PackageError(f'{label} failed.')
    return result


def bundle_layout(architecture=None):
    # Both builds carry the same locked updater. None retains the ARM profile
    # for existing callers; architecture must never be inferred from omissions.
    if architecture in (None, 'arm64', 'x86_64'):
        return BUNDLE_FILES, BUNDLE_DIRS, BUNDLE_LINKS
    raise PackageError('Unsupported architecture.')


def bundle_metadata(app, architecture=None):
    allowed_files, allowed_directories, allowed_links = bundle_layout(architecture)
    if app.name != APP_NAME or app.is_symlink() or not app.is_dir():
        raise PackageError('Expected a regular Internal Display.app directory.')
    files, directories, links = set(), set(), {}
    for path in app.rglob('*'):
        mode = path.lstat().st_mode
        relative = path.relative_to(app).as_posix()
        if stat.S_ISLNK(mode):
            target = os.readlink(path)
            if relative not in allowed_links or allowed_links[relative] != target or not path.resolve().is_relative_to(app.resolve()):
                raise PackageError('Unreviewed bundle link.')
            links[relative] = target
        elif stat.S_ISDIR(mode):
            directories.add(relative)
        elif stat.S_ISREG(mode):
            if path.stat().st_nlink != 1:
                raise PackageError('Bundle hard links are not allowed.')
            files.add(relative)
        else:
            raise PackageError('Bundle links and special files are not allowed.')
    if files != allowed_files or directories != allowed_directories or links != allowed_links:
        raise PackageError('Bundle contents differ from the reviewed packaging allowlist.')
    for bundled, source in BUNDLE_NOTICES.items():
        if (app / bundled).read_bytes() != (ROOT / source).read_bytes():
            raise PackageError('Bundled license notice differs from the reviewed source.')
    for name, entry in FRAMEWORK_ENTRIES.items():
        if 'sha256' in entry:
            path = app / (FRAMEWORK_PREFIX + name)
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256'] or bool(path.stat().st_mode & 0o111) != entry['executable']:
                raise PackageError('Bundled Sparkle differs from the pinned framework.')
    try:
        info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    except (ValueError, plistlib.InvalidFileException, ExpatError) as error:
        raise PackageError('Bundle metadata is invalid.') from error
    if not isinstance(info, dict) or any(info.get(key) != value for key, value in {
        'CFBundleIdentifier': BUNDLE_ID,
        'CFBundleExecutable': 'InternalDisplay',
        'CFBundleName': 'Internal Display',
        'CFBundlePackageType': 'APPL',
    }.items()):
        raise PackageError('Bundle identity does not match Internal Display.')
    intel = architecture == 'x86_64'
    expected_feed = 'https://updates.display.heet.me/updates/beta/' + ('intel/' if intel else '') + 'appcast.xml'
    if (info.get('LSMinimumSystemVersion') != ('12.0' if intel else '26.0')
            or info.get('SUFeedURL') != expected_feed
            or info.get('IDUpdateDistributionReady') is not True
            or info.get('SURequireSignedFeed') is not True
            or info.get('SUVerifyUpdateBeforeExtraction') is not True
            or type(info.get('SUSignedFeedFailureExpirationInterval')) is not int
            or info['SUSignedFeedFailureExpirationInterval'] != 0
            or info.get('SUEnableSystemProfiling') is not False):
        raise PackageError('Bundle update configuration does not match its architecture.')
    version, build = info.get('CFBundleShortVersionString'), info.get('CFBundleVersion')
    if not isinstance(version, str) or not re.fullmatch(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', version):
        raise PackageError('Bundle version must contain three decimal components.')
    if not isinstance(build, str) or not re.fullmatch(r'[1-9][0-9]*', build):
        raise PackageError('Bundle build must be a positive decimal integer.')
    for name in EXECUTABLES:
        if not (app / 'Contents/MacOS' / name).stat().st_mode & stat.S_IXUSR:
            raise PackageError('A required executable has no execute permission.')
    return version, build


def verify_bundle(app, runner=run_tool, architecture=None):
    metadata = bundle_metadata(app, architecture)
    for target in (app, *(app / 'Contents/MacOS' / name for name in sorted(EXECUTABLES))):
        runner(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(target)],
               'Bundle signature verification')
        result = runner(['/usr/bin/codesign', '--display', '--verbose=4', str(target)],
                        'Bundle signature inspection')
        if 'Signature=adhoc' not in result.stderr.splitlines():
            raise PackageError('Only an ad-hoc signed internal test build is supported.')
    return metadata


def copy_bundle(app, destination, architecture=None):
    """Copy reviewed bytes and modes only; omit ownership and extended attributes."""
    allowed_files, allowed_directories, allowed_links = bundle_layout(architecture)
    destination.mkdir()
    for relative in sorted(allowed_directories, key=lambda item: (item.count('/'), item)):
        (destination / relative).mkdir(mode=0o755)
    for relative in sorted(allowed_files):
        target = destination / relative
        # A source replaced by a link during staging must not be followed or
        # copied as a link and subsequently chmod'ed through its target.
        descriptor = os.open(app / relative, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, 'rb') as source:
            metadata = os.fstat(source.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
                raise PackageError('Input bundle changed while staging.')
            with target.open('xb') as copied:
                shutil.copyfileobj(source, copied)
        entry = FRAMEWORK_ENTRIES.get(relative.removeprefix(FRAMEWORK_PREFIX), {}) if relative.startswith(FRAMEWORK_PREFIX) else {}
        target.chmod(0o755 if relative.startswith('Contents/MacOS/') or entry.get('executable') else 0o644)
    for relative, target in allowed_links.items():
        (destination / relative).symlink_to(target)


def inspect_image(mountpoint, version, build, runner, architecture=None):
    if {path.name for path in mountpoint.iterdir()} != {APP_NAME, 'Applications', 'README.txt'}:
        raise PackageError('Mounted image contains unexpected files.')
    link = mountpoint / 'Applications'
    if not link.is_symlink() or os.readlink(link) != '/Applications':
        raise PackageError('Mounted Applications shortcut is invalid.')
    readme = mountpoint / 'README.txt'
    if readme.is_symlink() or not readme.is_file() or readme.read_bytes() != README.encode('utf-8'):
        raise PackageError('Mounted test-build notice is invalid.')
    if verify_bundle(mountpoint / APP_NAME, runner, architecture) != (version, build):
        raise PackageError('Mounted bundle metadata does not match the input.')


def package(app, output, commit, notes, runner=run_tool, architecture=None):
    app, notes = Path(app).absolute(), Path(notes).absolute()
    output = Path(output).absolute()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise PackageError('Commit must be a full lowercase 40-character Git hash.')
    if notes.is_symlink() or not notes.is_file():
        raise PackageError('Release notes must be a regular UTF-8 text file.')
    note_bytes = notes.read_bytes()
    try:
        note_text = note_bytes.decode('utf-8')
    except UnicodeDecodeError as error:
        raise PackageError('Release notes must be valid UTF-8.') from error
    if not note_text.strip() or '\0' in note_text:
        raise PackageError('Release notes must be nonempty text.')
    version, build = verify_bundle(app, runner, architecture)
    if architecture is not None:
        if architecture not in ('arm64', 'x86_64'):
            raise PackageError('Unsupported architecture.')
        for name in sorted(EXECUTABLES):
            result = runner(['/usr/bin/lipo', '-archs', str(app / 'Contents/MacOS' / name)], 'Architecture inspection')
            if result.stdout.strip() != architecture:
                raise PackageError('Executable architecture does not match package.')
    suffix = '-Intel' if architecture == 'x86_64' else ''
    if output.is_symlink() or output.exists():
        raise PackageError('Output already exists; choose a fresh output directory.')
    if not output.parent.is_dir() or app.resolve() in output.resolve().parents:
        raise PackageError('Output must have an existing parent outside the input bundle.')
    try:
        output.mkdir(mode=0o700)
    except FileExistsError as error:
        raise PackageError('Output already exists; choose a fresh output directory.') from error

    filename = f'Internal-Display-{version}-beta-build-{build}{suffix}.dmg'
    image = output / filename
    work = Path(tempfile.mkdtemp(prefix='.package-', dir=output))
    stage, mountpoint = work / 'payload', work / 'mount'
    stage.mkdir()
    mountpoint.mkdir()
    cleanup_work = True
    try:
        copy_bundle(app, stage / APP_NAME, architecture)
        (stage / 'Applications').symlink_to('/Applications')
        (stage / 'README.txt').write_bytes(README.encode('utf-8'))
        if verify_bundle(stage / APP_NAME, runner, architecture) != (version, build):
            raise PackageError('Input bundle changed while staging.')
        runner(['/usr/bin/hdiutil', 'create', '-srcfolder', str(stage),
                '-volname', 'Internal Display', '-fs', 'HFS+', '-format', 'UDZO',
                '-nospotlight', '-noanyowners', str(image)], 'DMG creation')
        runner(['/usr/bin/hdiutil', 'verify', str(image)], 'DMG checksum verification')
        attached = False
        try:
            runner(['/usr/bin/hdiutil', 'attach', str(image), '-readonly', '-nobrowse',
                    '-noautoopen', '-noautofsck', '-mountpoint', str(mountpoint)], 'Read-only DMG attach')
            attached = True
            inspect_image(mountpoint, version, build, runner, architecture)
        finally:
            # Also attempt detach after a failed attach: hdiutil may have mounted
            # before reporting a later error. Never remove a mounted directory.
            try:
                runner(['/usr/bin/hdiutil', 'detach', str(mountpoint)], 'DMG detach')
            except PackageError:
                if attached or os.path.ismount(mountpoint):
                    cleanup_work = False
                    raise PackageError('DMG detach failed; output retained for manual recovery.')
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        metadata = {
            'schema': 1, 'version': version, 'build': build, 'commit': commit,
            'filename': filename, 'sha256': digest, 'distribution': 'beta',
            'signing': 'adhoc', 'notarized': False,
        }
        if architecture == 'x86_64':
            metadata['architecture'] = architecture
        (output / ('SHA256SUMS' + suffix)).write_text(f'{digest}  {filename}\n', encoding='utf-8')
        (output / ('RELEASE-NOTES' + suffix + '.md')).write_bytes(note_bytes)
        (output / ('release' + suffix.lower() + '.json')).write_text(json.dumps(metadata, indent=2) + '\n', encoding='utf-8')
        return metadata
    finally:
        if cleanup_work:
            shutil.rmtree(work)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--notes', required=True, type=Path)
    parser.add_argument('--architecture', choices=['arm64', 'x86_64'])
    args = parser.parse_args(argv)
    try:
        metadata = package(args.app, args.output, args.commit, args.notes, architecture=args.architecture)
    except (PackageError, OSError) as error:
        message = str(error) if isinstance(error, PackageError) else 'Packaging filesystem operation failed.'
        print(message, file=sys.stderr)
        return 1
    print(f"Verified beta package: {metadata['filename']} (not notarized).")
    return 0


if __name__ == '__main__':
    sys.exit(main())
