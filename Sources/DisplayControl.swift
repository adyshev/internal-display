import CoreGraphics
import Foundation
import IOKit

struct Failure: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

// Enumeration only. PanelPower owns all hardware writes; there is no topology
// transaction or cursor/display wake workaround in the panel-power backend.
struct Displays {
    init() throws {}

    func all() throws -> [UInt32] {
        var ids = [CGDirectDisplayID](repeating: 0, count: 32)
        var count: UInt32 = 0
        guard CGGetOnlineDisplayList(UInt32(ids.count), &ids, &count) == .success, count < UInt32(ids.count) else {
            throw Failure("Cannot enumerate displays.")
        }
        return Array(ids.prefix(Int(count)))
    }

    func builtIn() throws -> UInt32 {
        let candidates = try all().filter { CGDisplayIsBuiltin($0) != 0 }
        guard candidates.count == 1, let id = candidates.first else {
            throw Failure("Built-in display not found. Open the laptop lid and try again.")
        }
        return id
    }

    func hasActiveExternal() throws -> Bool {
        try all().contains {
            CGDisplayIsBuiltin($0) == 0 && CGDisplayIsOnline($0) != 0 && CGDisplayIsActive($0) != 0
                && CGDisplayIsAsleep($0) == 0 && CGDisplayIsInMirrorSet($0) == 0
        }
    }
}

// Read-only startup gate. Full panel eligibility is still checked per operation.
enum StartupDisplayAvailability: Equatable {
    case available, notPortable, missingDisplay, cannotVerify

    static func assess(portable: Bool, builtInCount: Int?) -> Self {
        guard portable else { return .notPortable }
        guard let count = builtInCount else { return .cannotVerify }
        if count == 0 { return .missingDisplay }
        return count == 1 ? .available : .cannotVerify
    }

    static func detect() -> Self {
        let battery = IOServiceGetMatchingService(kIOMasterPortDefault, IOServiceMatching("AppleSmartBattery"))
        guard battery != 0 else { return .notPortable }
        IOObjectRelease(battery)
        let count = try? Displays().all().filter { CGDisplayIsBuiltin($0) != 0 }.count
        return assess(portable: true, builtInCount: count)
    }

    var message: String {
        switch self {
        case .notPortable:
            return "Thank you for trying Internal Display. This app is designed for MacBooks and their built-in displays, so it isn’t available on this Mac. Please choose Quit to close the app. Your displays and settings have not been changed."
        case .missingDisplay:
            return "Thank you for trying Internal Display. We couldn’t find an available built-in display. Please open your MacBook’s lid and launch the app again. For now, please choose Quit. Your displays and settings have not been changed."
        case .cannotVerify:
            return "Thank you for trying Internal Display. We couldn’t reliably identify a single built-in display in this setup. Please choose Quit and try again once your built-in display is available. Your displays and settings have not been changed."
        case .available: return ""
        }
    }
}
