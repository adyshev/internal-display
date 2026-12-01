import AppKit
import Carbon

struct Shortcut: Codable, Equatable {
    let key: UInt32
    let modifiers: UInt32
    let label: String
    static let standard = Shortcut(key: UInt32(kVK_ANSI_B), modifiers: UInt32(controlKey | optionKey | shiftKey | cmdKey), label: "B")
    var valid: Bool {
        let allowed = UInt32(controlKey | optionKey | cmdKey | shiftKey)
        return key < 128 && key != UInt32(kVK_Escape) && !label.isEmpty && label.count <= 12
            && modifiers & ~allowed == 0 && modifiers & UInt32(controlKey | optionKey | cmdKey) != 0
    }
    var description: String {
        [(UInt32(controlKey), "⌃"), (UInt32(optionKey), "⌥"), (UInt32(shiftKey), "⇧"), (UInt32(cmdKey), "⌘")]
            .filter { modifiers & $0.0 != 0 }.map { $0.1 }.joined() + label
    }
    static func from(_ event: NSEvent) -> Shortcut? {
        var modifiers: UInt32 = 0
        for (flag, value): (NSEvent.ModifierFlags, Int) in [(.control, controlKey), (.option, optionKey), (.shift, shiftKey), (.command, cmdKey)] {
            if event.modifierFlags.contains(flag) { modifiers |= UInt32(value) }
        }
        let special: [UInt16: String] = [36: "↩", 48: "⇥", 49: "Space", 51: "⌫", 117: "⌦", 123: "←", 124: "→", 125: "↓", 126: "↑"]
        let functionKeys: [UInt16: String] = [122:"F1",120:"F2",99:"F3",118:"F4",96:"F5",97:"F6",98:"F7",100:"F8",101:"F9",109:"F10",103:"F11",111:"F12"]
        let label = special[event.keyCode] ?? functionKeys[event.keyCode] ?? (event.charactersIgnoringModifiers ?? "").uppercased()
        let value = Shortcut(key: UInt32(event.keyCode), modifiers: modifiers, label: label)
        return value.valid ? value : nil
    }
}

enum DisplayState {
    case on, off, unavailable
    var actionTitle: String {
        switch self { case .on: return "Turn Off"; case .off: return "Turn On"; case .unavailable: return "Display Unavailable" }
    }
}

struct StartupPolicy {
    static func shouldTurnOff(loginLaunch: Bool, loginEnabled: Bool, turnOffEnabled: Bool, internalOn: Bool, externalOnline: Bool, launchReady: Bool, sessionReady: Bool, recoveryReady: Bool) -> Bool {
        loginLaunch && loginEnabled && turnOffEnabled && internalOn && externalOnline && launchReady && sessionReady && recoveryReady
    }
}

struct NoExternalWarning {
    static let preferenceKey = "warnWithoutExternal"
    let defaults: UserDefaults

    var isEnabled: Bool {
        get { defaults.object(forKey: Self.preferenceKey) == nil || defaults.bool(forKey: Self.preferenceKey) }
        nonmutating set { defaults.set(newValue, forKey: Self.preferenceKey) }
    }

    func accepted(doNotShowAgain: Bool) {
        if doNotShowAgain { isEnabled = false }
    }

    static func message(shortcut: Shortcut) -> String {
        "No external display is active.\nYour screen and keyboard backlight will go dark.\n\nTo turn them back on, press:\n\(shortcut.description)\n\nYour Mac will keep working."
    }
}

// A template vector glyph: macOS supplies light/dark/highlight colors.
func displayIcon(_ state: DisplayState, size: CGFloat = 18) -> NSImage {
    // An 18-point template image with a compact laptop silhouette. Leave vertical
    // breathing room like the neighbouring macOS menu extras; no monitor stand.
    let image = NSImage(size: NSSize(width: size, height: size), flipped: false) { rect in
        let transform = NSAffineTransform()
        transform.scale(by: rect.width / 20)
        transform.concat()
        NSColor.black.setStroke()
        NSColor.black.setFill()
        let frame = NSBezierPath(roundedRect: NSRect(x: 3, y: 6, width: 14, height: 10), xRadius: 1.4, yRadius: 1.4)
        frame.lineWidth = 1.25
        frame.stroke()
        let base = NSBezierPath()
        base.lineWidth = 1.25
        base.lineJoinStyle = .round
        base.move(to: NSPoint(x: 3, y: 6))
        base.line(to: NSPoint(x: 1, y: 3.8))
        base.curve(to: NSPoint(x: 3, y: 3.2), controlPoint1: NSPoint(x: 1.3, y: 3.3), controlPoint2: NSPoint(x: 2, y: 3.2))
        base.line(to: NSPoint(x: 17, y: 3.2))
        base.curve(to: NSPoint(x: 19, y: 3.8), controlPoint1: NSPoint(x: 18, y: 3.2), controlPoint2: NSPoint(x: 18.7, y: 3.3))
        base.line(to: NSPoint(x: 17, y: 6))
        base.stroke()
        let eye = NSBezierPath()
        eye.lineWidth = 1.1
        eye.lineCapStyle = .round
        eye.move(to: NSPoint(x: 6.2, y: 11))
        if state == .on {
            eye.curve(to: NSPoint(x: 13.8, y: 11), controlPoint1: NSPoint(x: 8.3, y: 14.2), controlPoint2: NSPoint(x: 11.7, y: 14.2))
            eye.curve(to: NSPoint(x: 6.2, y: 11), controlPoint1: NSPoint(x: 11.7, y: 7.8), controlPoint2: NSPoint(x: 8.3, y: 7.8))
            eye.stroke()
            NSBezierPath(ovalIn: NSRect(x: 9, y: 10, width: 2, height: 2)).fill()
        } else if state == .off {
            eye.curve(to: NSPoint(x: 13.8, y: 11), controlPoint1: NSPoint(x: 8.3, y: 8.2), controlPoint2: NSPoint(x: 11.7, y: 8.2))
            eye.stroke()
        } else {
            eye.move(to: NSPoint(x: 7.5, y: 11)); eye.line(to: NSPoint(x: 12.5, y: 11)); eye.stroke()
        }
        return true
    }
    image.isTemplate = true
    image.accessibilityDescription = "Built-in display \(state == .on ? "on" : state == .off ? "off" : "unavailable")"
    return image
}

// Local state feedback, driven by transitions rather than polling or notifications.
enum FeedbackState { case on, off, recovery, unavailable }
struct StatusFeedbackPolicy {
    private var previous: FeedbackState?
    mutating func transition(to state: FeedbackState, enabled: Bool) -> String? {
        let old = previous
        previous = state
        guard enabled, let old, old != state else { return nil }
        switch state {
        case .off:
            #if arch(x86_64)
            return "Built-in display dimmed"
            #else
            return "Built-in display off"
            #endif
        case .recovery: return "Restoration needs attention. Use Restore Built-in Display."
        case .on where old == .off || old == .recovery: return "Built-in display restored"
        default: return nil
        }
    }
}

final class StatusFeedback {
    private(set) var panel: NSPanel?
    private var dismissal: DispatchWorkItem?
    private let present: (NSPanel) -> Void
    private let screenFrame: () -> NSRect?
    init(present: @escaping (NSPanel) -> Void = { $0.orderFrontRegardless() },
         screenFrame: @escaping () -> NSRect? = {
             (NSScreen.screens.first(where: { screen in
                 guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? CGDirectDisplayID else { return false }
                 return CGDisplayIsBuiltin(id) == 0
             }) ?? NSScreen.main)?.visibleFrame
         }) { self.present = present; self.screenFrame = screenFrame }
    func dismiss() {
        dismissal?.cancel(); dismissal = nil
        panel?.close(); panel = nil
    }
    func show(_ message: String) {
        dismiss()
        guard NSApp != nil, let screen = screenFrame() else { return }
        let label = NSTextField(wrappingLabelWithString: message)
        label.font = .systemFont(ofSize: 13, weight: .medium)
        label.textColor = .labelColor
        label.alignment = .center
        let width = min(340, screen.width - 32)
        let textWidth = width - 48
        label.preferredMaxLayoutWidth = textWidth
        let textHeight = ceil(label.cell!.cellSize(forBounds: NSRect(x: 0, y: 0, width: textWidth, height: 1000)).height)
        let height = max(56, textHeight + 32)
        label.frame = NSRect(x: 24, y: (height - textHeight) / 2, width: textWidth, height: textHeight)
        let panel = NSPanel(contentRect: NSRect(x: screen.midX - width / 2, y: screen.maxY - height - 20, width: width, height: height),
                            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.isReleasedWhenClosed = false
        panel.level = .floating
        panel.hidesOnDeactivate = false
        panel.ignoresMouseEvents = true
        panel.backgroundColor = .clear
        panel.isOpaque = false
        panel.hasShadow = true
        let content = NSView(frame: NSRect(x: 0, y: 0, width: width, height: height))
        let background = NSVisualEffectView(frame: content.bounds)
        let reduceTransparency = NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency
        background.material = reduceTransparency ? .windowBackground : .popover
        background.alphaValue = reduceTransparency ? 1 : 0.82
        background.blendingMode = .behindWindow
        background.state = .active
        background.wantsLayer = true
        background.layer?.cornerRadius = 14
        background.layer?.masksToBounds = true
        content.addSubview(background)
        content.addSubview(label)
        panel.contentView = content
        panel.setAccessibilityLabel(message)
        self.panel = panel
        present(panel)
        NSAccessibility.post(element: panel, notification: .announcementRequested,
                             userInfo: [.announcement: message, .priority: NSAccessibilityPriorityLevel.medium.rawValue])
        let task = DispatchWorkItem { [weak self] in self?.dismiss() }
        dismissal = task
        DispatchQueue.main.asyncAfter(deadline: .now() + 4, execute: task)
    }
    deinit { dismissal?.cancel() }
}
