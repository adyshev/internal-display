"""Synthetic login-item and OS-upgrade routing; never register real login items."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
import Foundation

let target = URL(fileURLWithPath: "/Applications/Internal Display.app")
let unrelated = URL(fileURLWithPath: "/Applications/Unrelated.app")
let appID = "test.internal-display"
final class FakeStore: LegacyLoginStore {
    var values: [LegacyLoginEntry] = []
    var reads = 0
    var failReadAt: Int?
    var insertCount = 0
    var removals: [UInt32] = []
    var ignoreInsert = false
    var ignoreRemove = false
    var concurrentEntry = false
    func entries() throws -> [LegacyLoginEntry] {
        reads += 1
        if reads == failReadAt { throw LoginRegistrationError.unavailable }
        return values
    }
    func insert(_ url: URL) throws -> UInt32 {
        insertCount += 1
        if !ignoreInsert { values.append(LegacyLoginEntry(id: 100, url: url, applicationIdentifier: appID)) }
        if concurrentEntry { values.append(LegacyLoginEntry(id: 101, url: url, applicationIdentifier: appID)) }
        return 100
    }
    func remove(_ id: UInt32, matching url: URL) throws {
        removals.append(id)
        if ignoreRemove { return }
        values.removeAll { $0.id == id && $0.url.standardizedFileURL.resolvingSymlinksInPath() == url.standardizedFileURL.resolvingSymlinksInPath() }
    }
}
func rejected(_ operation: () throws -> Void) {
    do { try operation(); fatalError("Unexpected success") } catch { }
}
let store = FakeStore()
let item = LegacyLoginRegistration(bundleURL: target, applicationIdentifier: appID, store: store)
var marker = false
var modernStatus: LoginRegistration.Status = .notRegistered
var modernChanges: [Bool] = []
var failModern = false
var failMarker = false
var legacyCalls = 0
func registration(modern: Bool) -> LoginRegistration {
    LoginRegistration(modern: modern, legacy: { legacyCalls += 1; return item },
        modernStatus: { modernStatus }, setModern: { enabled in
            if failModern { throw LoginRegistrationError.unavailable }
            modernChanges.append(enabled)
            modernStatus = enabled ? .enabled : .notRegistered
        }, legacyWasUsed: { marker }, recordLegacyUse: {
            if failMarker { throw LoginRegistrationError.verification }
            marker = $0
        })
}
let scenario = CommandLine.arguments[1]
switch scenario {
case "enable-disable":
    store.values = [LegacyLoginEntry(id: 1, url: unrelated)]
    let initiallyEnabled = try item.isEnabled(); precondition(!initiallyEnabled)
    try item.setEnabled(true)
    let confirmedEnabled = try item.isEnabled(); precondition(confirmedEnabled)
    try item.setEnabled(true)
    precondition(store.insertCount == 1)
    try item.setEnabled(false)
    precondition(store.values.count == 1 && store.values[0].url == unrelated)
case "duplicates":
    store.values = [LegacyLoginEntry(id: 1, url: target), LegacyLoginEntry(id: 2, url: unrelated), LegacyLoginEntry(id: 3, url: target)]
    try item.setEnabled(true)
    precondition(store.insertCount == 0 && store.removals == [3])
    try item.setEnabled(false)
    precondition(store.values.count == 1 && store.values[0].id == 2)
case "canonical-path":
    store.values = [LegacyLoginEntry(id: 1, url: URL(fileURLWithPath: "/Applications/../Applications/Internal Display.app"))]
    let confirmedEnabled = try item.isEnabled(); precondition(confirmedEnabled)
    try item.setEnabled(true)
    precondition(store.insertCount == 0)
case "different-copy":
    store.values = [LegacyLoginEntry(id: 1, url: unrelated, applicationIdentifier: appID)]
    precondition(registration(modern: false).status == .unavailable)
    rejected { try item.setEnabled(true) }
    rejected { try item.setEnabled(false) }
    precondition(store.insertCount == 0 && store.removals.isEmpty && store.values.count == 1)
case "read-failure":
    store.failReadAt = 1
    rejected { try item.setEnabled(true) }
    precondition(store.insertCount == 0 && store.removals.isEmpty)
case "readback-rollback":
    store.values = [LegacyLoginEntry(id: 1, url: unrelated)]
    store.failReadAt = 2
    rejected { try item.setEnabled(true) }
    precondition(store.removals == [100] && store.values.count == 1 && store.values[0].id == 1)
case "insert-not-confirmed":
    store.ignoreInsert = true
    rejected { try item.setEnabled(true) }
    precondition(store.removals == [100] && store.values.isEmpty)
case "concurrent-insert":
    store.concurrentEntry = true
    rejected { try item.setEnabled(true) }
    precondition(store.removals == [100] && store.values.map(\.id) == [101])
case "remove-not-confirmed":
    store.values = [LegacyLoginEntry(id: 1, url: target), LegacyLoginEntry(id: 2, url: unrelated)]
    store.ignoreRemove = true
    rejected { try item.setEnabled(false) }
    precondition(store.removals == [1] && store.values.count == 2)
case "legacy-state":
    let route = registration(modern: false)
    precondition(route.status == .notRegistered)
    try route.setEnabled(true)
    precondition(marker && route.status == .enabled && modernChanges.isEmpty)
    store.values.removeAll() // User removal in System Preferences wins over marker.
    precondition(route.status == .notRegistered)
case "failed-change-retains-safe-marker":
    store.failReadAt = 1
    rejected { try registration(modern: false).setEnabled(true) }
    precondition(marker && modernChanges.isEmpty)
case "marker-failure-precedes-registration":
    failMarker = true
    rejected { try registration(modern: false).setEnabled(true) }
    precondition(!marker && store.reads == 0 && store.insertCount == 0 && store.removals.isEmpty)
case "marker-failure-blocks-automation-opt-in":
    store.values = [LegacyLoginEntry(id: 1, url: target)]
    failMarker = true
    rejected { try registration(modern: false).recordAutomationOptIn() }
    precondition(!marker && store.insertCount == 0 && store.removals.isEmpty)
case "modern-unchanged":
    let route = registration(modern: true)
    precondition(route.status == .notRegistered)
    try route.setEnabled(true)
    precondition(route.status == .enabled && legacyCalls == 0)
    try route.setEnabled(false)
    precondition(modernChanges == [true, false] && legacyCalls == 0 && !marker)
case "explicit-upgrade":
    marker = true
    store.values = [LegacyLoginEntry(id: 1, url: target)]
    let route = registration(modern: true)
    precondition(route.status == .enabled && route.retainedLegacyRegistration)
    try route.setEnabled(true)
    precondition(modernChanges.isEmpty && marker && store.removals.isEmpty)
    try route.setEnabled(false)
    precondition(!marker && store.values.isEmpty && modernChanges.isEmpty)
    try route.setEnabled(true)
    precondition(modernChanges == [true] && route.status == .enabled)
case "upgrade-both-registered":
    marker = true
    modernStatus = .enabled
    store.values = [LegacyLoginEntry(id: 1, url: target)]
    try registration(modern: true).setEnabled(false)
    precondition(!marker && store.values.isEmpty && modernChanges == [false])
case "upgrade-unknown":
    marker = true
    let route = registration(modern: true)
    store.failReadAt = 1
    precondition(route.status == .unavailable)
    store.failReadAt = 2
    rejected { try route.setEnabled(true) }
    precondition(marker && modernChanges.isEmpty && store.insertCount == 0)
case "upgrade-modern-failure":
    marker = true
    modernStatus = .enabled
    failModern = true
    store.values = [LegacyLoginEntry(id: 1, url: target)]
    rejected { try registration(modern: true).setEnabled(false) }
    precondition(marker && modernChanges.isEmpty && modernStatus == .enabled)
case "manual-item-automation-opt-in":
    store.values = [LegacyLoginEntry(id: 1, url: target)]
    try registration(modern: false).recordAutomationOptIn()
    precondition(marker && store.insertCount == 0 && store.removals.isEmpty)
    marker = false
    try registration(modern: true).recordAutomationOptIn()
    precondition(!marker)
default: fatalError("Unknown synthetic scenario")
}
'''


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("swiftc"), "macOS SDK required")
class LoginSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temporary.name)
        (cls.directory / "main.swift").write_text(HARNESS)
        cls.executable = cls.directory / "login-tests"
        result = subprocess.run([
            "swiftc", "-swift-version", "5", "-module-cache-path", str(cls.directory / "cache"),
            str(ROOT / "Sources/LoginSupport.swift"), str(cls.directory / "main.swift"),
            "-o", str(cls.executable),
        ], capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise AssertionError(result.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def test_synthetic_login_operations_and_upgrade_routing(self):
        for scenario in [
            "enable-disable", "duplicates", "canonical-path", "different-copy", "read-failure",
            "readback-rollback", "insert-not-confirmed", "concurrent-insert", "remove-not-confirmed",
            "legacy-state", "failed-change-retains-safe-marker", "marker-failure-precedes-registration",
            "marker-failure-blocks-automation-opt-in", "modern-unchanged", "explicit-upgrade",
            "upgrade-both-registered", "upgrade-unknown", "upgrade-modern-failure", "manual-item-automation-opt-in",
        ]:
            with self.subTest(scenario=scenario):
                result = subprocess.run([str(self.executable), scenario], capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
