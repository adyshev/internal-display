import AppKit
import CoreServices
import ServiceManagement

enum LoginRegistrationError: Error, LocalizedError {
    case unavailable, verification, differentLocation
    var errorDescription: String? {
        switch self {
        case .unavailable: return "Login items could not be read or changed. Review Internal Display in macOS Login Items and try again."
        case .verification: return "macOS did not confirm the login-item change. Review Internal Display in macOS Login Items and try again."
        case .differentLocation: return "Another copy of Internal Display is registered to launch at login. Review it in macOS Login Items before changing this copy's startup settings."
        }
    }
}

struct LegacyLoginEntry {
    let id: UInt32
    let url: URL
    var applicationIdentifier: String? = nil
}

protocol LegacyLoginStore {
    func entries() throws -> [LegacyLoginEntry]
    func insert(_ url: URL) throws -> UInt32
    func remove(_ id: UInt32, matching url: URL) throws
}

private func canonicalLoginURL(_ url: URL) -> URL {
    url.standardizedFileURL.resolvingSymlinksInPath()
}

// This adapter is invoked on older macOS, or to explicitly remove a registration
// made there. Never log the list, its paths or native errors. It contains other
// applications belonging to the user and is not diagnostic/report data.
final class SystemLegacyLoginStore: LegacyLoginStore {
    private let list: LSSharedFileList
    init() throws {
        guard let value = LSSharedFileListCreate(nil,
            kLSSharedFileListSessionLoginItems.takeUnretainedValue(), nil)?.takeRetainedValue() else {
            throw LoginRegistrationError.unavailable
        }
        list = value
    }
    private func snapshot() throws -> [LSSharedFileListItem] {
        guard let value = LSSharedFileListCopySnapshot(list, nil)?.takeRetainedValue() as? [LSSharedFileListItem] else {
            throw LoginRegistrationError.unavailable
        }
        return value
    }
    private func resolved(_ item: LSSharedFileListItem) throws -> URL {
        let flags = LSSharedFileListResolutionFlags(kLSSharedFileListNoUserInteraction | kLSSharedFileListDoNotMountVolumes)
        guard let value = LSSharedFileListItemCopyResolvedURL(item, flags, nil)?.takeRetainedValue() else {
            // An unresolved entry could be this application. Do not guess that
            // it is absent and create another registration.
            throw LoginRegistrationError.unavailable
        }
        return value as URL
    }
    func entries() throws -> [LegacyLoginEntry] {
        try snapshot().map {
            let url = try resolved($0)
            let identifier = url.isFileURL && url.pathExtension == "app" ? Bundle(url: url)?.bundleIdentifier : nil
            return LegacyLoginEntry(id: LSSharedFileListItemGetID($0), url: url, applicationIdentifier: identifier)
        }
    }
    func insert(_ url: URL) throws -> UInt32 {
        guard url.isFileURL, let item = LSSharedFileListInsertItemURL(list,
            kLSSharedFileListItemLast.takeUnretainedValue(), nil, nil, url as CFURL, nil, nil) else {
            throw LoginRegistrationError.unavailable
        }
        return LSSharedFileListItemGetID(item)
    }
    func remove(_ id: UInt32, matching url: URL) throws {
        guard let item = try snapshot().first(where: { LSSharedFileListItemGetID($0) == id }) else { return }
        let current = try resolved(item)
        guard current.isFileURL, canonicalLoginURL(current) == canonicalLoginURL(url) else {
            throw LoginRegistrationError.verification
        }
        guard LSSharedFileListItemRemove(list, item) == noErr else { throw LoginRegistrationError.unavailable }
    }
}

struct LegacyLoginRegistration {
    let bundleURL: URL
    let applicationIdentifier: String
    let store: LegacyLoginStore

    private func matches() throws -> [LegacyLoginEntry] {
        guard bundleURL.isFileURL else { throw LoginRegistrationError.unavailable }
        let target = canonicalLoginURL(bundleURL)
        let entries = try store.entries()
        guard !entries.contains(where: { $0.applicationIdentifier == applicationIdentifier &&
            (!$0.url.isFileURL || canonicalLoginURL($0.url) != target) }) else {
            throw LoginRegistrationError.differentLocation
        }
        return entries.filter { $0.url.isFileURL && canonicalLoginURL($0.url) == target }
    }
    func isEnabled() throws -> Bool { try !matches().isEmpty }
    func setEnabled(_ enabled: Bool) throws {
        let owned = try matches()
        if enabled {
            if let first = owned.first {
                // Existing duplicates are ours to remove, but unrelated entries
                // and registrations for a different bundle path are preserved.
                for item in owned where item.id != first.id { try store.remove(item.id, matching: bundleURL) }
                guard try matches().count == 1 else { throw LoginRegistrationError.verification }
                return
            }
            let added = try store.insert(canonicalLoginURL(bundleURL))
            do {
                let confirmed = try matches()
                guard confirmed.count == 1, confirmed[0].id == added else { throw LoginRegistrationError.verification }
            } catch {
                // A failed readback cannot authorize a startup preference. Only
                // roll back the entry inserted by this particular operation.
                try? store.remove(added, matching: bundleURL)
                throw error
            }
        } else {
            for item in owned { try store.remove(item.id, matching: bundleURL) }
            guard try matches().isEmpty else { throw LoginRegistrationError.verification }
        }
    }
}

// Injected platform operations let tests exercise legacy and upgrade routing
// without reading or modifying the real user's login items.
struct LoginRegistration {
    enum Status { case enabled, requiresApproval, notRegistered, unavailable }
    let modern: Bool
    let legacy: () throws -> LegacyLoginRegistration
    let modernStatus: () -> Status
    let setModern: (Bool) throws -> Void
    let legacyWasUsed: () -> Bool
    let recordLegacyUse: (Bool) throws -> Void

    var status: Status {
        if modern && !legacyWasUsed() { return modernStatus() }
        do {
            if try legacy().isEnabled() { return .enabled }
            return modern ? modernStatus() : .notRegistered
        } catch { return .unavailable }
    }
    var retainedLegacyRegistration: Bool {
        modern && legacyWasUsed() && ((try? legacy().isEnabled()) == true)
    }
    func setEnabled(_ enabled: Bool) throws {
        if modern {
            if legacyWasUsed() {
                let old = try legacy()
                if enabled, try old.isEnabled() { return }
                if !enabled {
                    try old.setEnabled(false)
                    if modernStatus() != .notRegistered { try setModern(false) }
                    try recordLegacyUse(false)
                    return
                }
            }
            try setModern(enabled)
            try recordLegacyUse(false)
        } else {
            // Persist upgrade routing before creating a system registration.
            // A stale true marker is safe; a missing marker after success could
            // create a second registration following an OS upgrade.
            if enabled { try recordLegacyUse(true) }
            try legacy().setEnabled(enabled)
            if !enabled { try recordLegacyUse(false) }
        }
    }
    func recordAutomationOptIn() throws {
        // A manually added native login item can also be explicitly chosen for
        // automatic dimming. Remember its origin without changing registration.
        if !modern {
            guard try legacy().isEnabled() else { throw LoginRegistrationError.verification }
            try recordLegacyUse(true)
        }
    }
}

enum LoginSupport {
    typealias Status = LoginRegistration.Status
    private static let legacyKey = "usesLegacyLoginItem"
    static let supported = true
    private static var registration: LoginRegistration {
        let legacy = { try LegacyLoginRegistration(bundleURL: Bundle.main.bundleURL,
            applicationIdentifier: Bundle.main.bundleIdentifier ?? "local.dotfiles.InternalDisplay", store: SystemLegacyLoginStore()) }
        let read = { UserDefaults.standard.bool(forKey: legacyKey) }
        let record: (Bool) throws -> Void = {
            UserDefaults.standard.set($0, forKey: legacyKey)
            guard UserDefaults.standard.synchronize() else { throw LoginRegistrationError.verification }
        }
        if #available(macOS 13.0, *) {
            return LoginRegistration(modern: true, legacy: legacy, modernStatus: {
                switch SMAppService.mainApp.status {
                case .enabled: return .enabled
                case .requiresApproval: return .requiresApproval
                default: return .notRegistered
                }
            }, setModern: { enabled in
                if enabled { try SMAppService.mainApp.register() }
                else { try SMAppService.mainApp.unregister() }
            }, legacyWasUsed: read, recordLegacyUse: record)
        }
        return LoginRegistration(modern: false, legacy: legacy, modernStatus: { .notRegistered },
            setModern: { _ in throw LoginRegistrationError.unavailable }, legacyWasUsed: read, recordLegacyUse: record)
    }
    static var status: Status { registration.status }
    static var retainedLegacyRegistration: Bool { registration.retainedLegacyRegistration }
    static func setEnabled(_ enabled: Bool) throws { try registration.setEnabled(enabled) }
    static func recordAutomationOptIn() throws { try registration.recordAutomationOptIn() }
    static func openSettings() {
        if #available(macOS 13.0, *) { SMAppService.openSystemSettingsLoginItems() }
        else if let url = URL(string: "x-apple.systempreferences:com.apple.preferences.users") {
            NSWorkspace.shared.open(url)
        }
    }
}
