// Offline rendering only. Does not launch AppDelegate, show a window, read user
// preferences, register shortcuts or execute display/keyboard helpers.
import AppKit

@main
enum RenderWarning {
    static func main() throws {
        guard CommandLine.arguments.count == 2 else {
            fputs("Usage: render-warning <output-directory>\n", stderr)
            exit(2)
        }
        let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
        NSApplication.shared.setActivationPolicy(.prohibited)
        let longShortcut = Shortcut(key: 0, modifiers: Shortcut.standard.modifiers, label: "WWWWWWWWWWWW")
        for (name, appearance, shortcut): (String, NSAppearance.Name, Shortcut) in [
            ("light", .aqua, .standard), ("dark", .darkAqua, .standard),
            ("long-shortcut", .aqua, longShortcut)
        ] {
            let panel = NoExternalWarningPanel(shortcut: shortcut)
            let theme = NSAppearance(named: appearance)!
            panel.appearance = theme
            let content = panel.contentView!
            content.layoutSubtreeIfNeeded()
            let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil,
                pixelsWide: Int(content.bounds.width) * 2, pixelsHigh: Int(content.bounds.height) * 2,
                bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
            bitmap.size = content.bounds.size
            let context = NSGraphicsContext(bitmapImageRep: bitmap)!
            theme.performAsCurrentDrawingAppearance {
                NSGraphicsContext.saveGraphicsState()
                NSGraphicsContext.current = context
                NSColor.windowBackgroundColor.setFill()
                content.bounds.fill()
                content.displayIgnoringOpacity(content.bounds, in: context)
                NSGraphicsContext.restoreGraphicsState()
            }
            guard let png = bitmap.representation(using: .png, properties: [:]) else {
                throw NSError(domain: "RenderWarning", code: 1)
            }
            try png.write(to: output.appendingPathComponent(name + ".png"))
            print("Rendered \(name): \(bitmap.pixelsWide)×\(bitmap.pixelsHigh)")
        }
    }
}
