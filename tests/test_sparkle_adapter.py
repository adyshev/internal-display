"""Verify real Sparkle delegate selectors without starting the updater or networking."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
FRAMEWORK=ROOT/'build/dependencies/sparkle-2.10.0'
HARNESS=r'''
import AppKit
import Sparkle
let defaults=UserDefaults(suiteName:"synthetic-updater-"+UUID().uuidString)!
let adapter=BetaUpdater(defaults:defaults)
for name in ["updaterShouldPromptForPermissionToCheckForUpdates:", "allowedChannelsForUpdater:",
             "updater:shouldProceedWithUpdate:updateCheck:error:", "updater:willInstallUpdate:",
             "updater:willInstallUpdateOnQuit:immediateInstallationBlock:",
             "updater:shouldPostponeRelaunchForUpdate:untilInvokingBlock:", "updaterWillRelaunchApplication:",
             "updater:didAbortWithError:", "updater:didFinishUpdateCycleForUpdateCheck:error:", "supportsGentleScheduledUpdateReminders",
             "standardUserDriverShouldHandleShowingScheduledUpdate:andInImmediateFocus:"] {
    precondition(adapter.responds(to:NSSelectorFromString(name)), "Missing Sparkle delegate selector: "+name)
}
adapter.start() // no feed in this synthetic bundle: must remain inert
precondition(!adapter.available && !adapter.checksEnabled && !adapter.installsEnabled)
print("PASS real Sparkle delegate dispatch and disconnected startup")
'''
@unittest.skipUnless(sys.platform=='darwin' and shutil.which('swiftc'),'macOS Swift required')
class SparkleAdapter(unittest.TestCase):
    def test_real_delegate_selectors_and_inert_startup(self):
        self.assertTrue((FRAMEWORK/'Sparkle.framework').is_dir(),'Run scripts/fetch-sparkle.py before the suite')
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp); (p/'main.swift').write_text(HARNESS)
            r=subprocess.run(['swiftc','-swift-version','5','-module-cache-path',str(p/'cache'),'-framework','AppKit','-F',str(FRAMEWORK),'-framework','Sparkle','-Xlinker','-rpath','-Xlinker',str(FRAMEWORK),
                *[str(ROOT/'Sources'/name) for name in ['UpdatePolicy.swift','ServiceURL.swift','BetaUpdater.swift']],str(p/'main.swift'),'-o',str(p/'test')],capture_output=True,text=True,timeout=120)
            self.assertEqual(r.returncode,0,r.stderr)
            r=subprocess.run([str(p/'test')],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,0,r.stderr); self.assertIn('PASS',r.stdout)
