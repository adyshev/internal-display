import AppKit
#if canImport(Sparkle)
import Sparkle
#endif

final class BetaUpdater: NSObject {
    let gate = UpdateGate()
    var safety: () -> UpdateSafety = { UpdateSafety(recovering: true) }
    var prepare: () -> Bool = { false }
    var locallyEligible: () -> Bool = { false }
    var changed: () -> Void = {}
    private let defaults: UserDefaults
    private(set) var available = false
    private(set) var updateAvailable = false
    private(set) var message = "Automatic updates are not connected in this build."
    private var feed: URL?
    private var automaticPending = false
    #if canImport(Sparkle)
    private var controller: SPUStandardUpdaterController?
    #endif

    init(defaults: UserDefaults) { self.defaults = defaults; super.init() }
    var installing: Bool { gate.installing }
    var blocksNewSession: Bool { gate.blocksNewSession }
    var checksEnabled: Bool { defaults.bool(forKey: "betaAutomaticChecks") }
    var installsEnabled: Bool { defaults.bool(forKey: "betaAutomaticInstalls") }

    func start() {
        #if canImport(Sparkle) && !ROSETTA_TESTING
        // Missing service configuration is a closed gate, never a placeholder URL.
        guard let text = Bundle.main.object(forInfoDictionaryKey: "SUFeedURL") as? String,
              let url = ServiceURL.https(text), url.path == UpdateArchitecture.current.feedPath,
              let key = Bundle.main.object(forInfoDictionaryKey: "SUPublicEDKey") as? String,
              Data(base64Encoded: key)?.count == 32,
              Bundle.main.object(forInfoDictionaryKey: "IDUpdateDistributionReady") as? Bool == true else { return }
        feed = url
        let controller = SPUStandardUpdaterController(startingUpdater: false, updaterDelegate: self, userDriverDelegate: self)
        self.controller = controller
        controller.updater.automaticallyChecksForUpdates = checksEnabled
        controller.updater.automaticallyDownloadsUpdates = installsEnabled && checksEnabled
        controller.updater.sendsSystemProfile = false
        do {
            try controller.updater.start()
            available = true
            message = "Beta updates wait until the display session has ended."
        } catch { message = "Updates could not start. Try again after restarting the app." }
        #endif
        changed()
    }
    func setChecks(_ enabled: Bool) {
        guard available else { return }
        defaults.set(enabled, forKey: "betaAutomaticChecks")
        if !enabled { defaults.set(false, forKey: "betaAutomaticInstalls") }
        applyPreferences()
    }
    func setInstalls(_ enabled: Bool) {
        guard available, checksEnabled else { return }
        defaults.set(enabled, forKey: "betaAutomaticInstalls")
        applyPreferences()
    }
    private func applyPreferences() {
        #if canImport(Sparkle)
        controller?.updater.automaticallyChecksForUpdates = checksEnabled
        controller?.updater.automaticallyDownloadsUpdates = checksEnabled && installsEnabled
        #endif
        if gate.pending && !installsEnabled {
            message = "A prepared update may finish on quit. This choice controls future automatic updates."
        }
        changed()
    }
    func check() {
        guard available else { changed(); return }
        #if canImport(Sparkle)
        controller?.checkForUpdates(nil)
        #endif
    }
    func tick() {
        guard gate.pending, !automaticPending || installsEnabled else { return }
        // Automatic installation has its own consent; manually requested installs
        // are queued by the relaunch callback and remain deliberate requests.
        gate.advance(safety(), prepare: { [weak self] in
            guard let self, self.prepare() else { return false }
            self.defaults.set(true, forKey: UpdateLaunch.marker)
            return true
        })
        changed()
    }
    func didCancelTermination() {
        gate.cancelledTermination()
        message = "Update postponed until restoration is complete."
        changed()
    }
    func markNormalQuit() {
        if gate.pending { defaults.set(true, forKey: UpdateLaunch.marker) }
    }
}

#if canImport(Sparkle)
extension BetaUpdater: SPUUpdaterDelegate, SPUStandardUserDriverDelegate {
    func updaterShouldPromptForPermissionToCheck(forUpdates updater: SPUUpdater) -> Bool { false }
    func allowedChannels(for updater: SPUUpdater) -> Set<String> { ["beta"] }
    func updater(_ updater: SPUUpdater, shouldProceedWithUpdate item: SUAppcastItem, updateCheck: SPUUpdateCheck) throws {
        // A channel label alone is insufficient: reject the default/stable feed,
        // cross-host archives and releases outside the exact local support contract.
        let compatibility = item.propertiesDictionary["internalDisplayCompatibility"] as? String
        guard safety().hardwareSafe else {
            throw NSError(domain: "InternalDisplay.Updates", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "Updates are postponed until the display session or recovery has ended."])
        }
        guard item.signingValidationStatus == .succeeded, locallyEligible(), let feed, BetaUpdatePolicy.allowed(build: item.versionString,
                  current: Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "",
                  channel: item.channel, compatibility: compatibility, archive: item.fileURL, feed: feed) else {
            throw NSError(domain: "InternalDisplay.Updates", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "This update is not eligible for this beta installation."])
        }
        // Reserve before download/preparation. Sparkle's external installer can
        // finish on process exit, so no new OFF session may coexist with it.
        gate.reserve()
        message = "Preparing a beta update. New display-off sessions are temporarily unavailable."
        changed()
    }
    func updater(_ updater: SPUUpdater, didFinishUpdateCycleFor updateCheck: SPUUpdateCheck, error: Error?) {
        if !gate.pending { gate.failed() }
        changed()
    }
    func updater(_ updater: SPUUpdater, willInstallUpdate item: SUAppcastItem) {
        // Also covers resumed/manual installers that skip postpone-relaunch.
        gate.notePrepared()
        changed()
    }
    func updaterWillRelaunchApplication(_ updater: SPUUpdater) {
        defaults.set(true, forKey: UpdateLaunch.marker)
    }
    func updater(_ updater: SPUUpdater, willInstallUpdateOnQuit item: SUAppcastItem,
                 immediateInstallationBlock install: @escaping () -> Void) -> Bool {
        automaticPending = true
        gate.enqueue(retryable: true, install)
        message = "Beta update downloaded. Installation waits for a safe moment."
        updateAvailable = true
        changed()
        return true
    }
    func updater(_ updater: SPUUpdater, shouldPostponeRelaunchForUpdate item: SUAppcastItem,
                 untilInvokingBlock install: @escaping () -> Void) -> Bool {
        // Sparkle may invoke this after our automatic callback: retain the lock
        // only if safe, otherwise let the normal termination gate veto installation.
        if gate.installing && safety().safe { return false }
        gate.failed()
        automaticPending = false
        gate.reserve()
        gate.enqueue(install)
        message = "Update postponed until the display session has ended."
        changed()
        return true
    }
    func updater(_ updater: SPUUpdater, didAbortWithError error: Error) {
        gate.failed()
        defaults.removeObject(forKey: UpdateLaunch.marker)
        message = "Update did not complete. Your current app is still available."
        changed()
    }
    func updater(_ updater: SPUUpdater, shouldDownloadReleaseNotesForUpdate item: SUAppcastItem) -> Bool { false }
    var supportsGentleScheduledUpdateReminders: Bool { true }
    func standardUserDriverShouldHandleShowingScheduledUpdate(_ update: SUAppcastItem, andInImmediateFocus immediateFocus: Bool) -> Bool { false }
    func standardUserDriverWillHandleShowingUpdate(_ handle: Bool, forUpdate update: SUAppcastItem, state: SPUUserUpdateState) {
        updateAvailable = true
        message = "A new beta is available. Choose Check for Updates to view it."
        changed()
    }
    func standardUserDriverWillFinishUpdateSession() {
        if !gate.pending { updateAvailable = false }
        changed()
    }
    func standardUserDriverShouldShowVersionHistory(for item: SUAppcastItem) -> Bool { false }
}
#endif
