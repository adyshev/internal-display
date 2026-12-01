import AppKit

/// Presentation only: this panel never writes preferences or controls hardware.
final class NoExternalWarningPanel: NSPanel, NSWindowDelegate {
    private let suppression = NSButton(checkboxWithTitle: "Do not show this message next time", target: nil, action: nil)

    init(shortcut: Shortcut) {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 480, height: 380),
                   styleMask: [.titled, .closable], backing: .buffered, defer: false)
        title = "Internal Display"
        isReleasedWhenClosed = false
        hidesOnDeactivate = false
        delegate = self
        let content = contentView!
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .centerX
        stack.spacing = 20
        stack.translatesAutoresizingMaskIntoConstraints = false
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 28),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -28),
            stack.topAnchor.constraint(equalTo: content.topAnchor, constant: 28),
            stack.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -24)
        ])

        #if arch(x86_64)
        let heading = NSTextField(wrappingLabelWithString: "Dim the built-in display?")
        #else
        let heading = NSTextField(wrappingLabelWithString: "Turn off the built-in display?")
        #endif
        heading.font = .systemFont(ofSize: 21, weight: .semibold)
        heading.alignment = .center
        stack.addArrangedSubview(heading)

        let paragraph = NSMutableParagraphStyle()
        paragraph.alignment = .center
        paragraph.lineSpacing = 5
        let text = NoExternalWarning.message(shortcut: shortcut)
        let message = NSMutableAttributedString(string: text, attributes: [
            .font: NSFont.systemFont(ofSize: 13),
            .foregroundColor: NSColor.secondaryLabelColor,
            .paragraphStyle: paragraph
        ])
        let keyRange = (text as NSString).range(of: shortcut.description)
        let naturalFont = NSFont.systemFont(ofSize: 32, weight: .semibold)
        let naturalWidth = (shortcut.description as NSString).size(withAttributes: [.font: naturalFont]).width
        // Keep long custom key labels on one line without truncating recovery information.
        let fontSize = min(32, floor(32 * 400 / max(1, naturalWidth)))
        message.addAttributes([
            .font: NSFont.systemFont(ofSize: fontSize, weight: .semibold),
            .foregroundColor: NSColor.labelColor
        ], range: keyRange)
        let description = NSTextField(wrappingLabelWithString: "")
        description.attributedStringValue = message
        description.preferredMaxLayoutWidth = 424
        stack.addArrangedSubview(description)

        suppression.state = .off
        stack.addArrangedSubview(suppression)
        let buttons = NSStackView()
        buttons.orientation = .horizontal
        buttons.spacing = 12
        let cancel = NSButton(title: "Cancel", target: self, action: #selector(cancelClicked))
        cancel.bezelStyle = .rounded
        cancel.keyEquivalent = "\r" // Return remains the safe default.
        let agree = NSButton(title: "I Agree", target: self, action: #selector(agreeClicked))
        agree.bezelStyle = .rounded
        buttons.addArrangedSubview(cancel)
        buttons.addArrangedSubview(agree)
        stack.addArrangedSubview(buttons)
        for view in [heading, description] {
            view.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
        }
        for button in [cancel, agree] {
            button.widthAnchor.constraint(equalToConstant: 100).isActive = true
        }
        content.layoutSubtreeIfNeeded()
        setContentSize(NSSize(width: 480, height: stack.fittingSize.height + 52))
        content.layoutSubtreeIfNeeded()
        initialFirstResponder = cancel
    }

    func runConsentModal(on screen: NSScreen?) -> (accepted: Bool, doNotShowAgain: Bool) {
        suppression.state = .off
        if let screen {
            let visible = screen.visibleFrame
            setFrameOrigin(NSPoint(x: visible.midX - frame.width / 2, y: visible.midY - frame.height / 2))
        } else { center() }
        NSApp.activate(ignoringOtherApps: true)
        defer { orderOut(nil) }
        let response = NSApp.runModal(for: self)
        return (response == .OK, response == .OK && suppression.state == .on)
    }

    func cancelConsent() {
        if NSApp.modalWindow === self { NSApp.abortModal() }
        orderOut(nil)
    }
    @objc private func agreeClicked() { NSApp.stopModal(withCode: .OK) }
    @objc private func cancelClicked() { NSApp.stopModal(withCode: .cancel) }
    override func cancelOperation(_ sender: Any?) { cancelClicked() }
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        cancelClicked()
        orderOut(nil)
        return false
    }
}
