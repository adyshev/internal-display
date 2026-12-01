import AppKit
import CoreGraphics

/// Native AppKit controls, shared typography with Settings, content-sized height.
final class StatisticsWindow: NSWindowController {
    var openBugURL: (URL) -> Bool = { NSWorkspace.shared.open($0) }
    private let stack = NSStackView()
    private let estimateNote = NSTextField(wrappingLabelWithString: "")
    private var reference: EnergyReference = .none
    private var values: [NSTextField] = []
    private var energyValues: [NSTextField] = []
    private let statistics: DisplayStatistics
    private let contentWidth: CGFloat = 540

    init(statistics: DisplayStatistics) {
        self.statistics = statistics
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 540, height: 400),
                              styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "About Internal Display"
        window.isReleasedWhenClosed = false
        super.init(window: window)
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false
        window.contentView!.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor, constant: 24),
            stack.widthAnchor.constraint(equalToConstant: contentWidth - 48),
            stack.topAnchor.constraint(equalTo: window.contentView!.topAnchor, constant: 24)
        ])
        let header = NSStackView()
        header.orientation = .horizontal
        header.alignment = .centerY
        header.spacing = 18
        let icon = NSImageView()
        icon.image = Bundle.main.url(forResource: "AppIcon", withExtension: "icns")
            .flatMap { NSImage(contentsOf: $0) }
            ?? NSImage(named: NSImage.applicationIconName)
        icon.imageScaling = .scaleProportionallyUpOrDown
        icon.setAccessibilityLabel("Internal Display icon")
        icon.widthAnchor.constraint(equalToConstant: 72).isActive = true
        icon.heightAnchor.constraint(equalToConstant: 72).isActive = true
        let identity = NSStackView()
        identity.orientation = .vertical
        identity.alignment = .leading
        identity.spacing = 6
        identity.addArrangedSubview(text("Internal Display", size: 22, weight: .semibold))
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
        identity.addArrangedSubview(text(version.map { "Version \($0) · Beta" } ?? "Local Beta", secondary: true))
        let website = NSButton(title: "display.heet.me ↗", target: self, action: #selector(openWebsite))
        website.isBordered = false
        website.contentTintColor = .linkColor
        website.font = .systemFont(ofSize: 13)
        website.setAccessibilityLabel("Visit the Internal Display website")
        let links = NSStackView()
        links.orientation = .horizontal
        links.spacing = 12
        links.addArrangedSubview(website)
        let privacy = NSButton(title: "Privacy…", target: self, action: #selector(showPrivacy))
        privacy.isBordered = false
        privacy.contentTintColor = .linkColor
        privacy.font = .systemFont(ofSize: 13)
        links.addArrangedSubview(privacy)
        let report = NSButton(title: "Report Issue", target: self, action: #selector(reportIssue))
        report.isBordered = false
        report.contentTintColor = .linkColor
        report.font = .systemFont(ofSize: 13)
        report.toolTip = "Open the public GitHub bug form in your browser. A GitHub account is required."
        links.addArrangedSubview(report)
        identity.addArrangedSubview(links)
        header.addArrangedSubview(icon)
        header.addArrangedSubview(identity)
        stack.addArrangedSubview(header)
        let description = text("Control your built-in display and keyboard backlight from the menu bar or a keyboard shortcut.", secondary: true)
        stack.addArrangedSubview(description)
        description.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        #if arch(x86_64)
        let compatibility = text("Intel preview · Brightness dimming only. Hardware compatibility is unverified.", secondary: true)
        stack.addArrangedSubview(compatibility)
        compatibility.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        #endif
        separator()
        #if arch(x86_64)
        let heading = text("Built-in display dimmed time", size: 13, weight: .semibold)
        #else
        let heading = text("Built-in display off time", size: 13, weight: .semibold)
        #endif
        stack.addArrangedSubview(heading)

        for (index, title) in ["Today", "This month", "This year", "All time"].enumerated() {
            let row = NSStackView()
            row.orientation = .horizontal
            row.alignment = .centerY
            row.spacing = 16
            let name = text(title)
            let value = text("0 min", size: 13, weight: .semibold)
            value.font = .monospacedDigitSystemFont(ofSize: 13, weight: .semibold)
            value.alignment = .right
            let energy = text("", secondary: true)
            energy.font = .monospacedDigitSystemFont(ofSize: 13, weight: .regular)
            energy.alignment = .right
            energy.widthAnchor.constraint(equalToConstant: 100).isActive = true
            energy.isHidden = true
            row.addArrangedSubview(name)
            row.addArrangedSubview(NSView())
            row.addArrangedSubview(value)
            row.addArrangedSubview(energy)
            value.setContentCompressionResistancePriority(.required, for: .horizontal)
            stack.addArrangedSubview(row)
            row.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
            row.heightAnchor.constraint(greaterThanOrEqualToConstant: 30).isActive = true
            values.append(value)
            energyValues.append(energy)
            if index < 3 { separator() }
        }
        separator()
        estimateNote.font = .systemFont(ofSize: 12)
        estimateNote.textColor = .secondaryLabelColor
        estimateNote.preferredMaxLayoutWidth = contentWidth - 48
        stack.addArrangedSubview(estimateNote)
        estimateNote.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        selectReference(automaticReference())
        window.center()
    }
    required init?(coder: NSCoder) { fatalError("init(coder:) is unavailable") }
    private func text(_ value: String, size: CGFloat = 13, weight: NSFont.Weight = .regular, secondary: Bool = false) -> NSTextField {
        let field = NSTextField(wrappingLabelWithString: value)
        field.font = .systemFont(ofSize: secondary ? 12 : size, weight: weight)
        field.textColor = secondary ? .secondaryLabelColor : .labelColor
        field.preferredMaxLayoutWidth = contentWidth - 48
        return field
    }
    private func separator() {
        let line = NSBox(); line.boxType = .separator
        stack.addArrangedSubview(line)
        line.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
    }
    @objc private func reportIssue() {
        _ = openBugURL(BugReporting.issueURL)
    }
    @objc private func openWebsite() {
        NSWorkspace.shared.open(URL(string: "https://display.heet.me")!)
    }
    @objc private func showPrivacy() {
        let alert = NSAlert()
        alert.messageText = "Internal Display privacy"
        alert.informativeText = BugReporting.privacyNotice
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }
    private func automaticReference() -> EnergyReference {
        var ids = [CGDirectDisplayID](repeating: 0, count: 32)
        var count: UInt32 = 0
        guard CGGetOnlineDisplayList(32, &ids, &count) == .success, count < 32 else { return .none }
        let builtIn = ids.prefix(Int(count)).filter { CGDisplayIsBuiltin($0) != 0 }
        guard builtIn.count == 1, let id = builtIn.first else { return .none }
        let mm = CGDisplayScreenSize(id)
        guard mm.width > 0, mm.height > 0 else { return .none }
        let diagonal = hypot(mm.width, mm.height) / 25.4
        #if arch(x86_64)
        return .recommended(diagonal: diagonal, intel: true)
        #else
        return .recommended(diagonal: diagonal, intel: false)
        #endif
    }
    // Also used by offline previews; never starts a hardware session.
    func selectReference(_ value: EnergyReference) {
        reference = value
        refresh()
    }
    func refresh() {
        estimateNote.stringValue = "Energy savings are approximate and vary with screen brightness and use."
        for (index, seconds) in statistics.totals().enumerated() {
            values[index].stringValue = seconds < 1 ? "0 min" : DisplayStatistics.duration(seconds)
            let field = energyValues[index]
            field.isHidden = reference == .none
            if let wh = reference.wattHours(seconds: seconds) {
                field.stringValue = wh < 1000 ? String(format: "≈ %.1f Wh", wh) : String(format: "≈ %.2f kWh", wh / 1000)
            }
        }
        guard let window else { return }
        window.contentView?.layoutSubtreeIfNeeded()
        let height = ceil(stack.fittingSize.height + 48)
        if abs(window.contentLayoutRect.height - height) > 1 {
            let top = window.frame.maxY
            window.setContentSize(NSSize(width: contentWidth, height: height))
            window.setFrameOrigin(NSPoint(x: window.frame.minX, y: top - window.frame.height))
        }
    }
}
