"""Pure Swift updater policy and HTTPS validation; no GUI, network or power operations."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
HARNESS=r'''
import Foundation
func verify(_ value: @autoclosure () -> Bool, line: UInt = #line) { precondition(value(), "Synthetic assertion line \(line)") }
let safe = UpdateSafety()
let states = [UpdateSafety(off:true), UpdateSafety(recovering:true), UpdateSafety(liveHelpers:true),
              UpdateSafety(changing:true), UpdateSafety(warning:true), UpdateSafety(recording:true), UpdateSafety(userInteraction:true)]
let gate=UpdateGate(); var installs=0; var preparation=0
gate.reserve(); verify(gate.blocksNewSession)
gate.enqueue(retryable:true) { installs += 1 }
for state in states { gate.advance(state) { preparation += 1; return true } }
verify(installs==0 && preparation==0)
gate.advance(safe) { false }; verify(installs==0)
gate.advance(safe) { true }; verify(installs==1 && gate.installing)
gate.advance(safe) { true }; verify(installs==1)
gate.cancelledTermination(); gate.advance(UpdateSafety(recovering:true)) { true }; verify(installs==1)
gate.advance(safe) { true }; verify(installs==2)
gate.failed(); gate.advance(safe) { true }; verify(installs==2 && !gate.pending && !gate.blocksNewSession)
let suite="synthetic-beta-policy-"+UUID().uuidString
let defaults=UserDefaults(suiteName:suite)!
defer { defaults.removePersistentDomain(forName:suite) }
defaults.set(true,forKey:UpdateLaunch.marker)
verify(UpdateLaunch.consume(defaults)); verify(!UpdateLaunch.consume(defaults))
let armArchitecture = UpdateArchitecture.appleSilicon
let feed=URL(string:"https://updates.example.test/updates/beta/appcast.xml")!
let archive=URL(string:"https://updates.example.test/updates/beta/20.zip")!
verify(BetaUpdatePolicy.allowed(build:"20",current:"19",channel:"beta",compatibility:armArchitecture.compatibility,archive:archive,feed:feed,architecture:armArchitecture))
for channel in [nil,"stable",""] { verify(!BetaUpdatePolicy.allowed(build:"20",current:"19",channel:channel,compatibility:armArchitecture.compatibility,archive:archive,feed:feed,architecture:armArchitecture)) }
for url in ["http://updates.example.test/updates/beta/20.zip","https://elsewhere.example.test/updates/beta/20.zip","https://updates.example.test/updates/stable/20.zip"] {
 verify(!BetaUpdatePolicy.allowed(build:"20",current:"19",channel:"beta",compatibility:armArchitecture.compatibility,archive:URL(string:url),feed:feed,architecture:armArchitecture))
}
verify(!BetaUpdatePolicy.allowed(build:"19",current:"19",channel:"beta",compatibility:armArchitecture.compatibility,archive:archive,feed:feed,architecture:armArchitecture))
verify(!BetaUpdatePolicy.allowed(build:"20",current:"19",channel:"beta",compatibility:"unknown",archive:archive,feed:feed,architecture:armArchitecture))
// Assert native profile selection separately from the explicit ARM URL fixture.
#if arch(x86_64)
verify(UpdateArchitecture.current == .intel)
#elseif arch(arm64)
verify(UpdateArchitecture.current == .appleSilicon)
#endif
// Exercise both architecture contracts in the native policy harness.
for architecture in UpdateArchitecture.allCases {
 let other: UpdateArchitecture = architecture == .intel ? .appleSilicon : .intel
 let feed = URL(string: "https://updates.example.test" + architecture.feedPath)!
 let otherFeed = URL(string: "https://updates.example.test" + other.feedPath)!
 let name = architecture == .intel ? "Internal-Display-1.8.3-beta-build-38-Intel.zip" : "Internal-Display-1.8.3-beta-build-38.zip"
 let archive = URL(string: "https://updates.example.test" + architecture.directory + "/" + name)!
 func accepts(_ candidate: URL, _ source: URL, _ contract: String) -> Bool {
  BetaUpdatePolicy.allowed(build:"38", current:"37", channel:"beta", compatibility:contract, archive:candidate, feed:source, architecture:architecture)
 }
 verify(accepts(archive, feed, architecture.compatibility))
 if architecture == .current {
  verify(BetaUpdatePolicy.allowed(build:"38", current:"37", channel:"beta", compatibility:BetaUpdatePolicy.compatibility, archive:archive, feed:feed))
 }
 verify(!accepts(archive, otherFeed, architecture.compatibility))
 verify(!accepts(archive, feed, other.compatibility))
 for path in [other.directory + "/" + name, architecture.directory + "/nested/" + name,
              architecture.directory + "/" + (architecture == .intel ? "arm.zip" : "wrong-Intel.zip")] {
  verify(!accepts(URL(string: "https://updates.example.test" + path)!, feed, architecture.compatibility))
 }
 verify(!accepts(archive, URL(string:feed.absoluteString + "?tracking=1")!, architecture.compatibility))
}
verify(ServiceURL.https("https://updates.example.test/updates/beta/appcast.xml") != nil)
verify(ServiceURL.https("https://updates.example.test:443/updates/beta/appcast.xml") != nil)
for candidate in ["http://updates.example.test/feed", "https://localhost/feed", "https://example.invalid/feed",
                  "https://updates.example.test:444/feed", "https://user:secret" + "@" + "updates.example.test/feed",
                  "https://updates.example.test/feed?diagnostics=1", "https://updates.example.test/feed#fragment"] {
 verify(ServiceURL.https(candidate) == nil)
}
print("PASS update gate, beta boundary, relaunch marker and HTTPS validation")
'''
@unittest.skipUnless(sys.platform=='darwin' and shutil.which('swiftc'),'macOS Swift required')
class Services(unittest.TestCase):
    def test_update_policies_and_service_urls(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp); (p/'main.swift').write_text(HARNESS)
            r=subprocess.run(['swiftc','-swift-version','5','-module-cache-path',str(p/'cache'),str(ROOT/'Sources/UpdatePolicy.swift'),str(ROOT/'Sources/ServiceURL.swift'),str(p/'main.swift'),'-o',str(p/'test')],capture_output=True,text=True,timeout=120)
            self.assertEqual(r.returncode,0,r.stderr)
            r=subprocess.run([str(p/'test')],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,0,r.stderr); self.assertIn('PASS',r.stdout)
