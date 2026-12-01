"""Exercise AppDelegate's keyboard ownership with fake executables, never hardware."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAKE_HELPER = r'''
import os, sys, time
mode = os.environ['APP_KEYBOARD_MODE']
log_path = os.environ['APP_KEYBOARD_LOG']
def log(event):
    with open(log_path, 'a') as stream:
        stream.write(event + '\n')
def emit(data):
    try:
        os.write(1, data)
    except BrokenPipeError:
        pass  # The real helper also ignores SIGPIPE during restoration.
if len(sys.argv) == 4 and sys.argv[1] == '--restore':
    log('fallback ' + ' '.join(sys.argv[2:]))
    counter_path = os.environ['APP_KEYBOARD_COUNTER']
    try:
        with open(counter_path) as stream: count = int(stream.read())
    except FileNotFoundError:
        count = 0
    count += 1
    with open(counter_path, 'w') as stream: stream.write(str(count))
    if mode == 'slow-fallback' and count == 1:
        time.sleep(2.5)
    emit(b'RESTORED 1\n')
    log('fallback-ended ' + str(count))
    sys.exit(0)
if sys.argv[1:] != ['--managed']:
    log('invalid arguments ' + repr(sys.argv[1:]))
    sys.exit(2)
log('prepared')
if mode in ('unavailable', 'unknown-code', 'no-response'):
    if mode == 'unavailable': emit(b'UNAVAILABLE hardware_read\n')
    if mode == 'unknown-code': emit(b'UNAVAILABLE PRIVATE-CANARY\n')
    sys.exit(2)
if mode == 'invalid-ready':
    emit(b'READY invalid 0.625\n')
else:
    for part in (b'RE', b'ADY 00037 ', b'0.625\n'):
        emit(part)
        time.sleep(0.01)
command = os.read(0, 1)
if command != b'0':
    log('prepared-eof')
    sys.exit(0)
log('zero')
if mode in ('failed-helper', 'slow-fallback'):
    log('helper-failed')
    sys.exit(3)
while os.read(0, 64): pass
log('restored-original')
emit(b'RESTORED 1\n')
'''

HARNESS = r'''

// Do not create NSApplication, a status item, or a run loop. Queued AppDelegate
// termination callbacks never execute here; only these synchronous methods do.
let suite = "synthetic-app-keyboard-" + UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
let app = AppDelegate(defaults: defaults)
let scenario = CommandLine.arguments[1]
if scenario == "smoke" {
    print("PASS smoke")
    exit(0)
}
func expectFailure(_ operation: () throws -> Void) {
    var failed = false
    do { try operation() } catch { failed = true }
    precondition(failed, "Expected controlled failure")
}
if scenario == "bug-link" {
    var opened: [URL] = []
    app.openBugURL = { url in opened.append(url); return false }
    app.keyboardRecoveryNeeded = true
    app.changing = true
    app.startupDeadline = Date(timeIntervalSince1970: 123)
    app.reportBug()
    precondition(opened.map(\.absoluteString) == ["https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml"])
    app.openBugURL = { url in opened.append(url); return true }
    app.reportBug()
    precondition(opened.count == 2 && opened[0] == opened[1])
    precondition(app.keyboardRecoveryNeeded && app.changing)
    precondition(app.startupDeadline == Date(timeIntervalSince1970: 123))
    precondition(app.keyboardOriginal == nil && app.keyboardProcess == nil && app.keyboardInput == nil)
} else if scenario == "retired-retry" {
    defaults.set(true, forKey: "turnOffAtLogin")
    defaults.set(Data([1, 2, 3]), forKey: "shortcut")
    defaults.set(42, forKey: "unrelated-setting")
    // A valid recent schema-1 retry was accepted by the former client.
    let payload = """
    {"id":"00000000-0000-0000-0000-000000000001","created":\(Date().timeIntervalSinceReferenceDate),"report":{"schema":1,"category":"keyboard","action":"unknown","internal_returned":"unknown","external_visible":"unknown","keyboard_returned":"unknown"}}
    """
    defaults.set(Data(payload.utf8), forKey: "pendingManualBugReport")
    app.startupDisplayProbe = { .available }
    app.applicationWillFinishLaunching(Notification(name: Notification.Name("synthetic-startup")))
    precondition(defaults.object(forKey: "pendingManualBugReport") == nil, "Retired retry payload survived startup")
    precondition(defaults.bool(forKey: "turnOffAtLogin"))
    precondition(defaults.data(forKey: "shortcut") == Data([1, 2, 3]))
    precondition(defaults.integer(forKey: "unrelated-setting") == 42)
    defaults.set(Data([0xff, 0]), forKey: "pendingManualBugReport")
    app.applicationWillFinishLaunching(Notification(name: Notification.Name("synthetic-startup")))
    precondition(defaults.object(forKey: "pendingManualBugReport") == nil)
    precondition(app.keyboardOriginal == nil && app.keyboardProcess == nil && app.keyboardInput == nil)
} else if ["unavailable", "unknown-code", "no-response"].contains(scenario) {
    do {
        try app.prepareKeyboard()
        preconditionFailure("Expected preparation rejection")
    } catch {
        precondition(!String(describing: error).contains("PRIVATE-CANARY"))
        let expectedMessage = scenario == "unavailable"
            ? "This macOS version does not expose the required keyboard backlight controls. No display changes were made."
            : scenario == "no-response"
            ? "The keyboard backlight helper did not respond. No display changes were made."
            : "The keyboard backlight helper returned an invalid response. No display changes were made."
        precondition(error.localizedDescription == expectedMessage)
    }
    let expected: KeyboardPreparation = scenario == "unavailable" ? .hardwareRead : scenario == "no-response" ? .noResponse : .invalidResponse
    precondition(app.keyboardPreparation == expected)
    precondition(app.keyboardOriginal == nil && app.keyboardProcess == nil && app.keyboardInput == nil)
} else if scenario == "invalid-ready" {
    expectFailure { try app.prepareKeyboard() }
    precondition(app.keyboardOriginal == nil && app.keyboardProcess == nil)
    precondition(app.keyboardInput == nil && !app.keyboardRecoveryNeeded)
} else {
    try app.prepareKeyboard()
    precondition(app.keyboardPreparation == .ready)
    precondition(app.keyboardOriginal?.identifier == "37")
    precondition(app.keyboardOriginal?.brightness == "0.625")
    precondition(app.keyboardProcess?.isRunning == true)
    try app.darkenKeyboard()
    if scenario == "slow-fallback" {
        expectFailure { try app.restoreKeyboard() }
        precondition(app.keyboardRecoveryNeeded)
        precondition(app.keyboardOriginal?.identifier == "37")
        precondition(app.keyboardRecoveries.count == 1 && app.keyboardRecoveries[0].isRunning)
        expectFailure { try app.prepareKeyboard() }
        expectFailure { try app.restoreKeyboard() }
        precondition(app.keyboardRecoveries.count == 1)
        let deadline = ProcessInfo.processInfo.systemUptime + 4
        while app.keyboardRecoveries.contains(where: { $0.isRunning }) &&
              ProcessInfo.processInfo.systemUptime < deadline { usleep(10_000) }
        precondition(!app.keyboardRecoveries.contains(where: { $0.isRunning }))
    }
    try app.restoreKeyboard()
    precondition(app.keyboardOriginal == nil && app.keyboardProcess == nil)
    precondition(app.keyboardInput == nil && app.keyboardRecoveries.isEmpty)
    precondition(!app.keyboardRecoveryNeeded)
    if scenario == "slow-fallback" {
        // A completed retry can release ownership and allow a fresh preparation.
        // EOF before its first 0 must still make no fake brightness change.
        try app.prepareKeyboard()
        try app.restoreKeyboard()
    }
}
print("PASS \(scenario)")
'''


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS Swift tools required')
class AppKeyboardIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='app-keyboard-fake-')
        cls.folder = Path(cls.temporary.name)
        cls.executable = cls.folder / 'app-keyboard-check'
        source = (ROOT / 'Sources/main.swift').read_text()
        boundary = '\nif CommandLine.arguments.contains("--check") {'
        if source.count(boundary) != 1:
            cls.temporary.cleanup()
            raise AssertionError('Cannot isolate AppDelegate from the app entrypoint')
        main = cls.folder / 'main.swift'
        main.write_text(source.split(boundary)[0] + HARNESS)
        helper = cls.folder / 'KeyboardBacklight'
        helper.write_text('#!' + sys.executable + '\n' + FAKE_HELPER)
        helper.chmod(0o700)
        build = subprocess.run([
            'swiftc', '-swift-version', '5', '-module-cache-path', str(cls.folder / 'cache'),
            '-framework', 'AppKit', '-framework', 'Carbon', '-framework', 'ServiceManagement',
            str(ROOT / 'Sources/DisplayControl.swift'), str(ROOT / 'Sources/PanelPowerSession.swift'),
            str(ROOT / 'Sources/Preferences.swift'), str(ROOT / 'Sources/WarningPanel.swift'), *[str(ROOT / ('Sources/' + name + '.swift')) for name in ('LoginSupport', 'UpdatePolicy', 'BetaUpdater', 'ServiceURL', 'KeyboardPreparation', 'BugReporting', 'DisplayStatistics', 'StatisticsWindow')], str(main), '-o', str(cls.executable)
        ], capture_output=True, text=True, timeout=120)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)
        smoke = subprocess.run([str(cls.executable), 'smoke'], capture_output=True, text=True, timeout=10)
        if smoke.returncode:
            cls.temporary.cleanup()
            if any(message in smoke.stderr.lower() for message in (
                    'cannot connect to window server', 'failed to connect to windowserver')):
                raise unittest.SkipTest('AppKit image initialization requires a display in this environment')
            raise AssertionError(smoke.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def run_scenario(self, mode):
        with tempfile.TemporaryDirectory(prefix='app-keyboard-events-') as directory:
            log = Path(directory) / 'events'
            counter = Path(directory) / 'fallback-count'
            environment = dict(os.environ, APP_KEYBOARD_MODE=mode, APP_KEYBOARD_LOG=str(log),
                               APP_KEYBOARD_COUNTER=str(counter))
            result = subprocess.run([str(self.executable), mode], env=environment,
                                    capture_output=True, text=True, timeout=12)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('PASS ' + mode, result.stdout)
            # Invalid preparation closes a pipe without retaining the fake child;
            # allow its harmless EOF log to finish before removing the fixture.
            if mode == 'invalid-ready':
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline:
                    if log.exists() and 'prepared-eof' in log.read_text():
                        break
                    time.sleep(0.01)
            return log.read_text().splitlines()

    def test_bug_action_opens_only_static_form_without_altering_recovery(self):
        result = subprocess.run([str(self.executable), 'bug-link'], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS bug-link', result.stdout)

    def test_startup_purges_retired_retry_without_changing_other_settings(self):
        result = subprocess.run([str(self.executable), 'retired-retry'], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS retired-retry', result.stdout)

    def test_fragmented_ready_captures_and_restores_original(self):
        self.assertEqual(self.run_scenario('normal'), ['prepared', 'zero', 'restored-original'])

    def test_preparation_reasons_are_catalogued_without_writes(self):
        for mode in ('unavailable', 'unknown-code', 'no-response'):
            with self.subTest(mode=mode):
                self.assertEqual(self.run_scenario(mode), ['prepared'])

    def test_invalid_ready_closes_preparation_without_zero(self):
        self.assertEqual(self.run_scenario('invalid-ready'), ['prepared', 'prepared-eof'])

    def test_failed_helper_uses_exact_captured_identity_and_value(self):
        self.assertEqual(self.run_scenario('failed-helper'),
                         ['prepared', 'zero', 'helper-failed', 'fallback 37 0.625', 'fallback-ended 1'])

    def test_timed_out_restorer_blocks_new_off_until_exit_and_retry(self):
        self.assertEqual(self.run_scenario('slow-fallback'),
                         ['prepared', 'zero', 'helper-failed', 'fallback 37 0.625', 'fallback-ended 1',
                          'fallback 37 0.625', 'fallback-ended 2', 'prepared', 'prepared-eof'])


if __name__ == '__main__':
    unittest.main()
