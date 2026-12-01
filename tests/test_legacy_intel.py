"""Availability regression checks; never launch helpers or mutate display state."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class LegacyIntel(unittest.TestCase):
    def test_monterey_api_availability_with_sparkle(self):
        sources = [str(p) for p in sorted((ROOT / 'Sources').glob('*.swift')) if p.name != 'main.swift']
        with tempfile.TemporaryDirectory() as directory:
            commands = [
                ['xcrun', 'swiftc', '-typecheck', '-target', 'x86_64-apple-macos12.0',
                 '-swift-version', '5', '-module-cache-path', directory,
                 '-F', str(ROOT / 'build/dependencies/sparkle-2.10.0'), '-framework', 'Sparkle',
                 *sources, str(ROOT / 'Sources/main.swift')],
                ['xcrun', 'clang', '-fsyntax-only', '-target', 'x86_64-apple-macos12.0',
                 '-Werror=unguarded-availability-new', str(ROOT / 'Sources/IntelDimming.c')],
                ['xcrun', 'clang', '-fsyntax-only', '-fobjc-arc', '-target', 'x86_64-apple-macos12.0',
                 '-Werror=unguarded-availability-new', str(ROOT / 'Sources/KeyboardBacklight.m')],
            ]
            for command in commands:
                result = subprocess.run(command, capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_build_minimum_and_helper_target_stay_aligned(self):
        source = (ROOT / 'build.sh').read_text()
        self.assertIn('target=x86_64-apple-macos12.0', source)
        self.assertIn('Set :LSMinimumSystemVersion 12.0', source)
        self.assertIn('target=arm64-apple-macos26.0', source)
        self.assertIn('Set :SUFeedURL https://updates.display.heet.me/updates/beta/intel/appcast.xml', source)
