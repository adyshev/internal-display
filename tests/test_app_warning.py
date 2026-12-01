"""Exercise actual AppDelegate authorization with isolated defaults, never hardware."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''

struct WarningTestFailure: Error, CustomStringConvertible {
    let description: String
}
func expect(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw WarningTestFailure(description: message) }
}
func runWarningScenario() throws {
    let scenario = CommandLine.arguments[1]
    let suite = ProcessInfo.processInfo.environment["APP_WARNING_SUITE"]!
    guard suite.hasPrefix("local.internaldisplay.test.warning.") else {
        throw WarningTestFailure(description: "Refusing a non-test defaults domain")
    }
    let defaults = UserDefaults(suiteName: suite)!
    defaults.removePersistentDomain(forName: suite)
    defer {
        defaults.removePersistentDomain(forName: suite)
        defaults.synchronize()
    }
    if scenario == "cleanup" { return }
    defaults.set("untouched", forKey: "unrelated-test-setting")

    // No NSApplication, displays, helpers, status item, real registration, or
    // run loop. The fake pointer is only checked for identity/nil and is never
    // passed to RegisterEventHotKey or UnregisterEventHotKey.
    let app = AppDelegate(defaults: defaults)
    app.hotKey = OpaquePointer(bitPattern: 1)
    defer { app.hotKey = nil; app.keyMonitor = nil }
    let custom = Shortcut(key: UInt32(kVK_ANSI_J), modifiers: UInt32(optionKey | cmdKey), label: "J")
    func snapshot() -> NSDictionary {
        NSDictionary(dictionary: defaults.persistentDomain(forName: suite) ?? [:])
    }
    func expectRejected(_ operation: () throws -> Bool?) throws {
        var rejected = false
        do { _ = try operation() } catch { rejected = true }
        try expect(rejected, "Authorization should throw before consent or mutation")
    }
    var prompts = 0
    let original = snapshot()

    switch scenario {
    case "startup-availability":
        for (portable, count, expected): (Bool, Int?, StartupDisplayAvailability) in [
            (false, 0, .notPortable), // Mac mini / Studio / Pro
            (false, 1, .notPortable), // iMac, despite a built-in display
            (true, 0, .missingDisplay), // closed lid / unavailable panel
            (true, nil, .cannotVerify), (true, 2, .cannotVerify),
            (true, 1, .available) // no external monitor is required
        ] {
            try expect(StartupDisplayAvailability.assess(portable: portable, builtInCount: count) == expected, "Availability decision")
            if expected != .available {
                app.startupDisplayProbe = { expected }
                app.applicationWillFinishLaunching(Notification(name: NSApplication.willFinishLaunchingNotification))
                try expect(app.startupDisplayAvailability == expected, "Rejected before startup")
                try expect(app.panelSession == nil && app.displays == nil && app.status == nil && app.monitor == nil, "No startup services")
                try expect(app.applicationShouldTerminate(NSApplication.shared) == .terminateNow, "Rejected startup exits without recovery")
                try expect(snapshot().isEqual(original), "Rejected startup preserves preferences")
                try expect(!expected.message.isEmpty, "Polite explanatory notice")
            }
        }
    case "settings-layout":
        let application = NSApplication.shared
        application.setActivationPolicy(.prohibited)
        app.createSettingsWindow()
        app.updateSettings()
        try expect(app.settingsWindow != nil && app.updateHint.superview != nil, "Settings construction failed")
        try expect(app.panelSession == nil && app.monitor == nil, "Settings started services")
        try expect(snapshot().isEqual(original), "Settings changed preferences")
        try expect(!app.updateChecksButton.isEnabled, "Disconnected updater must stay gated")
        let window = app.settingsWindow!
        let content = window.contentView!
        let stack = app.settingsStack!
        let top = window.frame.maxY
        let compactHeight = content.bounds.height
        try expect(abs(stack.frame.minY - 24) < 1, "Settings has excess bottom space")
        app.updateHint.stringValue = String(repeating: "A longer update status needs room to wrap. ", count: 12)
        app.fitSettingsContent()
        try expect(content.bounds.height > compactHeight, "Wrapped status was clipped")
        try expect(abs(stack.frame.minY - 24) < 1, "Long status bottom spacing")
        try expect(abs(window.frame.maxY - top) < 1, "Resizing moved the top edge")
        app.updateSettings()
        try expect(abs(content.bounds.height - compactHeight) < 1, "Settings did not shrink again")
        try expect(app.feedbackButton.state == .on, "Feedback must default on")
        app.feedbackButton.state = .on
        app.changeFeedback()
        try expect(defaults.bool(forKey: "showStatusFeedback"), "Feedback choice was not persisted")
        app.feedbackButton.state = .off
        app.changeFeedback()
        try expect(app.statusFeedback.panel == nil, "Disabled feedback retained a panel")
        app.updateSettings()
        try expect(app.feedbackButton.state == .off && !AppDelegate(defaults: defaults).statusFeedbackEnabled, "Explicit opt-out was overridden")
        app.settingsWindow?.close()
        app.updateSettings()
    case "smoke": break
    case "startup-not-ready":
        app.loginLaunch = true
        defaults.set(true, forKey: "turnOffAtLogin")
        try expectRejected { try app.turnOff(manual: false); return true }
        try expect(!app.launchReady, "A new process must start unready")
        try expect(app.panelSession == nil && app.keyboardProcess == nil, "Startup created hardware helpers")
    case "shutdown-latches-off":
        app.launchReady = true
        app.startupDeadline = Date().addingTimeInterval(30)
        app.systemWillPowerOff()
        try expect(app.shuttingDown && !app.launchReady && app.startupDeadline == nil, "Shutdown did not cancel startup")
        try expectRejected { try app.turnOff(); return true }
        try expectRejected { try app.turnOff(manual: false); return true }
        try expect(snapshot() == original, "Shutdown persisted session state")
    case "termination-veto-cancels-startup":
        let application = NSApplication.shared
        application.setActivationPolicy(.prohibited)
        app.startupDeadline = Date().addingTimeInterval(30)
        app.keyboardRecoveryNeeded = true
        app.betaUpdater.gate.enqueue {}
        let reply = app.applicationShouldTerminate(application)
        try expect(reply == .terminateCancel && app.startupDeadline == nil, "Termination veto left startup armed")
    case "update-termination":
        // Creates only NSApplication, never AppDelegate launch, windows or helpers.
        app.betaUpdater.gate.enqueue {}
        app.changing = true
        try expect(app.applicationShouldTerminate(NSApplication.shared) == .terminateCancel,
                   "On-quit updater must not bypass the final safety gate")
        app.changing = false
        app.keyboardRecoveryNeeded = true
        try expect(!app.updateSafety.safe, "Recovery must defer installation")
        app.keyboardRecoveryNeeded = false
        app.betaUpdater.gate.failed()
        app.betaUpdater.gate.enqueue {}
        app.betaUpdater.gate.advance(UpdateSafety()) { true }
        try expectRejected { try app.turnOff(); return true }
        try expect(app.startupDeadline == nil, "Updater must not create a startup OFF request")
    case "default-message":
        try expect(app.noExternalWarning.isEnabled, "Warning must default to enabled")
        try expect(defaults.object(forKey: NoExternalWarning.preferenceKey) == nil,
                   "Reading the default must not write a preference")
        app.shortcut = custom
        let message = NoExternalWarning.message(shortcut: app.shortcut)
        try expect(message.contains(custom.description), "Warning must show the configured shortcut")
        try expect(!message.contains(Shortcut.standard.description), "Warning must not show a stale default shortcut")
        try expect(snapshot() == original, "Read-only warning setup changed preferences")
    case "cancel-checked":
        let result = try app.authorizeTurnOff(manual: true, externalAvailable: false) {
            prompts += 1; return (false, true)
        }
        try expect(result == nil && prompts == 1, "Cancel must end this attempt")
        try expect(snapshot() == original, "Cancel with suppression checked changed preferences")
    case "accept-unchecked":
        for _ in 0..<2 {
            let result = try app.authorizeTurnOff(manual: true, externalAvailable: false) {
                prompts += 1; return (true, false)
            }
            try expect(result == true, "Accepted manual attempt should allow no external")
        }
        try expect(prompts == 2 && app.noExternalWarning.isEnabled, "Unchecked acceptance must prompt next time")
        try expect(snapshot() == original, "Unchecked acceptance changed preferences")
    case "accept-checked":
        let accepted = try app.authorizeTurnOff(manual: true, externalAvailable: false) {
            prompts += 1; return (true, true)
        }
        try expect(accepted == true && !app.noExternalWarning.isEnabled, "Accepted suppression must persist")
        try expect(defaults.object(forKey: NoExternalWarning.preferenceKey) != nil,
                   "Suppression must be stored in the test defaults suite")
        let saved = snapshot()
        let next = AppDelegate(defaults: defaults)
        next.hotKey = OpaquePointer(bitPattern: 1)
        defer { next.hotKey = nil }
        let result = try next.authorizeTurnOff(manual: true, externalAvailable: false) {
            prompts += 1; return (false, false)
        }
        try expect(result == true && prompts == 1, "Saved suppression should skip only the prompt")
        try expect(snapshot() == saved, "A suppressed prompt rewrote preferences")
    case "reenable":
        app.noExternalWarning.isEnabled = false
        app.noExternalWarning.isEnabled = true
        let enabled = snapshot()
        let result = try app.authorizeTurnOff(manual: true, externalAvailable: false) {
            prompts += 1; return (true, false)
        }
        try expect(result == true && prompts == 1 && app.noExternalWarning.isEnabled,
                   "Re-enabling the preference must restore the prompt")
        try expect(snapshot() == enabled, "Unchecked acceptance modified the enabled preference")
    case "missing-hotkey", "startup":
        for warningEnabled in [false, true] {
            app.noExternalWarning.isEnabled = warningEnabled
            app.hotKey = scenario == "missing-hotkey" ? nil : OpaquePointer(bitPattern: 1)
            let before = snapshot()
            try expectRejected {
                try app.authorizeTurnOff(manual: scenario != "startup", externalAvailable: false) {
                    prompts += 1; return (true, true)
                }
            }
            try expect(snapshot() == before, "Rejected authorization changed preferences")
        }
        try expect(prompts == 0, "Startup or missing recovery shortcut must refuse before prompting")
    case "stale-generation", "changed-shortcut", "removed-hotkey", "replaced-hotkey", "recording-during":
        var cancelled = false
        do {
            let result = try app.authorizeTurnOff(manual: true, externalAvailable: false) {
                prompts += 1
                switch scenario {
                case "stale-generation": app.actionGeneration &+= 1
                case "changed-shortcut": app.shortcut = custom
                case "removed-hotkey": app.hotKey = nil
                case "replaced-hotkey": app.hotKey = OpaquePointer(bitPattern: 2)
                default: app.keyMonitor = NSObject()
                }
                return (true, true)
            }
            cancelled = result == nil
        } catch { cancelled = true }
        try expect(cancelled && prompts == 1, "Stale recovery authorization must cancel or throw")
        try expect(snapshot() == original, "Invalidated consent wrote suppression preferences")
    case "recording-before":
        app.keyMonitor = NSObject()
        try expectRejected {
            try app.authorizeTurnOff(manual: true, externalAvailable: false) {
                prompts += 1; return (true, true)
            }
        }
        try expect(prompts == 0 && snapshot() == original, "Recording must refuse without side effects")
    case "external-present":
        app.hotKey = nil
        for warningEnabled in [false, true] {
            app.noExternalWarning.isEnabled = warningEnabled
            for manual in [false, true] {
                let before = snapshot()
                let result = try app.authorizeTurnOff(manual: manual, externalAvailable: true) {
                    prompts += 1; return (true, true)
                }
                try expect(result == false, "An existing external display must use strict mode")
                try expect(snapshot() == before, "Strict authorization changed preferences")
            }
        }
        try expect(prompts == 0, "Strict external mode must never show headless consent")
    default: throw WarningTestFailure(description: "Unknown test scenario")
    }
    try expect(defaults.string(forKey: "unrelated-test-setting") == "untouched",
               "Unrelated preference was modified")
}
do {
    try runWarningScenario()
    print("PASS \(CommandLine.arguments[1])")
} catch {
    fputs("Warning authorization regression: \(error)\n", stderr)
    exit(1)
}
'''


@unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'macOS Swift tools required')
class AppWarningAuthorization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix='app-warning-test-')
        folder = Path(cls.temporary.name)
        cls.executable = folder / 'app-warning-check'
        source = (ROOT / 'Sources/main.swift').read_text()
        boundary = '\nif CommandLine.arguments.contains("--check") {'
        if source.count(boundary) != 1:
            cls.temporary.cleanup()
            raise AssertionError('Cannot isolate AppDelegate from the app entrypoint')
        main = folder / 'main.swift'
        main.write_text(source.split(boundary)[0] + HARNESS)
        build = subprocess.run([
            'swiftc', '-swift-version', '5', '-module-cache-path', str(folder / 'cache'),
            '-framework', 'AppKit', '-framework', 'Carbon', '-framework', 'ServiceManagement',
            str(ROOT / 'Sources/DisplayControl.swift'), str(ROOT / 'Sources/PanelPowerSession.swift'),
            str(ROOT / 'Sources/Preferences.swift'), str(ROOT / 'Sources/WarningPanel.swift'), *[str(ROOT / ('Sources/' + name + '.swift')) for name in ('LoginSupport', 'UpdatePolicy', 'BetaUpdater', 'ServiceURL', 'KeyboardPreparation', 'BugReporting', 'DisplayStatistics', 'StatisticsWindow')], str(main), '-o', str(cls.executable)
        ], capture_output=True, text=True, timeout=120)
        if build.returncode:
            cls.temporary.cleanup()
            raise AssertionError(build.stderr)
        smoke = cls.invoke('smoke')
        if smoke.returncode:
            cls.temporary.cleanup()
            if any(message in smoke.stderr.lower() for message in (
                    'cannot connect to window server', 'failed to connect to windowserver')):
                raise unittest.SkipTest('AppKit image initialization requires a display in this environment')
            raise AssertionError(smoke.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @classmethod
    def invoke(cls, scenario):
        suite = 'local.internaldisplay.test.warning.' + str(uuid.uuid4())
        environment = dict(os.environ, APP_WARNING_SUITE=suite)
        try:
            return subprocess.run([str(cls.executable), scenario], env=environment,
                                  capture_output=True, text=True, timeout=10)
        finally:
            # Also clean up after an unexpected trap/timeout; never target the
            # application's real domain or the user's standard defaults.
            subprocess.run([str(cls.executable), 'cleanup'], env=environment,
                           capture_output=True, text=True, timeout=10, check=True)

    def run_scenario(self, scenario):
        result = self.invoke(scenario)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('PASS ' + scenario, result.stdout)

    def test_startup_availability_rejects_desktops_and_preserves_settings(self):
        self.run_scenario("startup-availability")

    def test_update_termination_and_new_off_are_gated(self):
        self.run_scenario('update-termination')

    def test_default_warning_uses_current_configured_shortcut(self):
        self.run_scenario('default-message')

    def test_cancel_does_not_save_checked_suppression(self):
        self.run_scenario('cancel-checked')

    def test_unchecked_acceptance_prompts_again(self):
        self.run_scenario('accept-unchecked')

    def test_checked_acceptance_persists_and_skips_next_prompt(self):
        self.run_scenario('accept-checked')

    def test_reenabled_preference_restores_prompt(self):
        self.run_scenario('reenable')

    def test_missing_hotkey_refuses_even_when_warning_suppressed(self):
        self.run_scenario('missing-hotkey')

    def test_settings_layout_constructs_without_services_or_preference_changes(self):
        self.run_scenario("settings-layout")

    def test_incomplete_startup_cannot_reach_hardware(self):
        self.run_scenario('startup-not-ready')

    def test_shutdown_blocks_manual_and_automatic_off_without_persisting_state(self):
        self.run_scenario('shutdown-latches-off')

    def test_cancelled_termination_cannot_resume_pending_login_off(self):
        self.run_scenario('termination-veto-cancels-startup')

    def test_startup_without_external_refuses_regardless_of_preference(self):
        self.run_scenario('startup')

    def test_stale_generation_cancels_without_preference_write(self):
        self.run_scenario('stale-generation')

    def test_shortcut_changed_during_confirmation_cancels(self):
        self.run_scenario('changed-shortcut')

    def test_hotkey_removed_during_confirmation_cancels(self):
        self.run_scenario('removed-hotkey')

    def test_hotkey_replaced_during_confirmation_cancels(self):
        self.run_scenario('replaced-hotkey')

    def test_shortcut_recording_refuses_before_and_during_confirmation(self):
        for scenario in ('recording-before', 'recording-during'):
            with self.subTest(scenario=scenario):
                self.run_scenario(scenario)

    def test_external_present_stays_strict_without_prompt_or_hotkey(self):
        self.run_scenario('external-present')


if __name__ == '__main__':
    unittest.main()
