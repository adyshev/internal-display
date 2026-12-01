import AppKit

// Offline native-window artwork with synthetic totals. No app delegate or helpers.
@main struct StatisticsRenderer {
    static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let suite = "local.internaldisplay.synthetic.statistics"
        let defaults = UserDefaults(suiteName: suite)!
        defaults.removePersistentDomain(forName: suite)
        defer { defaults.removePersistentDomain(forName: suite) }
        let formatter = DateFormatter()
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.dateFormat = "yyyy-MM-dd"
        defaults.set([formatter.string(from: Date()): 18300.0], forKey: DisplayStatistics.storageKey)
        let controller = StatisticsWindow(statistics: DisplayStatistics(defaults: defaults))
        controller.selectReference(.miniLED14)
        let window = controller.window!
        let output = URL(fileURLWithPath: CommandLine.arguments[1])
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
        for (name, appearance) in [("light", NSAppearance.Name.aqua), ("dark", .darkAqua)] {
            window.appearance = NSAppearance(named: appearance)
            window.contentView!.layoutSubtreeIfNeeded()
            let view = window.contentView!.superview!
            view.layoutSubtreeIfNeeded()
            let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(view.bounds.width)*4, pixelsHigh: Int(view.bounds.height)*4, bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
            bitmap.size = view.bounds.size
            let context = NSGraphicsContext(bitmapImageRep: bitmap)!
            window.appearance!.performAsCurrentDrawingAppearance {
                NSGraphicsContext.saveGraphicsState()
                NSGraphicsContext.current = context
                NSColor.windowBackgroundColor.setFill(); view.bounds.fill()
                view.displayIgnoringOpacity(view.bounds, in: context)
                NSGraphicsContext.restoreGraphicsState()
            }
            try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent("window-statistics-\(name).png"))
            print(name, bitmap.pixelsWide, bitmap.pixelsHigh)
        }
    }
}
