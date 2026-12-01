import Foundation

/// Local daily aggregates only. No open interval survives a process restart.
final class DisplayStatistics {
    static let storageKey = "displayOffDailySeconds.v1"
    private let defaults: UserDefaults
    private var days: [String: Double]
    private var sample: (date: Date, uptime: TimeInterval)?
    private var lastSave: TimeInterval = 0
    private var dirty = false

    init(defaults: UserDefaults) {
        self.defaults = defaults
        let saved = defaults.dictionary(forKey: Self.storageKey) ?? [:]
        days = [:]
        // Bounded validation: malformed preferences cannot prevent restoration.
        if saved.count <= 40000 {
            for (key, value) in saved {
                if key.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil,
                   let seconds = value as? Double, seconds.isFinite, seconds >= 0, seconds <= 172800 {
                    days[key] = seconds
                }
            }
        }
    }

    static func calendar(timeZone: TimeZone = .current) -> Calendar {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        return calendar
    }

    private func key(_ date: Date, calendar: Calendar) -> String {
        let c = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", c.year!, c.month!, c.day!)
    }

    func begin(date: Date = Date(), uptime: TimeInterval = ProcessInfo.processInfo.systemUptime) {
        guard sample == nil else { return }
        sample = (date, uptime)
        lastSave = uptime
    }

    func checkpoint(date: Date = Date(), uptime: TimeInterval = ProcessInfo.processInfo.systemUptime,
                    calendar: Calendar = DisplayStatistics.calendar()) {
        guard let previous = sample else { return }
        sample = (date, uptime)
        let elapsed = uptime - previous.uptime
        let wall = date.timeIntervalSince(previous.date)
        // Never credit a sleep/stall or a wall-clock correction as display-off time.
        guard elapsed > 0, elapsed <= 5, wall > 0, abs(wall - elapsed) < 1 else { return }
        var cursor = previous.date
        while cursor < date {
            guard let day = calendar.dateInterval(of: .day, for: cursor), day.end > cursor else { break }
            let end = min(day.end, date)
            let seconds = end.timeIntervalSince(cursor) * elapsed / wall
            let bucket = key(cursor, calendar: calendar)
            days[bucket] = min(172800, (days[bucket] ?? 0) + seconds)
            dirty = true
            cursor = end
        }
        if uptime - lastSave >= 60 { save(); lastSave = uptime }
    }

    func end(date: Date = Date(), uptime: TimeInterval = ProcessInfo.processInfo.systemUptime,
             calendar: Calendar = DisplayStatistics.calendar()) {
        checkpoint(date: date, uptime: uptime, calendar: calendar)
        sample = nil
        save()
    }

    private func save() {
        guard dirty else { return }
        defaults.set(days, forKey: Self.storageKey)
        dirty = false
    }

    func totals(date: Date = Date(), calendar: Calendar = DisplayStatistics.calendar()) -> [TimeInterval] {
        let today = key(date, calendar: calendar)
        let month = String(today.prefix(7)), year = String(today.prefix(4))
        return [days[today] ?? 0,
                days.filter { $0.key.hasPrefix(month + "-") }.values.reduce(0,+),
                days.filter { $0.key.hasPrefix(year + "-") }.values.reduce(0,+),
                days.values.reduce(0,+)]
    }

    static func duration(_ seconds: TimeInterval) -> String {
        let minutes = Int(max(0, seconds) / 60)
        if minutes == 0 { return "Less than 1 min" }
        return minutes < 60 ? "\(minutes) min" : "\(minutes / 60) h \(minutes % 60) min"
    }
}

/// Reference-panel scenarios, not measurements or MacBook power specifications.
/// Published full-white 200-nit mini-LED measurement and full-duty LED backlight
/// specification. No automatic model matching or keyboard/GPU savings claimed.
enum EnergyReference: Int, CaseIterable {
    case none, lcdBacklight, miniLED, lcd14, lcd15, lcd16, miniLED14, miniLED16
    var diagonal: Double {
        switch self {
        case .none: return 0
        case .lcdBacklight: return 13.3
        case .lcd14: return 14
        case .lcd15: return 15.3
        case .lcd16: return 16
        case .miniLED: return 15.6
        case .miniLED14: return 14.2
        case .miniLED16: return 16.2
        }
    }
    var isMiniLED: Bool { [.miniLED, .miniLED14, .miniLED16].contains(self) }
    var title: String {
        self == .none ? "Panel size unavailable" : String(format: "%.1f-inch %@", diagonal, isMiniLED ? "mini-LED" : "LCD")
    }
    var watts: Double? {
        guard self != .none else { return nil }
        let base = isMiniLED ? 3.45 : 2.17
        let referenceSize = isMiniLED ? 15.6 : 13.3
        return base * pow(diagonal / referenceSize, 2)
    }
    static func choices(intel: Bool) -> [Self] {
        intel ? [.none, .lcdBacklight, .lcd14, .lcd15, .lcd16] : [.none, .lcdBacklight, .miniLED14, .lcd15, .miniLED, .miniLED16]
    }
    static func recommended(diagonal: Double, intel: Bool) -> Self {
        guard diagonal.isFinite, (11...18).contains(diagonal) else { return .none }
        // Size is only an estimate selector, never a hardware eligibility guard.
        let candidates: [Self] = intel ? [.lcdBacklight, .lcd14, .lcd15, .lcd16] : [.lcdBacklight, .miniLED14, .lcd15, .miniLED16]
        return candidates.min { abs($0.diagonal - diagonal) < abs($1.diagonal - diagonal) } ?? .none
    }
    func wattHours(seconds: Double) -> Double? {
        guard let watts, seconds.isFinite, seconds >= 0 else { return nil }
        return seconds / 3600 * watts
    }
}
