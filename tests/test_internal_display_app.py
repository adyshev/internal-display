"""Exercise startup gating and shortcut validation without changing the live desktop."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS Swift tools required')
class InternalDisplayPreferences(unittest.TestCase):
    def test_startup_gates_and_shortcut_validation(self):
        with tempfile.TemporaryDirectory(prefix='internal-display-test-') as directory:
            folder = Path(directory)
            main = folder / 'main.swift'
            main.write_text(r'''
import AppKit
import Carbon

// Automatic turn-off must require every precondition. Manual launches never do it.
for bits in 0..<256 {
    let flags = (0..<8).map { bits & (1 << $0) != 0 }
    let allowed = StartupPolicy.shouldTurnOff(loginLaunch: flags[0], loginEnabled: flags[1],
        turnOffEnabled: flags[2], internalOn: flags[3], externalOnline: flags[4], launchReady: flags[5], sessionReady: flags[6], recoveryReady: flags[7])
    precondition(allowed == (bits == 255), "Unexpected automatic display action for \(bits)")
}
var feedback = StatusFeedbackPolicy()
precondition(feedback.transition(to: .on, enabled: true) == nil)
precondition(feedback.transition(to: .off, enabled: false) == nil)
precondition(feedback.transition(to: .off, enabled: true) == nil)
precondition(feedback.transition(to: .recovery, enabled: true)?.contains("attention") == true)
for _ in 0..<1000 { precondition(feedback.transition(to: .recovery, enabled: true) == nil) }
precondition(feedback.transition(to: .unavailable, enabled: true) == nil)
precondition(feedback.transition(to: .on, enabled: true) == nil)
#if arch(x86_64)
let expectedOffFeedback = "Built-in display dimmed"
#else
let expectedOffFeedback = "Built-in display off"
#endif
precondition(feedback.transition(to: .off, enabled: true) == expectedOffFeedback)
precondition(feedback.transition(to: .on, enabled: true) == "Built-in display restored")
precondition(Shortcut.standard.valid)
precondition(Shortcut.standard.description == "⌃⌥⇧⌘B")
let encoded = try JSONEncoder().encode(Shortcut.standard)
let decoded = try JSONDecoder().decode(Shortcut.self, from: encoded)
precondition(decoded == Shortcut.standard)
for value in [
    Shortcut(key: 11, modifiers: 0, label: "B"),
    Shortcut(key: 11, modifiers: UInt32(shiftKey), label: "B"),
    Shortcut(key: 53, modifiers: UInt32(cmdKey), label: "Escape"),
    Shortcut(key: 999, modifiers: UInt32(cmdKey), label: "B"),
    Shortcut(key: 11, modifiers: UInt32(cmdKey) | 0x80000000, label: "B"),
    Shortcut(key: 11, modifiers: UInt32(cmdKey), label: "")
] { precondition(!value.valid) }
let event = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [.control, .option, .shift, .command],
    timestamp: 0, windowNumber: 0, context: nil, characters: "b", charactersIgnoringModifiers: "b",
    isARepeat: false, keyCode: 11)!
precondition(Shortcut.from(event) == Shortcut.standard)
precondition(DisplayState.on.actionTitle == "Turn Off")
precondition(DisplayState.off.actionTitle == "Turn On")
print("Startup and shortcut checks passed")
''')
            executable = folder / 'checks'
            build = subprocess.run([
                'swiftc', '-swift-version', '5', '-module-cache-path', str(folder / 'cache'),
                '-framework', 'AppKit', '-framework', 'Carbon',
                str(ROOT / 'Sources/Preferences.swift'), str(main), '-o', str(executable)
            ], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Startup and shortcut checks passed', result.stdout)

    @unittest.skipIf(os.environ.get('CI_HARDWARE_FREE') == '1',
                     'Hosted CI must not access real keyboard hardware')
    def test_keyboard_prepare_and_parent_exit_do_not_change_brightness(self):
        # Preparation must capture the level before a display transaction and must
        # exit on parent EOF without applying an override. No off command is sent.
        with tempfile.TemporaryDirectory(prefix='keyboard-session-test-') as directory:
            executable = Path(directory) / 'KeyboardBacklight'
            subprocess.run(['xcrun', 'clang', '-fobjc-arc', '-framework', 'Foundation',
                            str(ROOT / 'Sources/KeyboardBacklight.m'),
                            '-o', str(executable)], check=True, capture_output=True)
            before = subprocess.run([str(executable), '--check'], capture_output=True, text=True, timeout=5)
            if before.returncode == 2:
                self.skipTest('Built-in keyboard API unavailable in this environment')
            self.assertEqual(before.returncode, 0, before.stderr)
            import select
            child = subprocess.Popen([str(executable)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE)
            try:
                self.assertTrue(select.select([child.stdout], [], [], 5)[0], 'No preparation handshake')
                self.assertEqual(child.stdout.readline(), b'READY\n')
                child.stdin.close()
                self.assertEqual(child.wait(timeout=5), 0)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
                child.stdout.close()
                child.stderr.close()
