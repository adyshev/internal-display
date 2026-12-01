"""Compile the production identity/discovery code against synthetic IOKit data."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform == "darwin" and shutil.which("xcrun"), "macOS SDK required")
class Compatibility(unittest.TestCase):
    def test_hardware_free_target_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "compatibility"
            result = subprocess.run(["xcrun", "clang", "-std=c11", "-Wall", "-Wextra", "-Werror",
                "-framework", "CoreFoundation", "-framework", "CoreGraphics", "-framework", "IOKit",
                "-I", str(ROOT / "Sources"), str(ROOT / "tests/panel_compatibility_fixture.c"),
                "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
