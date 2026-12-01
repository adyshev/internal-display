"""Actual delegate gate in Rosetta mode, with no helper or display initialization."""
import subprocess
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class RosettaPreview(unittest.TestCase):
    def test_preview_cannot_dim_or_start_login_session(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            source = (ROOT/'Sources/main.swift').read_text().split('\nif CommandLine.arguments.contains("--check") {')[0]
            harness = r'''
let application = NSApplication.shared
application.setActivationPolicy(.prohibited)
let suite = "rosetta-preview-test-" + UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
let delegate = AppDelegate(defaults: defaults)
precondition(try delegate.automaticTurnOffAllowed() == false)
do {
    try delegate.turnOff()
    fatalError("UI preview must refuse dimming")
} catch {
    precondition(error.localizedDescription.contains("Rosetta UI preview"))
}
precondition(delegate.panelSession == nil)
precondition(delegate.keyboardProcess == nil)
precondition(delegate.holdingAwake == false)
'''
            # Swift precondition's autoclosure cannot throw.
            harness = harness.replace('precondition(try delegate.automaticTurnOffAllowed() == false)','let automatic = try delegate.automaticTurnOffAllowed()\nprecondition(!automatic)')
            main=folder/'main.swift'; main.write_text(source+harness)
            names=['LoginSupport', 'DisplayControl','PanelPowerSession','Preferences','WarningPanel','UpdatePolicy','BetaUpdater','ServiceURL','KeyboardPreparation','BugReporting','DisplayStatistics','StatisticsWindow']
            binary=folder/'preview'
            subprocess.run(['xcrun','swiftc','-D','ROSETTA_TESTING','-swift-version','5','-module-cache-path',str(folder/'cache'),'-framework','AppKit','-framework','Carbon','-framework','ServiceManagement',*[str(ROOT/'Sources'/f'{name}.swift') for name in names],str(main),'-o',str(binary)],check=True,capture_output=True,timeout=120)
            subprocess.run([str(binary)],check=True,capture_output=True,timeout=10)
