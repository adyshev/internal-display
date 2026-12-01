"""Exercise the Swift session controller with fake helpers; never load panel APIs."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]

FAKE = r'''
import os, select, sys, time
mode = os.environ['PANEL_TEST_MODE']
log_path = os.environ['PANEL_TEST_LOG']
def log(event):
    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.write(fd, (event + '\n').encode()); os.close(fd)
def emit(data):
    if mode == 'fragment':
        for byte in data:
            os.write(1, bytes([byte])); time.sleep(0.001)
    else: os.write(1, data)
def restored():
    bad = mode == 'restore-fail' and not os.path.exists(os.environ['PANEL_TEST_RECOVER'])
    log('ON-FAILED' if bad else 'ON')
    emit(b'RESTORED 0\n' if bad else b'RESTORED 1\n')
    return 3 if bad else 0
arguments = sys.argv[1:]
if mode in ('no-external', 'allow-routing', 'allow-crash'):
    log('ARGS ' + ' '.join(arguments))
allow_no_external = arguments[-1:] == ['--allow-no-external']
if arguments in (['--check'], ['--check', '--allow-no-external']):
    log('CHECK')
    if mode == 'no-external' and not allow_no_external: sys.exit(2)
    emit(b'PANEL 37\nPANEL 38\n' if mode == 'bad-check' else b'PANEL 37\n')
    sys.exit(0)
if arguments == ['--restore', '37']:
    log('FALLBACK')
    sys.exit(restored())
if arguments not in (['--session', '37'], ['--session', '37', '--allow-no-external']): sys.exit(7)
if mode == 'no-external' and not allow_no_external: sys.exit(2)
log('PREPARE')
if mode == 'no-ready': sys.exit(2)
emit(b'READY\n')
if os.read(0, 1) != b'0':
    log('UNARMED-EOF'); sys.exit(0)
log('OFF')
if mode == 'coalesced':
    log('ON'); emit(b'OFF 1\nRESTORED 1\n'); sys.exit(0)
if mode != 'no-off-ack': emit(b'OFF 1\n')
if mode == 'crash' or (mode == 'allow-crash' and allow_no_external):
    time.sleep(0.15); sys.exit(3)
deadline = time.monotonic() + (0.5 if mode in ('lease', 'disconnect') else 10)
while time.monotonic() < deadline:
    if select.select([0], [], [], min(0.05, max(0, deadline-time.monotonic())))[0]:
        command = os.read(0, 64)
        if not command: break
        if set(command) != {ord('K')}: sys.exit(8)
        log('HEARTBEAT'); deadline = time.monotonic() + 10
if mode == 'late-restorer': time.sleep(7)
code = restored()
if mode == 'restart': time.sleep(0.2)
sys.exit(code)
'''

DRIVER = r'''
import Foundation
import Darwin
let helper = URL(fileURLWithPath: CommandLine.arguments[1])
let mode = CommandLine.arguments[2]
let session = PanelPowerSession(helperURL: helper)
let log = ProcessInfo.processInfo.environment["PANEL_TEST_LOG"]!
precondition(!FileManager.default.fileExists(atPath: log), "init started a helper")
var events: [Bool] = []
session.onSessionEnded = { events.append($0 != nil) }
func spin(_ seconds: TimeInterval) { RunLoop.main.run(until: Date().addingTimeInterval(seconds)) }
func idle() { precondition(!session.isActive && !session.requestedOff && !session.recoveryNeeded) }
do {
    if mode == "readonly" {
        let identity = try session.check()
        precondition(identity == "37")
        idle(); precondition(events.isEmpty)
    } else if mode == "no-external" {
        var checkRejected = false
        do { _ = try session.check() } catch { checkRejected = true }
        var startRejected = false
        do { try session.start() } catch { startRejected = true }
        precondition(checkRejected && startRejected)
        idle()
        let allowedIdentity = try session.check(allowNoExternal: true)
        precondition(allowedIdentity == "37")
        try session.start(allowNoExternal: true)
        precondition(session.isActive)
        try session.restore(); idle()
        startRejected = false
        do { try session.start() } catch { startRejected = true }
        precondition(startRejected && events.isEmpty)
        idle()
    } else if mode == "allow-routing" || mode == "allow-crash" {
        let strictIdentity = try session.check()
        let allowedIdentity = try session.check(allowNoExternal: true)
        precondition(strictIdentity == "37" && allowedIdentity == "37")
        try session.start(allowNoExternal: true)
        if mode == "allow-crash" {
            spin(0.7); idle(); precondition(events == [true])
        } else {
            try session.restore(); idle(); precondition(events.isEmpty)
        }
        try session.start()
        precondition(session.isActive)
        try session.restore(); idle()
    } else if ["bad-check", "no-ready", "coalesced", "no-off-ack"].contains(mode) {
        var rejected = false
        do { try session.start() } catch { rejected = true }
        precondition(rejected)
        idle(); precondition(events.isEmpty)
    } else {
        try session.start()
        precondition(session.isActive && session.requestedOff && !session.recoveryNeeded)
        if mode == "crash" {
            spin(0.7); idle(); precondition(events == [true])
        } else if mode == "lease" {
            Thread.sleep(forTimeInterval: 1)
            spin(0.2); idle(); precondition(events == [false])
        } else if mode == "disconnect" {
            spin(0.9); idle(); precondition(events == [false])
            try session.start()
            spin(0.15)
            precondition(session.isActive && events == [false])
            try session.restore(); idle()
        } else if mode == "restore-fail" {
            var rejected = false
            do { try session.restore() } catch { rejected = true }
            precondition(rejected && session.recoveryNeeded && !session.requestedOff)
            let gate = UpdateGate()
            var installations = 0
            gate.enqueue { installations += 1 }
            for _ in 0..<3 {
                var blocked = false
                do { try session.start() } catch { blocked = true }
                precondition(blocked && session.recoveryNeeded)
                rejected = false
                do { try session.restore() } catch { rejected = true }
                precondition(rejected && session.recoveryNeeded)
                gate.advance(UpdateSafety(off: session.requestedOff, recovering: session.recoveryNeeded, liveHelpers: session.hasLiveHelpers)) { true }
                precondition(installations == 0 && gate.pending)
            }
            let marker = ProcessInfo.processInfo.environment["PANEL_TEST_RECOVER"]!
            try Data().write(to: URL(fileURLWithPath: marker))
            try session.restore(); idle(); precondition(events.isEmpty)
            gate.advance(UpdateSafety(off: session.requestedOff, recovering: session.recoveryNeeded, liveHelpers: session.hasLiveHelpers)) { true }
            precondition(installations == 1)
        } else if mode == "late-restorer" {
            var restoreBlocked = false
            do { try session.restore() } catch { restoreBlocked = true }
            precondition(restoreBlocked && session.recoveryNeeded && !session.requestedOff,
                         "Normal quit must not succeed while an older ON writer lives")
            var blocked = false
            do { try session.start() } catch { blocked = true }
            precondition(blocked, "An older ON may still overwrite a new OFF")
            restoreBlocked = false
            do { try session.restore() } catch { restoreBlocked = true }
            precondition(restoreBlocked && session.recoveryNeeded,
                         "A retry must retain ownership of the slow restorer")
            spin(1.2)
            try session.restore(); idle(); precondition(events.isEmpty)
        } else if mode == "owner-death" {
            // A separate child must not inherit the guardian's lease writer.
            let unrelated = Process(); unrelated.executableURL = URL(fileURLWithPath: "/bin/sleep")
            unrelated.arguments = ["3"]; try unrelated.run()
            print("OWNER_READY"); fflush(stdout)
            spin(30)
        } else {
            spin(mode == "normal" ? 2.3 : 0.15)
            try session.restore(); idle(); precondition(events.isEmpty)
            if mode == "restart" {
                // Explicit restore waits for the old process to exit, so a
                // replacement is safe immediately on successful return.
                try session.start(); spin(0.4)
                precondition(session.isActive && events.isEmpty)
                try session.restore(); idle()
            }
        }
    }
    print("PASS")
} catch {
    fputs("Unexpected controller error: \(error)\n", stderr)
    exit(1)
}
'''


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS Swift tools required')
class PanelSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='panel-controller-test-')
        folder = Path(cls.temporary.name)
        main = folder / 'main.swift'
        main.write_text(DRIVER)
        cls.executable = folder / 'controller'
        build = subprocess.run(['swiftc', '-swift-version', '5', '-module-cache-path', str(folder / 'cache'),
                                str(ROOT / 'Sources/PanelPowerSession.swift'), str(ROOT / 'Sources/UpdatePolicy.swift'), str(main), '-o', str(cls.executable)],
                               capture_output=True, text=True, timeout=120)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.temporary_case = tempfile.TemporaryDirectory(prefix='panel-controller-case-')
        self.addCleanup(self.temporary_case.cleanup)
        folder = Path(self.temporary_case.name)
        self.log = folder / 'events'
        self.helper = folder / 'fake-helper'
        self.helper.write_text('#!' + sys.executable + '\n' + FAKE)
        self.helper.chmod(0o700)
        self.environment = dict(os.environ, PANEL_TEST_LOG=str(self.log), PANEL_TEST_RECOVER=str(folder / 'recover'))

    def events(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def run_mode(self, mode):
        result = subprocess.run([str(self.executable), str(self.helper), mode],
                                env=dict(self.environment, PANEL_TEST_MODE=mode), capture_output=True, text=True, timeout=12)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PASS', result.stdout)
        return self.events()

    def test_normal_lease_and_explicit_restore(self):
        events = self.run_mode('normal')
        self.assertEqual(events.count('OFF'), 1)
        self.assertEqual(events.count('ON'), 1)
        self.assertIn('HEARTBEAT', events)
        self.assertNotIn('FALLBACK', events)

    def test_check_only_reads_identity_without_starting_session(self):
        self.assertEqual(self.run_mode('readonly'), ['CHECK'])

    def test_no_external_permission_must_be_explicit_for_each_call(self):
        events = self.run_mode('no-external')
        self.assertEqual([event for event in events if event.startswith('ARGS ')], [
            'ARGS --check', 'ARGS --check', 'ARGS --check --allow-no-external',
            'ARGS --check --allow-no-external', 'ARGS --session 37 --allow-no-external',
            'ARGS --check',
        ])
        self.assertEqual(events.count('OFF'), 1)
        self.assertEqual(events.count('ON'), 1)

    def test_allowed_session_does_not_change_next_strict_session(self):
        events = self.run_mode('allow-routing')
        self.assertEqual([event for event in events if event.startswith('ARGS ')], [
            'ARGS --check', 'ARGS --check --allow-no-external',
            'ARGS --check --allow-no-external', 'ARGS --session 37 --allow-no-external',
            'ARGS --check', 'ARGS --session 37',
        ])
        self.assertEqual(events.count('OFF'), 2)
        self.assertEqual(events.count('ON'), 2)

    def test_allowed_session_recovery_never_receives_permission_flag(self):
        events = self.run_mode('allow-crash')
        self.assertEqual([event for event in events if event.startswith('ARGS ')], [
            'ARGS --check', 'ARGS --check --allow-no-external',
            'ARGS --check --allow-no-external', 'ARGS --session 37 --allow-no-external',
            'ARGS --restore 37', 'ARGS --check', 'ARGS --session 37',
        ])
        self.assertEqual(events.count('OFF'), 2)
        self.assertEqual(events.count('FALLBACK'), 1)

    def test_disconnect_completion_cannot_end_new_session(self):
        events = self.run_mode('disconnect')
        self.assertEqual(events.count('OFF'), 2)
        self.assertEqual(events.count('ON'), 2)
        self.assertNotIn('FALLBACK', events)

    def test_fragmented_frames(self):
        self.assertEqual(self.run_mode('fragment').count('ON'), 1)

    def test_invalid_check_and_missing_ready_never_request_power(self):
        for mode in ('bad-check', 'no-ready'):
            with self.subTest(mode=mode):
                self.log.unlink(missing_ok=True)
                events = self.run_mode(mode)
                self.assertNotIn('OFF', events)
                self.assertNotIn('FALLBACK', events)

    def test_coalesced_restore_and_missing_off_ack_are_recovered(self):
        for mode in ('coalesced', 'no-off-ack'):
            with self.subTest(mode=mode):
                self.log.unlink(missing_ok=True)
                events = self.run_mode(mode)
                self.assertEqual(events.count('ON'), 1)
                self.assertNotIn('HEARTBEAT', events)

    def test_unexpected_guardian_exit_uses_on_only_fallback_and_reports(self):
        events = self.run_mode('crash')
        self.assertEqual(events.count('OFF'), 1)
        self.assertEqual(events.count('FALLBACK'), 1)
        self.assertEqual(events.count('ON'), 1)

    def test_failed_restore_retains_identity_for_retry(self):
        events = self.run_mode('restore-fail')
        self.assertEqual(events.count('OFF'), 1)
        self.assertEqual(events.count('FALLBACK'), 5)
        self.assertEqual(events.count('ON'), 1)

    def test_main_thread_stall_allows_independent_lease_expiry(self):
        events = self.run_mode('lease')
        self.assertEqual(events.count('ON'), 1)
        self.assertNotIn('HEARTBEAT', events)

    def test_old_session_cannot_end_replacement(self):
        events = self.run_mode('restart')
        self.assertEqual(events.count('OFF'), 2)
        self.assertEqual(events.count('ON'), 2)

    def test_slow_old_restorer_blocks_normal_quit_and_new_off_after_fallback(self):
        events = self.run_mode('late-restorer')
        self.assertEqual(events.count('OFF'), 1)
        self.assertEqual(events.count('FALLBACK'), 1)
        self.assertEqual(events.count('ON'), 2)

    def test_parent_death_delivers_eof_despite_other_child(self):
        process = subprocess.Popen([str(self.executable), str(self.helper), 'owner-death'],
                                   env=dict(self.environment, PANEL_TEST_MODE='owner-death'),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            import select
            self.assertTrue(select.select([process.stdout], [], [], 4)[0])
            self.assertEqual(process.stdout.readline().strip(), 'OWNER_READY')
            process.send_signal(signal.SIGKILL)
            process.wait(timeout=3)
            deadline = time.monotonic() + 1.5
            while 'ON' not in self.events() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertIn('ON', self.events())
        finally:
            if process.poll() is None:
                process.kill(); process.wait()
            process.stdout.close(); process.stderr.close()


if __name__ == '__main__':
    unittest.main()
