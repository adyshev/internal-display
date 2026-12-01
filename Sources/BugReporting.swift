import Foundation

/// Opens a user-authored public issue; no app or environment data is attached.
enum BugReporting {
    static let issueURL = URL(string: "https://github.com/adyshev/internal-display/issues/new?template=bug_report.yml")!

    static func open(using openURL: (URL) -> Bool) {
        _ = openURL(issueURL)
    }

    static func discardLegacyRetry(defaults: UserDefaults) {
        defaults.removeObject(forKey: "pendingManualBugReport")
    }

    /// Available offline. Viewing this notice sends nothing.
    static let privacyNotice = """
    Internal Display has no usage telemetry and does not upload diagnostics. Settings and display-duration statistics stay on this Mac.

    Optional automatic updates contact the configured update service. The app does not send a system profile. Network services may process connection information such as your IP address.

    Report Issue in About opens a fixed GitHub issue form in your browser. The app attaches no diagnostics or personal information and does not submit an issue. A GitHub account is required to submit. Your issue, account identity and discussion are public and handled by GitHub.

    Before submitting, review your report. Do not include personal data, raw logs, device identifiers, secrets or personal screenshots. Display control and recovery work without GitHub or a network connection.
    """
}
