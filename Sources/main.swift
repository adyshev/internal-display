import AppKit
import Carbon
import IOKit.pwr_mgt
import ServiceManagement

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuDelegate, NSWindowDelegate {
    var startupDisplayProbe: () -> StartupDisplayAvailability = StartupDisplayAvailability.detect
    var startupDisplayAvailability: StartupDisplayAvailability = .available
    var displays: Displays!
    var status: NSStatusItem!
    var powerItem: NSMenuItem!
    var hotKey: EventHotKeyRef?
    var handler: EventHandlerRef?
    var panelSession: PanelPowerSession!
    var assertion: IOPMAssertionID = 0
    var holdingAwake = false
    var keyboardProcess: Process?
    var keyboardInput: Pipe?
    var keyboardOriginal: (identifier: String, brightness: String)?
    var keyboardRecoveryNeeded = false
    var keyboardRecoveries: [Process] = []

    var monitor: Timer?
    var changing = false
    var actionGeneration: UInt = 0
    var pendingWarning: NoExternalWarningPanel?
    var state: DisplayState = .unavailable
    var shortcut = Shortcut.standard
    let defaults: UserDefaults
    lazy var statistics = DisplayStatistics(defaults: defaults)
    var statisticsWindow: StatisticsWindow?
    var settingsWindow: NSWindow?
    var settingsStack: NSStackView?
    var launchButton: NSButton!
    var offButton: NSButton!
    var warningButton: NSButton!
    var feedbackButton: NSButton!
    var statusFeedbackEnabled: Bool { (defaults.object(forKey: "showStatusFeedback") as? Bool) ?? true }
    var feedbackPolicy = StatusFeedbackPolicy()
    let statusFeedback = StatusFeedback()
    var recordButton: NSButton!
    var shortcutHint: NSTextField!
    var loginHint: NSTextField!
    var keyMonitor: Any?
    var launchReady = false
    var shuttingDown = false
    var loginLaunch = false
    var startupDeadline: Date?
    lazy var betaUpdater = BetaUpdater(defaults: defaults)
    var updateChecksButton: NSButton!
    var updateInstallsButton: NSButton!
    var updateHint: NSTextField!
    var updateMenuItem: NSMenuItem?
    var keyboardPreparation: KeyboardPreparation = .unknown
    var openBugURL: (URL) -> Bool = { NSWorkspace.shared.open($0) }
    var updateLaunch = false
    var userQuitRequested = false
    let icons: [NSImage] = [displayIcon(.on), displayIcon(.off), displayIcon(.unavailable)]
    var noExternalWarning: NoExternalWarning { NoExternalWarning(defaults: defaults) }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        super.init()
    }

    func isLoginEvent() -> Bool {
        guard let event = NSAppleEventManager.shared().currentAppleEvent,
              event.eventID == AEEventID(kAEOpenApplication) else { return false }
        return event.paramDescriptor(forKeyword: AEKeyword(keyAEPropData))?.enumCodeValue == OSType(keyAELaunchedAsLogInItem)
    }

    func applicationWillFinishLaunching(_ notification: Notification) {
        startupDisplayAvailability = startupDisplayProbe()
        guard startupDisplayAvailability == .available else { return }
        BugReporting.discardLegacyRetry(defaults: defaults)
        updateLaunch = UpdateLaunch.consume(defaults)
        loginLaunch = !updateLaunch && isLoginEvent()
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        guard startupDisplayAvailability == .available else {
            let alert = NSAlert()
            alert.alertStyle = .informational
            alert.messageText = "Internal Display isn’t available on this Mac"
            alert.informativeText = startupDisplayAvailability.message
            alert.addButton(withTitle: "Quit")
            NSApp.activate(ignoringOtherApps: true)
            alert.runModal()
            NSApp.terminate(nil)
            return
        }
        loginLaunch = !updateLaunch && (loginLaunch || isLoginEvent())
        if let data = defaults.data(forKey: "shortcut"), let saved = try? JSONDecoder().decode(Shortcut.self, from: data), saved.valid { shortcut = saved }
        do {
            displays = try Displays()
            guard let executable = Bundle.main.executableURL else { throw Failure("Application location is unavailable.") }
            panelSession = PanelPowerSession(helperURL: executable.deletingLastPathComponent().appendingPathComponent("PanelPower"))
            panelSession.onSessionEnded = { [weak self] error in
                guard let self else { return }
                self.statistics.end()
                self.startupDeadline = nil
                self.releaseAwake()
                var failure = error
                do { try self.restoreKeyboard() } catch { if failure == nil { failure = error } }
                self.refresh()
                if let failure { self.show(failure) }
            }
            var type = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
            let result = InstallEventHandler(GetApplicationEventTarget(), { _, _, context in
                guard let context else { return OSStatus(eventNotHandledErr) }
                Unmanaged<AppDelegate>.fromOpaque(context).takeUnretainedValue().toggle()
                return noErr
            }, 1, &type, Unmanaged.passUnretained(self).toOpaque(), &handler)
            guard result == noErr else { throw Failure("Cannot register keyboard handler.") }
            status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
            let menu = NSMenu()
            menu.autoenablesItems = false
            menu.delegate = self
            powerItem = menu.addItem(withTitle: "Turn Off", action: #selector(toggle), keyEquivalent: "")
            powerItem.target = self
            menu.addItem(.separator())
            for (title, action) in [("Settings…", #selector(showSettings)), ("About Internal Display", #selector(showAbout))] {
                let item = menu.addItem(withTitle: title, action: action, keyEquivalent: "")
                item.target = self
            }
            menu.addItem(.separator())
            let quit = menu.addItem(withTitle: "Quit", action: #selector(quit), keyEquivalent: "")
            quit.target = self
            status.menu = menu
            updateMenuItem = menu.insertItem(withTitle: "Check for Updates…", action: #selector(checkUpdates), keyEquivalent: "", at: 2)
            updateMenuItem?.target = self
            let report = menu.insertItem(withTitle: "Report a bug", action: #selector(reportBug), keyEquivalent: "", at: 3)
            report.target = self
            betaUpdater.safety = { [weak self] in self?.updateSafety ?? UpdateSafety(recovering: true) }
            betaUpdater.prepare = { [weak self] in
                guard let self, self.updateSafety.safe, self.hotKey != nil,
                      (try? self.panelSession.check(allowNoExternal: true)) != nil else { return false }
                self.startupDeadline = nil
                return true
            }
            betaUpdater.locallyEligible = { [weak self] in
                guard let self, !self.changing else { return false }
                return (try? self.panelSession.check(allowNoExternal: true)) != nil
            }
            betaUpdater.changed = { [weak self] in self?.updateSettings(); self?.refreshUpdateMenu() }
            betaUpdater.start()
            refresh()
            // Leave the menu usable even when another app owns the saved shortcut.
            do { try registerShortcut(shortcut) } catch { show(error) }
            let center = NSWorkspace.shared.notificationCenter
            center.addObserver(self, selector: #selector(refreshAfterWake), name: NSWorkspace.screensDidWakeNotification, object: nil)
            center.addObserver(self, selector: #selector(restoreFromMenu), name: NSWorkspace.didWakeNotification, object: nil)
            center.addObserver(self, selector: #selector(restoreFromMenu), name: NSWorkspace.sessionDidResignActiveNotification, object: nil)
            center.addObserver(self, selector: #selector(restoreFromMenu), name: NSWorkspace.willSleepNotification, object: nil)
            center.addObserver(self, selector: #selector(systemWillPowerOff), name: NSWorkspace.willPowerOffNotification, object: nil)
            monitor = Timer(timeInterval: 2, repeats: true) { [weak self] _ in self?.tick() }
            monitor?.tolerance = 0.2 // Coalesce maintenance wakeups; session guardians keep their own deadlines.
            RunLoop.main.add(monitor!, forMode: .common)
            // Session ownership is deliberately never inferred from CG online
            // state or persisted across launches. A previous guardian restores
            // on parent EOF; manual launch never sends a new OFF request.
            launchReady = hotKey != nil && handler != nil && !shuttingDown
            if launchReady && loginLaunch && defaults.bool(forKey: "turnOffAtLogin") && LoginSupport.status == .enabled {
                startupDeadline = Date().addingTimeInterval(30)
            }
            if !loginLaunch && !defaults.bool(forKey: "hasSeenSettings") {
                showSettings()
                defaults.set(true, forKey: "hasSeenSettings")
            }
        } catch { show(error); NSApp.terminate(nil) }
    }

    func registerShortcut(_ value: Shortcut) throws {
        guard value.valid else { throw Failure("Use Command, Control or Option with a key.") }
        var reference: EventHotKeyRef?
        let result = RegisterEventHotKey(value.key, value.modifiers, EventHotKeyID(signature: 0x49445350, id: 1),
                                        GetApplicationEventTarget(), 0, &reference)
        guard result == noErr else { throw Failure("Shortcut \(value.description) is unavailable. Choose another combination.") }
        hotKey = reference
    }
    func unregisterShortcut() { if let hotKey { UnregisterEventHotKey(hotKey) }; hotKey = nil }

    func helperURL(_ name: String) throws -> URL {
        guard let executable = Bundle.main.executableURL else { throw Failure("Application location is unavailable.") }
        return executable.deletingLastPathComponent().appendingPathComponent(name)
    }

    // A bounded framed read handles a READY split across several pipe writes.
    func helperLine(_ handle: FileHandle, timeout: TimeInterval = 2) throws -> String {
        let deadline = ProcessInfo.processInfo.systemUptime + timeout
        var data = Data()
        while ProcessInfo.processInfo.systemUptime < deadline {
            var descriptor = pollfd(fd: handle.fileDescriptor, events: Int16(POLLIN | POLLHUP), revents: 0)
            let remaining = max(1, Int32((deadline - ProcessInfo.processInfo.systemUptime) * 1000))
            let result = poll(&descriptor, 1, remaining)
            if result < 0 && errno == EINTR { continue }
            guard result > 0, descriptor.revents & Int16(POLLIN | POLLHUP) != 0,
                  descriptor.revents & Int16(POLLERR | POLLNVAL) == 0 else { break }
            let chunk = handle.availableData
            guard !chunk.isEmpty else { break }
            data.append(chunk)
            guard data.count < 256 else { break }
            if data.contains(10) {
                guard data.last == 10, data.filter({ $0 == 10 }).count == 1,
                      let line = String(data: data.dropLast(), encoding: .utf8) else { break }
                return line
            }
        }
        throw Failure("The hardware helper did not return a valid response in time.")
    }

    func prepareKeyboard() throws {
        keyboardPreparation = .unknown
        keyboardRecoveries.removeAll { !$0.isRunning }
        guard keyboardProcess == nil, keyboardOriginal == nil, keyboardRecoveries.isEmpty else {
            throw Failure("Keyboard backlight is still restoring. Please try again shortly.")
        }
        let process = Process()
        let input = Pipe()
        let output = Pipe()
        // A later panel/recovery helper must not inherit this writer, or app
        // death would fail to deliver EOF to the keyboard restoration owner.
        for handle in [input.fileHandleForReading, input.fileHandleForWriting,
                       output.fileHandleForReading, output.fileHandleForWriting] {
            let descriptor = handle.fileDescriptor
            let flags = fcntl(descriptor, F_GETFD)
            guard flags >= 0, fcntl(descriptor, F_SETFD, flags | FD_CLOEXEC) == 0 else {
                throw Failure("Cannot isolate keyboard helper pipes.")
            }
        }
        guard fcntl(input.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1) == 0 else {
            throw Failure("Cannot protect the keyboard control pipe.")
        }
        process.executableURL = try helperURL("KeyboardBacklight")
        process.arguments = ["--managed"]
        process.standardInput = input
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        process.terminationHandler = { [weak self] child in
            DispatchQueue.main.async {
                guard let self, self.keyboardProcess === child else { return }
                // Any unexpected helper exit ends the entire owned session.
                // Normal synchronous restoration clears this identity first.
                do { try self.restore() } catch { self.show(error) }
                if child.terminationStatus != 0 {
                    self.show(Failure("Keyboard backlight control ended unexpectedly. Restoration was requested."))
                }
            }
        }
        do {
            do { try process.run() }
            catch {
                keyboardPreparation = .launchFailed
                throw Failure(keyboardPreparation.failureMessage)
            }
            input.fileHandleForReading.closeFile()
            output.fileHandleForWriting.closeFile()
            let line: String
            do { line = try helperLine(output.fileHandleForReading) }
            catch {
                keyboardPreparation = .noResponse
                throw Failure(keyboardPreparation.failureMessage)
            }
            let fields = line.split(separator: " ")
            let helperCodes: Set<KeyboardPreparation> = [.framework, .client, .enumerationAPI,
                .identityAPI, .brightnessAPI, .hardwareRead, .writeAPI, .enumeration, .identity, .brightness]
            if fields.count == 2, fields[0] == "UNAVAILABLE",
               let reason = KeyboardPreparation(rawValue: String(fields[1])), helperCodes.contains(reason) {
                keyboardPreparation = reason
                throw Failure(reason.failureMessage)
            }
            guard fields.count == 3, fields[0] == "READY",
                  let identifier = UInt64(fields[1]), identifier > 0,
                  let brightness = Float(fields[2]), brightness.isFinite, (0...1).contains(brightness),
                  process.isRunning else {
                keyboardPreparation = .invalidResponse
                throw Failure(keyboardPreparation.failureMessage)
            }
            keyboardPreparation = .ready
            keyboardOriginal = (String(identifier), String(brightness))
            keyboardProcess = process
            keyboardInput = input
            keyboardRecoveryNeeded = false
        } catch {
            input.fileHandleForWriting.closeFile()
            throw error
        }
    }
    func darkenKeyboard() throws {
        guard let input = keyboardInput else { throw Failure("Keyboard backlight session is unavailable.") }
        try input.fileHandleForWriting.write(contentsOf: Data("0".utf8))
    }
    func renewKeyboardLease() throws {
        guard panelSession.isActive, let input = keyboardInput else { return }
        try input.fileHandleForWriting.write(contentsOf: Data("K".utf8))
    }
    func restoreKeyboard() throws {
        keyboardInput?.fileHandleForWriting.closeFile()
        keyboardInput = nil
        keyboardRecoveries.removeAll { !$0.isRunning }
        guard keyboardRecoveries.isEmpty else {
            keyboardRecoveryNeeded = true
            throw Failure("Keyboard restoration is still running. Please retry shortly.")
        }
        if let child = keyboardProcess {
            let deadline = ProcessInfo.processInfo.systemUptime + 2
            while child.isRunning && ProcessInfo.processInfo.systemUptime < deadline { usleep(10_000) }
            if !child.isRunning && child.terminationReason == .exit && child.terminationStatus == 0 {
                keyboardProcess = nil
                keyboardOriginal = nil
                keyboardRecoveryNeeded = false
                return
            }
            // SIGTERM is handled as restore by the helper; never SIGKILL a
            // restoring process. Its lease also ends if this app is stalled.
            if child.isRunning { child.terminate() }
        }
        guard let original = keyboardOriginal else { keyboardProcess = nil; return }
        keyboardRecoveryNeeded = true
        let recovery = Process()
        let output = Pipe()
        recovery.executableURL = try helperURL("KeyboardBacklight")
        recovery.arguments = ["--restore", original.identifier, original.brightness]
        recovery.standardInput = FileHandle.nullDevice
        recovery.standardOutput = output
        recovery.standardError = FileHandle.nullDevice
        try recovery.run()
        // A timed-out ON-only writer may still complete later. Keep it owned
        // and refuse a new OFF until it exits; never abandon a stale restorer.
        keyboardRecoveries.append(recovery)
        output.fileHandleForWriting.closeFile()
        guard try helperLine(output.fileHandleForReading) == "RESTORED 1" else {
            throw Failure("Keyboard backlight restoration could not be confirmed. Use Turn On to retry.")
        }
        let deadline = ProcessInfo.processInfo.systemUptime + 2
        while recovery.isRunning && ProcessInfo.processInfo.systemUptime < deadline { usleep(10_000) }
        if keyboardProcess?.isRunning == true || recovery.isRunning {
            throw Failure("The previous keyboard helper is still ending. Use Turn On to retry restoration.")
        }
        guard recovery.terminationReason == .exit, recovery.terminationStatus == 0 else {
            throw Failure("Keyboard backlight restoration failed. Use Turn On to retry.")
        }
        keyboardRecoveries.removeAll { !$0.isRunning }
        keyboardProcess = nil
        keyboardOriginal = nil
        keyboardRecoveryNeeded = false
    }

    func refresh() {
        if panelSession?.requestedOff == true || panelSession?.recoveryNeeded == true || keyboardRecoveryNeeded {
            state = .off
        } else if (try? displays?.builtIn()) != nil { state = .on }
        else { state = .unavailable }
        status?.button?.image = icons[state == .on ? 0 : state == .off ? 1 : 2]
        let recovering = panelSession?.recoveryNeeded == true || keyboardRecoveryNeeded
        let statusText = recovering ? "Restoration needs attention" : state == .on ? "On" : state == .off ? "Off" : "Unavailable"
        status?.button?.toolTip = "Built-in display: \(statusText) · \(shortcut.description)"
        powerItem?.title = (panelSession?.recoveryNeeded == true || keyboardRecoveryNeeded) ? "Restore Built-in Display" : state.actionTitle
        #if arch(x86_64)
        status?.button?.toolTip = "Experimental Intel · Brightness dimming, not power off · \(shortcut.description)"
        #endif
        refreshFeedback()
        powerItem?.isEnabled = state != .unavailable && !changing && keyMonitor == nil && (state == .off || (!shuttingDown && !betaUpdater.blocksNewSession))
    }
    func refreshFeedback() {
        let recovering = panelSession?.recoveryNeeded == true || keyboardRecoveryNeeded
        let value: FeedbackState = recovering ? .recovery : state == .off ? .off : state == .on ? .on : .unavailable
        if let message = feedbackPolicy.transition(to: value, enabled: statusFeedbackEnabled) {
            #if arch(x86_64)
            statusFeedback.show(message.replacingOccurrences(of: "display off", with: "display dimmed"))
            #else
            statusFeedback.show(message)
            #endif
        }
    }
    @objc func changeFeedback() {
        defaults.set(feedbackButton.state == .on, forKey: "showStatusFeedback")
        if feedbackButton.state != .on { statusFeedback.dismiss() }
    }
    func menuNeedsUpdate(_ menu: NSMenu) { refresh() }
    @objc func refreshAfterWake() { refresh() }

    func keepAwake() throws {
        guard !holdingAwake else { return }
        let result = IOPMAssertionCreateWithName(kIOPMAssertionTypePreventUserIdleSystemSleep as CFString,
            IOPMAssertionLevel(kIOPMAssertionLevelOn), "Internal Display session" as CFString, &assertion)
        guard result == kIOReturnSuccess else { throw Failure("Cannot keep Mac awake (\(result)).") }
        holdingAwake = true
    }
    func releaseAwake() { if holdingAwake { IOPMAssertionRelease(assertion); holdingAwake = false } }

    @objc func toggle() {
        startupDeadline = nil // A manual action always cancels the startup request.
        guard !changing, keyMonitor == nil else { return }
        refresh()
        changing = true
        defer { changing = false; refresh() }
        do {
            if state == .off { try restore() }
            else if state == .on { try turnOff() }
            else { throw Failure("Built-in display unavailable.") }
        } catch { show(error) }
    }
    // nil means cancelled; false means strict external-required; true is a
    // one-action permission to start without an external. Never persist it.
    func authorizeTurnOff(manual: Bool, externalAvailable: Bool,
                          confirm: () -> (accepted: Bool, doNotShowAgain: Bool)) throws -> Bool? {
        guard keyMonitor == nil else { throw Failure("Finish recording the keyboard shortcut first.") }
        if externalAvailable { return false }
        guard manual else { throw Failure("Automatic turn-off requires an active external display.") }
        try requireRestoreShortcut()
        let generation = actionGeneration
        let recoveryShortcut = shortcut
        let recoveryHotKey = hotKey
        var suppress = false
        if noExternalWarning.isEnabled {
            let response = confirm()
            guard response.accepted, generation == actionGeneration else { return nil }
            suppress = response.doNotShowAgain
        }
        // A modal alert runs an event loop: recovery, sleep or shortcut changes
        // during it invalidate consent before any preference/hardware write.
        guard generation == actionGeneration, recoveryShortcut == shortcut, recoveryHotKey == hotKey else { return nil }
        try requireRestoreShortcut()
        noExternalWarning.accepted(doNotShowAgain: suppress)
        updateSettings()
        return true
    }
    func requireRestoreShortcut() throws {
        guard hotKey != nil, shortcut.valid, keyMonitor == nil else {
            throw Failure("A working keyboard shortcut is required before turning off the only active display. Choose an available shortcut in Settings and try again.")
        }
    }
    func confirmNoExternalOff() -> (accepted: Bool, doNotShowAgain: Bool) {
        let panel = NoExternalWarningPanel(shortcut: shortcut)
        pendingWarning = panel
        defer { pendingWarning = nil }
        let screen = NSScreen.screens.first(where: {
            guard let id = $0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { return false }
            return CGDisplayIsBuiltin(id.uint32Value) != 0
        })
        return panel.runConsentModal(on: screen)
    }
    func cancelPendingWarning() {
        actionGeneration &+= 1
        pendingWarning?.cancelConsent()
    }
    var automaticStartupSafety: Bool {
        var safety = updateSafety
        safety.changing = false // caller serializes the shared turnOff coordinator
        return safety.safe && !betaUpdater.blocksNewSession
    }
    func automaticTurnOffAllowed() throws -> Bool {
        #if ROSETTA_TESTING
        return false
        #else
        guard launchReady, !shuttingDown, !updateLaunch, hotKey != nil, automaticStartupSafety else { return false }
        // Read only two public session booleans; never log or persist the dictionary.
        let session = CGSessionCopyCurrentDictionary() as? [String: Any]
        let sessionReady = session?[kCGSessionOnConsoleKey as String] as? Bool == true &&
            session?[kCGSessionLoginDoneKey as String] as? Bool == true
        return StartupPolicy.shouldTurnOff(loginLaunch: loginLaunch && !updateLaunch,
            loginEnabled: LoginSupport.status == .enabled,
            turnOffEnabled: defaults.bool(forKey: "turnOffAtLogin"), internalOn: state == .on,
            externalOnline: try displays.hasActiveExternal(), launchReady: launchReady && !shuttingDown,
            sessionReady: sessionReady, recoveryReady: hotKey != nil && automaticStartupSafety)
        #endif
    }
    @objc func systemWillPowerOff() {
        shuttingDown = true
        launchReady = false
        restoreFromMenu() // cancels startup and consent before touching the session
    }
    func turnOff(manual: Bool = true) throws {
        #if ROSETTA_TESTING
        guard CommandLine.arguments.contains("--enable-rosetta-dimming") else {
            throw Failure("Rosetta UI preview: dimming is disabled. A coordinated hardware trial requires an explicit relaunch.")
        }
        #endif
        guard !shuttingDown else { throw Failure("Shutdown recovery is in progress. Relaunch the app before starting another display-off session.") }
        if !manual {
            guard try automaticTurnOffAllowed() else { throw Failure("Automatic turn-off requires a fully initialized app and an active login session.") }
        }
        guard !betaUpdater.blocksNewSession else { throw Failure("A beta update is in progress. Finish or dismiss the update before starting a new display-off session.") }
        _ = try displays.builtIn()
        guard let allowNoExternal = try authorizeTurnOff(manual: manual, externalAvailable: displays.hasActiveExternal(),
                                                        confirm: confirmNoExternalOff) else { return }
        try keepAwake()
        do {
            try prepareKeyboard()
            // A strict request stays strict if the external disappears during
            // preparation. The guardian rechecks immediately before OFF.
            if allowNoExternal { try requireRestoreShortcut() }
            try panelSession.start(allowNoExternal: allowNoExternal)
            try darkenKeyboard()
            statistics.begin()
        } catch {
            let initial = error
            do { try restore() } catch { throw error }
            throw initial
        }
    }
    func restore() throws {
        statistics.end()
        defer { releaseAwake(); refresh() }
        var failure: Error?
        do { try panelSession?.restore() } catch { failure = error }
        do { try restoreKeyboard() } catch { if failure == nil { failure = error } }
        if let failure { throw failure }
    }
    func tick() {
        guard !changing else { return }
        if panelSession?.requestedOff == true && panelSession?.recoveryNeeded != true {
            statistics.checkpoint()
        } else { statistics.end() }
        statisticsWindow?.refresh()
        betaUpdater.tick()
        if betaUpdater.installing {
            startupDeadline = nil
            if updateSafety.hardwareSafe { return }
            betaUpdater.didCancelTermination() // recovery/lease renewal always wins
        }
        refresh()
        do {
            try renewKeyboardLease()
            // The independent guardian owns external-loss detection. It also
            // tracks attach-then-disconnect during an intentional headless session.
            if let deadline = startupDeadline {
                if Date() > deadline || state == .off { startupDeadline = nil; return }
                if try automaticTurnOffAllowed() {
                    startupDeadline = nil
                    changing = true
                    defer { changing = false; refresh() }
                    try turnOff(manual: false)
                }
            }
        } catch {
            startupDeadline = nil
            try? restore()
            show(error)
        }
    }
    @objc func restoreFromMenu() {
        startupDeadline = nil
        cancelPendingWarning()
        do { try restore() } catch { show(error) }
    }

    func label(_ text: String, secondary: Bool = false) -> NSTextField {
        let field = NSTextField(wrappingLabelWithString: text)
        field.font = .systemFont(ofSize: secondary ? 12 : 13)
        field.textColor = secondary ? .secondaryLabelColor : .labelColor
        return field
    }
    @objc func showAbout() {
        guard pendingWarning == nil else { pendingWarning?.makeKeyAndOrderFront(nil); return }
        if statisticsWindow == nil { statisticsWindow = StatisticsWindow(statistics: statistics) }
        statisticsWindow?.refresh()
        NSApp.activate(ignoringOtherApps: true)
        statisticsWindow?.showWindow(nil)
    }

    @objc func showSettings() {
        startupDeadline = nil
        guard pendingWarning == nil else { pendingWarning?.makeKeyAndOrderFront(nil); return }
        if settingsWindow == nil { createSettingsWindow() }
        updateSettings()
        settingsWindow!.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
    // Construct separately so layout can be checked without opening a window or starting services.
    func createSettingsWindow() {
            let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 540, height: 630),
                                  styleMask: [.titled, .closable], backing: .buffered, defer: false)
            window.title = "Internal Display Settings"
            window.isReleasedWhenClosed = false
            window.delegate = self
            let stack = NSStackView()
            stack.orientation = .vertical
            stack.alignment = .leading
            stack.spacing = 14
            stack.translatesAutoresizingMaskIntoConstraints = false
            window.contentView!.addSubview(stack)
            NSLayoutConstraint.activate([
                stack.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor, constant: 24),
                stack.trailingAnchor.constraint(equalTo: window.contentView!.trailingAnchor, constant: -24),
                stack.topAnchor.constraint(equalTo: window.contentView!.topAnchor, constant: 24)
            ])
            let heading = label("A quieter screen. Your Mac stays working.")
            heading.font = .systemFont(ofSize: 16, weight: .semibold)
            stack.addArrangedSubview(heading)
            launchButton = NSButton(checkboxWithTitle: "Launch at login", target: self, action: #selector(changeLogin))
            stack.addArrangedSubview(launchButton)
            offButton = NSButton(checkboxWithTitle: "Turn off built-in display after login", target: self, action: #selector(changeAutoOff))
            #if arch(x86_64)
            offButton.title = "Dim built-in display after login (experimental)"
            #endif
            stack.addArrangedSubview(offButton)
            loginHint = label("", secondary: true)
            stack.addArrangedSubview(loginHint)
            let row = NSStackView()
            row.orientation = .horizontal
            row.spacing = 16
            row.addArrangedSubview(label("Keyboard shortcut"))
            recordButton = NSButton(title: shortcut.description, target: self, action: #selector(recordShortcut))
            recordButton.bezelStyle = .rounded
            recordButton.setAccessibilityLabel("Record keyboard shortcut")
            row.addArrangedSubview(recordButton)
            let reset = NSButton(title: "Reset", target: self, action: #selector(resetShortcut))
            reset.bezelStyle = .rounded
            row.addArrangedSubview(reset)
            stack.addArrangedSubview(row)
            shortcutHint = label("Click the shortcut to record. Press Escape to cancel.", secondary: true)
            stack.addArrangedSubview(shortcutHint)
            warningButton = NSButton(checkboxWithTitle: "Warn before turning off without an external display", target: self, action: #selector(changeWarning))
            #if arch(x86_64)
            warningButton.title = "Warn before dimming without an external display"
            #endif
            stack.addArrangedSubview(warningButton)
            let note = label("Only the built-in panel and keyboard backlight are controlled. Without an active external display, use your shortcut to turn them back on. The dark internal screen remains in the desktop layout; windows and the pointer can move onto it.", secondary: true)
            stack.addArrangedSubview(note)
            for field in [loginHint!, shortcutHint!, note] {
                field.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
            }
            feedbackButton = NSButton(checkboxWithTitle: "Show brief display status messages", target: self, action: #selector(changeFeedback))
            stack.addArrangedSubview(feedbackButton)
            updateChecksButton = NSButton(checkboxWithTitle: "Automatically check for beta updates", target: self, action: #selector(changeUpdateChecks))
            updateInstallsButton = NSButton(checkboxWithTitle: "Automatically install when the display session has ended", target: self, action: #selector(changeUpdateInstalls))
            stack.addArrangedSubview(updateChecksButton)
            stack.addArrangedSubview(updateInstallsButton)
            updateHint = label(betaUpdater.message, secondary: true)
            stack.addArrangedSubview(updateHint)
            updateHint.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true
            let updateNow = NSButton(title: "Update now…", target: self, action: #selector(updateNow))
            updateNow.bezelStyle = .rounded
            stack.addArrangedSubview(updateNow)
            let system = NSButton(title: "Open Login Items…", target: self, action: #selector(openLoginItems))
            system.bezelStyle = .rounded
            stack.addArrangedSubview(system)
            settingsStack = stack
            settingsWindow = window
            updateSettings()
            window.center()
    }
    func updateSettings() {
        guard settingsWindow != nil else { return }
        updateChecksButton.state = betaUpdater.checksEnabled ? .on : .off
        updateChecksButton.isEnabled = betaUpdater.available
        updateInstallsButton.state = betaUpdater.installsEnabled ? .on : .off
        updateInstallsButton.isEnabled = betaUpdater.available && betaUpdater.checksEnabled
        updateHint.stringValue = betaUpdater.message
        let status = LoginSupport.status
        launchButton.isEnabled = LoginSupport.supported && status != .unavailable
        launchButton.state = status == .enabled || status == .requiresApproval ? .on : .off
        offButton.isEnabled = status == .enabled
        offButton.state = defaults.bool(forKey: "turnOffAtLogin") ? .on : .off
        warningButton.state = noExternalWarning.isEnabled ? .on : .off
        feedbackButton.state = statusFeedbackEnabled ? .on : .off
        loginHint.stringValue = status == .unavailable
            ? "Login items could not be read. Review Internal Display in macOS Login Items and reopen Settings. No registration was changed."
            : LoginSupport.retainedLegacyRegistration
            ? "Your existing login item is retained. To use the current macOS registration, turn Launch at login off and then on."
            : status == .requiresApproval
            ? "Allow Internal Display in macOS Login Items to finish setup."
            : "Automatic turn-off runs only after login, with an external display connected. Both options are off by default."
        if keyMonitor == nil { recordButton.title = shortcut.description }
        fitSettingsContent()
    }
    func fitSettingsContent() {
        guard let window = settingsWindow, let content = window.contentView,
              let stack = settingsStack else { return }
        content.layoutSubtreeIfNeeded()
        let size = NSSize(width: 540, height: ceil(stack.fittingSize.height) + 48)
        guard abs(content.bounds.height - size.height) > 0.5 else { return }
        var frame = window.frameRect(forContentRect: NSRect(origin: .zero, size: size))
        frame.origin = NSPoint(x: window.frame.minX, y: window.frame.maxY - frame.height)
        window.setFrame(frame, display: true)
        content.layoutSubtreeIfNeeded()
    }
    @objc func changeLogin() {
        guard LoginSupport.supported else { updateSettings(); return }
        do {
            if launchButton.state == .on { try LoginSupport.setEnabled(true) }
            else {
                try LoginSupport.setEnabled(false)
                defaults.set(false, forKey: "turnOffAtLogin")
                startupDeadline = nil
            }
        } catch { show(error) }
        updateSettings()
    }
    @objc func changeAutoOff() {
        guard LoginSupport.status == .enabled else { updateSettings(); return }
        if offButton.state == .on {
            do { try LoginSupport.recordAutomationOptIn() }
            catch { show(error); updateSettings(); return }
        }
        defaults.set(offButton.state == .on, forKey: "turnOffAtLogin")
        // Settings never turn off the display immediately.
        startupDeadline = nil
        updateSettings()
    }
    @objc func openLoginItems() { LoginSupport.openSettings() }
    @objc func changeWarning() {
        noExternalWarning.isEnabled = warningButton.state == .on
        updateSettings()
    }

    func prepareShortcutChange() -> Bool {
        guard !changing else { return false }
        // Never unregister the only recovery shortcut while the panel is off.
        do { try restore(); return true } catch { show(error); return false }
    }

    @objc func recordShortcut() {
        guard keyMonitor == nil else { cancelRecording(); return }
        guard prepareShortcutChange() else { return }
        unregisterShortcut() // Recording the old shortcut must not toggle the display.
        recordButton.title = "Press shortcut…"
        shortcutHint.stringValue = "Use Command, Control or Option with a key. Escape cancels."
        keyMonitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self else { return event }
            if event.keyCode == UInt16(kVK_Escape) { self.cancelRecording(); return nil }
            guard let next = Shortcut.from(event) else {
                self.shortcutHint.stringValue = "Include Command, Control or Option. Escape cancels."
                return nil
            }
            self.finishRecording(next)
            return nil
        }
        refresh()
    }
    func endRecording() {
        if let keyMonitor { NSEvent.removeMonitor(keyMonitor) }
        keyMonitor = nil
    }
    func cancelRecording() {
        guard keyMonitor != nil else { return }
        endRecording()
        do { try registerShortcut(shortcut) } catch { show(error) }
        shortcutHint.stringValue = "Shortcut unchanged."
        updateSettings(); refresh()
    }
    func finishRecording(_ next: Shortcut) {
        endRecording()
        do {
            try registerShortcut(next)
            shortcut = next
            defaults.set(try JSONEncoder().encode(next), forKey: "shortcut")
            shortcutHint.stringValue = "Shortcut saved."
        } catch {
            try? registerShortcut(shortcut)
            shortcutHint.stringValue = "Could not use that shortcut; the previous setting is retained."
            show(error)
        }
        updateSettings(); refresh()
    }
    @objc func resetShortcut() {
        guard prepareShortcutChange() else { return }
        if keyMonitor != nil { cancelRecording() }
        unregisterShortcut()
        finishRecording(.standard)
    }
    func windowWillClose(_ notification: Notification) { cancelRecording() }
    func windowDidResignKey(_ notification: Notification) { cancelRecording() }
    func windowDidBecomeKey(_ notification: Notification) { updateSettings() }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool { showSettings(); return true }

    var updateSafety: UpdateSafety {
        UpdateSafety(off: panelSession?.requestedOff == true,
            recovering: panelSession?.recoveryNeeded == true || keyboardRecoveryNeeded,
            liveHelpers: panelSession?.hasLiveHelpers == true || keyboardProcess?.isRunning == true || keyboardRecoveries.contains { $0.isRunning },
            changing: changing, warning: pendingWarning != nil, recording: keyMonitor != nil,
            userInteraction: settingsWindow?.isVisible == true || NSApp?.modalWindow != nil)
    }
    func refreshUpdateMenu() {
        updateMenuItem?.title = betaUpdater.updateAvailable ? "Beta Update Available…" : "Check for Updates…"
    }
    @objc func changeUpdateChecks() { betaUpdater.setChecks(updateChecksButton.state == .on) }
    @objc func changeUpdateInstalls() { betaUpdater.setInstalls(updateInstallsButton.state == .on) }
    @objc func checkUpdates() {
        if betaUpdater.available { betaUpdater.check() }
        else {
            let alert = NSAlert(); alert.messageText = "Beta updates are not connected yet"
            alert.informativeText = "This build does not have an update service configured. Your current app remains usable."
            alert.runModal()
        }
    }
    @objc func updateNow() {
        guard betaUpdater.available else { checkUpdates(); return }
        guard !changing else { return }
        startupDeadline = nil
        cancelPendingWarning()
        do {
            // This explicit action authorizes ending the session, unlike a
            // background update. Never replace helpers until restoration succeeds.
            try restore()
            cancelRecording()
            settingsWindow?.orderOut(nil)
            betaUpdater.tick()
            if !betaUpdater.installing { betaUpdater.check() }
        } catch { show(error) }
    }
    @objc func reportBug() {
        _ = openBugURL(BugReporting.issueURL)
    }

    @objc func quit() { userQuitRequested = true; NSApp.terminate(nil); userQuitRequested = false }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // Rejected startup never created sessions or services to restore.
        guard startupDisplayAvailability == .available else { return .terminateNow }
        startupDeadline = nil
        cancelPendingWarning()
        // Covers Sparkle's on-quit path even when the relaunch callback is skipped.
        if betaUpdater.gate.pending && !updateSafety.safe && !userQuitRequested {
            betaUpdater.didCancelTermination()
            return .terminateCancel
        }
        cancelPendingWarning()
        do {
            try restore()
            guard panelSession?.hasLiveHelpers != true, keyboardProcess?.isRunning != true,
                  !keyboardRecoveries.contains(where: { $0.isRunning }) else { return .terminateCancel }
            betaUpdater.markNormalQuit()
            endRecording(); unregisterShortcut()
            if let handler { RemoveEventHandler(handler) }
            return .terminateNow
        } catch { betaUpdater.didCancelTermination(); show(error); return .terminateCancel }
    }
    func show(_ error: Error) {
        let alert = NSAlert()
        alert.messageText = "Internal Display"
        alert.informativeText = error.localizedDescription
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Report a bug")
        if alert.runModal() == .alertSecondButtonReturn { reportBug() }
    }
}

if CommandLine.arguments.contains("--check") {
    do {
        let displays = try Displays()
        for id in try displays.all() {
            print("Display \(id): builtIn=\(CGDisplayIsBuiltin(id)), online=\(CGDisplayIsOnline(id)), active=\(CGDisplayIsActive(id)), asleep=\(CGDisplayIsAsleep(id))")
        }
        guard let executable = Bundle.main.executableURL else { throw Failure("Application location is unavailable.") }
        let panel = PanelPowerSession(helperURL: executable.deletingLastPathComponent().appendingPathComponent("PanelPower"))
        let identity = try panel.check(allowNoExternal: CommandLine.arguments.contains("--allow-no-external"))
        print("Read-only check passed. Strict built-in panel identity: \(identity). No display changes were made.")
    } catch { fputs("\(error.localizedDescription)\n", stderr); exit(1) }
} else if let index = CommandLine.arguments.firstIndex(of: "--preview-icons"), CommandLine.arguments.count > index + 1 {
    let directory = URL(fileURLWithPath: CommandLine.arguments[index+1])
    do {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        for (name, state): (String, DisplayState) in [("on", .on), ("off", .off), ("unavailable", .unavailable)] {
            let glyph = displayIcon(state, size: 192)
            glyph.isTemplate = false
            let image = NSImage(size: NSSize(width: 224, height: 224), flipped: false) { rect in
                NSColor.white.setFill()
                rect.fill()
                glyph.draw(in: NSRect(x: 16, y: 16, width: 192, height: 192))
                return true
            }
            guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff), let png = bitmap.representation(using: .png, properties: [:]) else { throw Failure("Cannot render icon.") }
            try png.write(to: directory.appendingPathComponent(name + ".png"))
        }
    } catch { fputs("\(error.localizedDescription)\n", stderr); exit(1) }
} else {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let delegate = AppDelegate()
    app.delegate = delegate
    app.run()
}
