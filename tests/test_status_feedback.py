"""Exercise feedback lifetime without presenting UI or invoking display controls."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "macOS required")
class StatusFeedbackLifetime(unittest.TestCase):
    def test_replacement_dismissal_and_nonactivating_panel(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            main = folder / "main.swift"
            main.write_text(r'''
import AppKit
NSApplication.shared.setActivationPolicy(.prohibited)
var presentations = 0
let feedback = StatusFeedback(present: { panel in
    precondition(panel.styleMask.contains(.nonactivatingPanel))
    precondition(panel.ignoresMouseEvents && !panel.isKeyWindow)
    let content = panel.contentView!
    let label = content.subviews.compactMap { $0 as? NSTextField }.first!
    precondition(abs(label.frame.midY - content.bounds.midY) < 0.5)
    precondition(abs(label.frame.midX - content.bounds.midX) < 0.5)
    precondition(label.alignment == .center && label.alphaValue == 1)
    precondition(label.frame.height <= content.bounds.height - 32)
    precondition(content.bounds.height < 80)
    presentations += 1
}, screenFrame: { NSRect(x: 0, y: 0, width: 1200, height: 800) })
func spin(_ seconds: Double) { RunLoop.main.run(until: Date().addingTimeInterval(seconds)) }
weak var first: NSPanel?
autoreleasepool {
    feedback.show("Built-in display off")
    precondition(feedback.panel != nil)
    first = feedback.panel
}
spin(1)
autoreleasepool { feedback.show("Restoration needs attention. Use Restore Built-in Display.") }
precondition(first == nil && presentations == 2)
spin(3.2)
precondition(feedback.panel != nil, "Old dismissal hid replacement")
spin(1)
precondition(feedback.panel == nil, "Message did not expire")
for _ in 0..<50 { autoreleasepool { feedback.show("Built-in display restored"); feedback.dismiss() } }
precondition(feedback.panel == nil && presentations == 52)
print("PASS feedback lifetime")
''')
            executable = folder / "feedback"
            build = subprocess.run(["swiftc", "-swift-version", "5", "-module-cache-path", str(folder / "cache"),
                "-framework", "AppKit", "-framework", "Carbon", str(ROOT / "Sources/Preferences.swift"),
                str(main), "-o", str(executable)], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(executable)], capture_output=True, text=True, timeout=20)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn("PASS feedback lifetime", run.stdout)
