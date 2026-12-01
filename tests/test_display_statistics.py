"""Local aggregation with synthetic time; no display/helper/network operations."""
import subprocess
import os
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class DisplayStatisticsTests(unittest.TestCase):
    def test_calendar_persistence_and_uncertain_intervals(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'main.swift').write_text(r'''
import Foundation
let suite = "statistics-test-" + UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
let calendar = DisplayStatistics.calendar(timeZone: TimeZone(secondsFromGMT: 0)!)
func date(_ text: String) -> Date { ISO8601DateFormatter().date(from: text)! }
let start = date("2025-12-31T23:59:58Z")
let next = date("2026-01-01T00:00:02Z")
let stats = DisplayStatistics(defaults: defaults)
stats.checkpoint(date: start, uptime: 1, calendar: calendar)
precondition(stats.totals(date: start, calendar: calendar) == [0,0,0,0])
stats.begin(date: start, uptime: 10)
stats.begin(date: start, uptime: 12) // must not reset the original start
stats.end(date: next, uptime: 14, calendar: calendar)
precondition(stats.totals(date: next, calendar: calendar) == [2,2,2,4])
precondition(stats.totals(date: start, calendar: calendar) == [2,2,2,4])
stats.end(date: next, uptime: 15, calendar: calendar)
precondition(stats.totals(date: next, calendar: calendar)[3] == 4)
let relaunched = DisplayStatistics(defaults: defaults)
relaunched.checkpoint(date: next.addingTimeInterval(300), uptime: 314, calendar: calendar)
precondition(relaunched.totals(date: next, calendar: calendar)[3] == 4)
relaunched.begin(date: next, uptime: 20)
relaunched.checkpoint(date: next.addingTimeInterval(20), uptime: 40, calendar: calendar)
relaunched.end(date: next.addingTimeInterval(22), uptime: 42, calendar: calendar)
precondition(relaunched.totals(date: next, calendar: calendar)[3] == 6) // gap excluded
relaunched.begin(date: next, uptime: 50)
relaunched.end(date: next.addingTimeInterval(3600), uptime: 52, calendar: calendar)
precondition(relaunched.totals(date: next, calendar: calendar)[3] == 6) // wall jump excluded
let leap = date("2024-02-29T23:59:58Z")
relaunched.begin(date: leap, uptime: 60)
relaunched.end(date: leap.addingTimeInterval(4), uptime: 64, calendar: calendar)
precondition(relaunched.totals(date: leap, calendar: calendar)[0] == 2)
precondition(relaunched.totals(date: leap.addingTimeInterval(4), calendar: calendar)[0] == 2)
let dst = DisplayStatistics.calendar(timeZone: TimeZone(identifier: "Europe/Berlin")!)
let spring = date("2026-03-29T00:59:58Z")
relaunched.begin(date: spring, uptime: 70)
relaunched.end(date: spring.addingTimeInterval(4), uptime: 74, calendar: dst)
precondition(relaunched.totals(date: spring, calendar: dst)[0] == 4)
precondition(EnergyReference.recommended(diagonal: 14.18, intel: false) == .miniLED14)
precondition(EnergyReference.recommended(diagonal: 16.2, intel: false) == .miniLED16)
precondition(EnergyReference.recommended(diagonal: 16, intel: true) == .lcd16)
precondition(EnergyReference.recommended(diagonal: 15.3, intel: false) == .lcd15)
precondition(EnergyReference.recommended(diagonal: 0, intel: false) == .none)
precondition(EnergyReference.recommended(diagonal: .nan, intel: true) == .none)
precondition(abs(EnergyReference.miniLED14.watts! - 3.45 * pow(14.2/15.6, 2)) < 0.0001)
precondition(EnergyReference.none.wattHours(seconds: 3600) == nil)
precondition(EnergyReference.lcdBacklight.wattHours(seconds: 3600) == 2.17)
precondition(EnergyReference.miniLED.wattHours(seconds: 7200) == 6.9)
precondition(EnergyReference.miniLED.wattHours(seconds: -.infinity) == nil)
precondition(DisplayStatistics.duration(3661) == "1 h 1 min")
// Unfinished interval never survives restart; stored checkpoints do.
relaunched.begin(date: next, uptime: 100)
for i in 1...30 { relaunched.checkpoint(date: next.addingTimeInterval(Double(i*2)), uptime: Double(100+i*2), calendar: calendar) }
let recovered = DisplayStatistics(defaults: defaults)
precondition(recovered.totals(date: next, calendar: calendar)[0] == 64)
recovered.end(date: next.addingTimeInterval(10000), uptime: 10160, calendar: calendar)
precondition(recovered.totals(date: next, calendar: calendar)[0] == 64)
defaults.set(["bad": 10.0, "2026-01-01": -5.0], forKey: DisplayStatistics.storageKey)
precondition(DisplayStatistics(defaults: defaults).totals(date: next, calendar: calendar)[3] == 0)
print("PASS local statistics")
''')
            executable = p/'test'
            build = subprocess.run(['swiftc','-swift-version','5','-module-cache-path',str(p/'cache'),str(ROOT/'Sources/DisplayStatistics.swift'),str(p/'main.swift'),'-o',str(executable)],capture_output=True,text=True,timeout=120)
            self.assertEqual(build.returncode,0,build.stderr)
            run = subprocess.run([str(executable)],capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stderr)

    @unittest.skipIf(os.environ.get("GITHUB_ACTIONS") == "true", "Native About window rendering requires an interactive desktop; fixed-URL action is tested without a window")
    def test_about_report_issue_opens_only_fixed_github_form(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'main.swift').write_text(r'''
import AppKit
func checkpoint(_ stage: String) { FileHandle.standardError.write(Data(("ABOUT_STAGE:" + stage + "\n").utf8)) }
checkpoint("before-app")
let app = NSApplication.shared
checkpoint("after-app")
app.setActivationPolicy(.prohibited)
let suite = "about-report-test-" + UUID().uuidString
let defaults = UserDefaults(suiteName: suite)!
defer { defaults.removePersistentDomain(forName: suite) }
defaults.set(42, forKey: "unrelated-setting")
let stats = DisplayStatistics(defaults: defaults)
let before = stats.totals()
checkpoint("before-window")
let controller = StatisticsWindow(statistics: stats)
checkpoint("after-window")
var opened: [URL] = []
controller.openBugURL = { url in opened.append(url); return false }
func buttons(_ view: NSView) -> [NSButton] {
    (view as? NSButton).map { [$0] } ?? view.subviews.flatMap(buttons)
}
let controls = buttons(controller.window!.contentView!)
checkpoint("before-action")
let reports = controls.filter { $0.title == "Report Issue" }
precondition(reports.count == 1)
let report = reports[0]
precondition(report.target === controller && report.action != nil)
_ = controller.perform(report.action!, with: report)
controller.openBugURL = { url in opened.append(url); return true }
_ = controller.perform(report.action!, with: report)
precondition(opened.map(\.absoluteString) == Array(repeating: "https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml", count: 2))
precondition(stats.totals() == before)
precondition(defaults.integer(forKey: "unrelated-setting") == 42)
precondition(controls.contains { $0.title == "Privacy…" })
checkpoint("complete")
print("PASS About GitHub link")
''')
            build = subprocess.run(['swiftc', '-swift-version', '5', '-module-cache-path', str(p/'cache'), *[str(ROOT/'Sources'/name) for name in ['DisplayStatistics.swift', 'BugReporting.swift', 'StatisticsWindow.swift']], str(p/'main.swift'), '-o', str(p/'test')], capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stderr)
            try:
                result = subprocess.run([str(p/'test')], capture_output=True, text=True, timeout=30)
            except subprocess.TimeoutExpired as error:
                output = (error.stderr or b'').decode(errors='replace')
                stages = [x.split('ABOUT_STAGE:', 1)[1] for x in output.splitlines() if x.startswith('ABOUT_STAGE:')]
                self.fail('About harness timed out after stage: ' + (stages[-1] if stages else 'startup'))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('PASS About GitHub link', result.stdout)

    def test_github_action_without_application_or_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'main.swift').write_text(r'''
import Foundation
var urls: [URL] = []
let untouched = ["synthetic-setting": 42]
BugReporting.open { url in urls.append(url); return false }
BugReporting.open { url in urls.append(url); return true }
precondition(urls.map(\.absoluteString) == Array(repeating: "https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml", count: 2))
precondition(untouched == ["synthetic-setting": 42])
print("PASS fixed GitHub action without AppKit")
''')
            result = subprocess.run(['swiftc', '-swift-version', '5', '-module-cache-path', str(p/'cache'), str(ROOT/'Sources/BugReporting.swift'), str(p/'main.swift'), '-o', str(p/'test')], capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(p/'test')], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('PASS fixed GitHub action without AppKit', result.stdout)
