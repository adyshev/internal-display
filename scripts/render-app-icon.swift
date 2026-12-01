import AppKit

// Original vector artwork. Rendered locally at every native ICNS resolution;
// no screenshots, external artwork, fonts or machine-specific content.
func color(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: r, green: g, blue: b, alpha: a)
}
func rounded(_ rect: NSRect, _ radius: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
}
func artwork() {
    let tile = rounded(NSRect(x: 64, y: 64, width: 896, height: 896), 202)
    NSGraphicsContext.saveGraphicsState()
    let shadow = NSShadow(); shadow.shadowColor = color(0.02, 0.07, 0.13, 0.28)
    shadow.shadowBlurRadius = 22; shadow.shadowOffset = NSSize(width: 0, height: -12); shadow.set()
    color(0.05, 0.12, 0.19).setFill(); tile.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(colors: [color(0.12, 0.29, 0.38), color(0.045, 0.105, 0.18), color(0.025, 0.055, 0.11)])!.draw(in: tile, angle: -70)
    color(0.6, 0.85, 0.94, 0.24).setStroke(); tile.lineWidth = 2; tile.stroke()

    let bezel = rounded(NSRect(x: 204, y: 345, width: 616, height: 416), 45)
    NSGraphicsContext.saveGraphicsState()
    let screenShadow = NSShadow(); screenShadow.shadowColor = color(0, 0, 0, 0.5)
    screenShadow.shadowBlurRadius = 32; screenShadow.shadowOffset = NSSize(width: 0, height: -20); screenShadow.set()
    color(0.5, 0.7, 0.76).setFill(); bezel.fill()
    NSGraphicsContext.restoreGraphicsState()
    NSGradient(colors: [color(0.76, 0.89, 0.94), color(0.35, 0.53, 0.62)])!.draw(in: bezel, angle: -90)
    let screen = rounded(NSRect(x: 225, y: 366, width: 574, height: 374), 26)
    NSGradient(colors: [color(0.035, 0.10, 0.16), color(0.012, 0.035, 0.065)])!.draw(in: screen, angle: -90)

    // A single luminous power mark reads clearly even in System Settings rows.
    let power = NSBezierPath()
    power.appendArc(withCenter: NSPoint(x: 512, y: 550), radius: 96, startAngle: 55, endAngle: 125, clockwise: true)
    power.lineWidth = 28; power.lineCapStyle = .round
    let stem = NSBezierPath(); stem.move(to: NSPoint(x: 512, y: 675)); stem.line(to: NSPoint(x: 512, y: 565))
    stem.lineWidth = 28; stem.lineCapStyle = .round
    NSGraphicsContext.saveGraphicsState()
    let glow = NSShadow(); glow.shadowColor = color(0.1, 0.85, 0.9, 0.65)
    glow.shadowBlurRadius = 34; glow.shadowOffset = .zero; glow.set()
    color(0.28, 0.94, 0.91).setStroke(); power.stroke(); stem.stroke()
    NSGraphicsContext.restoreGraphicsState()
    color(0.52, 1, 0.95).setStroke(); power.stroke(); stem.stroke()

    let base = NSBezierPath()
    base.move(to: NSPoint(x: 204, y: 347)); base.line(to: NSPoint(x: 820, y: 347))
    base.line(to: NSPoint(x: 875, y: 279))
    base.curve(to: NSPoint(x: 846, y: 253), controlPoint1: NSPoint(x: 876, y: 262), controlPoint2: NSPoint(x: 865, y: 253))
    base.line(to: NSPoint(x: 178, y: 253))
    base.curve(to: NSPoint(x: 149, y: 279), controlPoint1: NSPoint(x: 159, y: 253), controlPoint2: NSPoint(x: 148, y: 262))
    base.close()
    NSGradient(colors: [color(0.8, 0.91, 0.95), color(0.42, 0.61, 0.69)])!.draw(in: base, angle: -90)
    color(0.13, 0.27, 0.34).setFill()
    rounded(NSRect(x: 431, y: 316, width: 162, height: 14), 7).fill()
    color(0.8, 0.95, 1, 0.65).setStroke()
    let lip = NSBezierPath(); lip.move(to: NSPoint(x: 170, y: 282)); lip.line(to: NSPoint(x: 854, y: 282)); lip.lineWidth = 2; lip.stroke()
}

let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = size * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        bitmap.size = NSSize(width: pixels, height: pixels)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
        let transform = NSAffineTransform(); transform.scale(by: CGFloat(pixels) / 1024); transform.concat()
        artwork()
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(size)x\(size)\(scale == 2 ? "@2x" : "").png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(name))
    }
}
