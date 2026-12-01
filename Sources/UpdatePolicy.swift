import Foundation

/// Main-thread snapshot; no hardware reads, processes or network requests.
struct UpdateSafety {
    var off = false
    var recovering = false
    var liveHelpers = false
    var changing = false
    var warning = false
    var recording = false
    var userInteraction = false
    var hardwareSafe: Bool { !off && !recovering && !liveHelpers && !changing && !warning && !recording }
    var safe: Bool { hardwareSafe && !userInteraction }
}

final class UpdateGate {
    private(set) var pending = false
    private(set) var installing = false
    private(set) var reserved = false
    var blocksNewSession: Bool { reserved || installing }
    func reserve() { reserved = true }
    private var resume: (() -> Void)?
    private var retryable = false
    func enqueue(retryable: Bool = false, _ action: @escaping () -> Void) {
        self.retryable = retryable
        pending = true
        resume = action
    }
    func notePrepared() { pending = true; reserved = true }
    func advance(_ safety: UpdateSafety, prepare: () -> Bool) {
        guard pending, !installing, safety.safe, let action = resume, prepare() else { return }
        installing = true // lock out new OFF actions before yielding to Sparkle
        if !retryable { resume = nil }
        action() // only Sparkle's on-quit callback is documented as repeatable
    }
    func failed() { resume = nil; pending = false; installing = false; reserved = false }
    func cancelledTermination() { installing = false }
}

enum UpdateLaunch {
    static let marker = "betaUpdatePendingLaunch"
    static func consume(_ defaults: UserDefaults) -> Bool {
        let result = defaults.bool(forKey: marker)
        defaults.removeObject(forKey: marker)
        return result
    }
}

enum UpdateArchitecture: CaseIterable {
    case appleSilicon, intel
    static var current: UpdateArchitecture {
        #if arch(x86_64)
        return .intel
        #else
        return .appleSilicon
        #endif
    }
    var directory: String { self == .intel ? "/updates/beta/intel" : "/updates/beta" }
    var feedPath: String { directory + "/appcast.xml" }
    var compatibility: String {
        self == .intel ? "intel-portable-macos12-dimming-v1" : "apple-silicon-portable-macos26-27-panel-v1"
    }
}

enum BetaUpdatePolicy {
    static var compatibility: String { UpdateArchitecture.current.compatibility }
    static func allowed(build: String, current: String, channel: String?, compatibility: String?, archive: URL?, feed: URL,
                        architecture: UpdateArchitecture = .current) -> Bool {
        guard channel == "beta", compatibility == architecture.compatibility,
              feed.scheme == "https", feed.path == architecture.feedPath,
              feed.user == nil, feed.password == nil, feed.query == nil, feed.fragment == nil,
              let next = Int(build), let installed = Int(current), next > installed,
              String(next) == build, let archive, archive.scheme == "https",
              archive.host == feed.host, archive.port == feed.port,
              !archive.pathComponents.contains(".."), !archive.pathComponents.contains("."), archive.user == nil, archive.password == nil,
              archive.query == nil, archive.fragment == nil,
              archive.deletingLastPathComponent().path == architecture.directory,
              archive.pathExtension == "zip",
              archive.lastPathComponent.hasSuffix("-Intel.zip") == (architecture == .intel) else { return false }
        return true
    }
}
