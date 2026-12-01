import Foundation
import Darwin

/// Owns a temporary built-in-panel session. CoreGraphics online state is not
/// panel power state: the guardian deliberately leaves the desktop mapped.
final class PanelPowerSession {
    private struct SessionError: LocalizedError {
        let message: String
        var errorDescription: String? { message }
    }

    /// A separate process owns the actual OFF/ON requests. Closing its input is
    /// cancellation; never kill a process that may still be restoring hardware.
    private final class Child {
        let process = Process()
        private let input = Pipe()
        private let output = Pipe()
        private var buffer = Data()
        private(set) var eof = false
        private var inputClosed = false

        init(url: URL, arguments: [String]) throws {
            // No sibling helper may inherit a lease writer. Otherwise parent
            // death would not deliver EOF to the independent restoration owner.
            for handle in [input.fileHandleForReading, input.fileHandleForWriting,
                           output.fileHandleForReading, output.fileHandleForWriting] {
                let descriptor = handle.fileDescriptor
                let flags = fcntl(descriptor, F_GETFD)
                guard flags >= 0, fcntl(descriptor, F_SETFD, flags | FD_CLOEXEC) == 0 else {
                    throw SessionError(message: "Cannot isolate panel helper pipes.")
                }
            }
            guard fcntl(input.fileHandleForWriting.fileDescriptor, F_SETNOSIGPIPE, 1) == 0 else {
                throw SessionError(message: "Cannot protect the panel control pipe.")
            }
            // Finish every fallible pipe setup before launching a child that
            // could already be issuing ON. A thrown initializer must never
            // leave an untracked hardware writer behind.
            let descriptor = output.fileHandleForReading.fileDescriptor
            let flags = fcntl(descriptor, F_GETFL)
            guard flags >= 0, fcntl(descriptor, F_SETFL, flags | O_NONBLOCK) == 0 else {
                throw SessionError(message: "Cannot observe the panel helper.")
            }
            process.executableURL = url
            process.arguments = arguments
            process.standardInput = input
            process.standardOutput = output
            process.standardError = FileHandle.standardError
            try process.run()
            input.fileHandleForReading.closeFile()
            output.fileHandleForWriting.closeFile()
        }

        func send(_ byte: UInt8) throws {
            guard !inputClosed else { throw SessionError(message: "Panel control pipe is closed.") }
            try input.fileHandleForWriting.write(contentsOf: Data([byte]))
        }

        func closeInput() {
            guard !inputClosed else { return }
            inputClosed = true
            try? input.fileHandleForWriting.close()
        }

        func readFrames() throws -> [String] {
            let descriptor = output.fileHandleForReading.fileDescriptor
            var bytes = [UInt8](repeating: 0, count: 1024)
            while !eof {
                let count = Darwin.read(descriptor, &bytes, bytes.count)
                if count > 0 {
                    buffer.append(contentsOf: bytes.prefix(count))
                    guard buffer.count <= 8192 else { throw SessionError(message: "Oversized panel helper response.") }
                } else if count == 0 {
                    eof = true
                } else if errno == EINTR {
                    continue
                } else if errno == EAGAIN || errno == EWOULDBLOCK {
                    break
                } else {
                    throw SessionError(message: "Cannot read the panel helper response.")
                }
            }
            var frames: [String] = []
            while let newline = buffer.firstIndex(of: 10) {
                guard let frame = String(data: buffer[..<newline], encoding: .utf8) else {
                    throw SessionError(message: "Invalid panel helper response.")
                }
                frames.append(frame)
                buffer.removeSubrange(...newline)
            }
            if eof && !buffer.isEmpty { throw SessionError(message: "Incomplete panel helper response.") }
            return frames
        }

        func waitForData(until deadline: TimeInterval) {
            let remaining = max(0, deadline - ProcessInfo.processInfo.systemUptime)
            var descriptor = pollfd(fd: output.fileHandleForReading.fileDescriptor, events: Int16(POLLIN | POLLHUP), revents: 0)
            _ = poll(&descriptor, 1, Int32(min(remaining * 1000, 50)))
        }

        deinit {
            closeInput()
            try? output.fileHandleForReading.close()
        }
    }

    private let helperURL: URL
    private var child: Child?
    private var outstandingRestorers: [Child] = []
    private var recoveryID: String?
    private var restorationAcknowledged = false
    private var timer: Timer?
    private var generation: UInt64 = 0
    private var nextHeartbeat: TimeInterval = 0
    private(set) var requestedOff = false
    private(set) var recoveryNeeded = false
    var isActive: Bool { requestedOff }
    var hasLiveHelpers: Bool { child?.process.isRunning == true || outstandingRestorers.contains { $0.process.isRunning } }
    var onSessionEnded: ((Error?) -> Void)?

    init(helperURL: URL) { self.helperURL = helperURL }
    deinit { timer?.invalidate(); child?.closeInput() }
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }
    private func failure(_ text: String) -> Error { SessionError(message: text) }

    private func completedOutput(arguments: [String], timeout: TimeInterval = 2) throws -> [String] {
        let command = try Child(url: helperURL, arguments: arguments)
        if arguments.first == "--restore" { outstandingRestorers.append(command) }
        command.closeInput()
        let deadline = now + timeout
        var frames: [String] = []
        while now < deadline {
            frames += try command.readFrames()
            if command.eof && !command.process.isRunning {
                outstandingRestorers.removeAll { $0 === command }
                guard command.process.terminationStatus == 0 else { throw failure("Panel helper rejected \(arguments[0]).") }
                return frames
            }
            command.waitForData(until: deadline)
        }
        throw failure("Panel helper did not finish \(arguments[0]) in time; it was not killed.")
    }

    private func checkedIdentity(allowNoExternal: Bool = false) throws -> String {
        let arguments = ["--check"] + (allowNoExternal ? ["--allow-no-external"] : [])
        let frames = try completedOutput(arguments: arguments)
        guard frames.count == 1, frames[0].hasPrefix("PANEL ") else {
            throw failure("The built-in panel or awake external display could not be verified.")
        }
        let value = String(frames[0].dropFirst(6))
        guard !value.isEmpty, value.utf8.allSatisfy({ $0 >= 48 && $0 <= 57 }),
              let identity = UInt64(value), identity > 0, String(identity) == value else {
            throw failure("The panel helper returned an invalid identity.")
        }
        return value
    }

    /// Validates the strict target without starting a power session. Permission
    /// to proceed without an external display applies only to this call.
    func check(allowNoExternal: Bool = false) throws -> String {
        try checkedIdentity(allowNoExternal: allowNoExternal)
    }

    private func awaitReady(_ candidate: Child) throws {
        let deadline = now + 2
        while now < deadline {
            let frames = try candidate.readFrames()
            if !frames.isEmpty {
                guard frames == ["READY"], !candidate.eof else { throw failure("Panel helper did not prepare safely.") }
                return
            }
            if candidate.eof { break }
            candidate.waitForData(until: deadline)
        }
        throw failure("Panel helper preparation timed out or exited.")
    }

    private func awaitOff(_ candidate: Child) throws {
        let deadline = now + 2
        while now < deadline {
            let frames = try candidate.readFrames()
            // Drain a whole batch before acting: a terminal restoration wins
            // over an earlier OFF acknowledgment received in the same read.
            if frames == ["OFF 1", "RESTORED 1"] || frames == ["OFF 0", "RESTORED 1"] {
                try finishRestoration()
                throw failure("The panel session ended before OFF could remain active.")
            }
            if !frames.isEmpty {
                guard frames == ["OFF 1"], !candidate.eof else { throw failure("The panel helper could not keep the panel off.") }
                return
            }
            if candidate.eof { break }
            candidate.waitForData(until: deadline)
        }
        throw failure("Panel OFF was not acknowledged in time.")
    }

    func start(allowNoExternal: Bool = false) throws {
        precondition(Thread.isMainThread)
        outstandingRestorers.removeAll { !$0.process.isRunning }
        guard outstandingRestorers.isEmpty else { throw failure("The previous panel restoration is still finishing. Try again shortly.") }
        guard !requestedOff, !recoveryNeeded, child == nil else { throw failure("Restore the existing panel session first.") }
        generation &+= 1
        let identity = try checkedIdentity(allowNoExternal: allowNoExternal)
        do {
            let arguments = ["--session", identity] + (allowNoExternal ? ["--allow-no-external"] : [])
            let candidate = try Child(url: helperURL, arguments: arguments)
            child = candidate
            try awaitReady(candidate)
            // Any attempted OFF write requires confirmed ON before forgetting
            // this identity, including a broken pipe or missing acknowledgment.
            recoveryID = identity
            recoveryNeeded = true
            try candidate.send(48)
            try awaitOff(candidate)
            requestedOff = true
            recoveryNeeded = false
            nextHeartbeat = now + 2
            startMonitoring()
        } catch {
            if recoveryID != nil {
                do { try restoreCore() }
                catch let recoveryError { throw failure("\(error.localizedDescription) Recovery: \(recoveryError.localizedDescription)") }
            } else { child?.closeInput(); child = nil }
            throw error
        }
    }

    private func startMonitoring() {
        timer?.invalidate()
        let token = generation
        let monitor = Timer(timeInterval: 0.1, repeats: true) { [weak self] _ in
            guard let self, self.generation == token else { return }
            self.pollSession()
        }
        timer = monitor
        // Lease renewal stops if this app's main thread stops responding. The
        // independent guardian then restores ON after its ten-second lease.
        RunLoop.main.add(monitor, forMode: .common)
    }

    private func pollSession() {
        guard let candidate = child else { return }
        do {
            let frames = try candidate.readFrames()
            if frames == ["RESTORED 1"] {
                try finishRestoration()
                onSessionEnded?(nil)
                return
            }
            guard frames.isEmpty, !candidate.eof else { throw failure("The panel session helper ended unexpectedly.") }
            if now >= nextHeartbeat {
                try candidate.send(75)
                nextHeartbeat = now + 2
            }
        } catch {
            var reported = error
            do { try restoreCore() }
            catch let recoveryError { reported = failure("\(error.localizedDescription) Recovery: \(recoveryError.localizedDescription)") }
            onSessionEnded?(reported)
        }
    }

    private func awaitRestore(_ candidate: Child) -> Bool {
        let deadline = now + 2
        do {
            while now < deadline {
                let frames = try candidate.readFrames()
                if frames.contains("RESTORED 1"), frames.allSatisfy({ ["OFF 0", "OFF 1", "RESTORED 1"].contains($0) }) { return true }
                if frames.contains("RESTORED 0") || candidate.eof { return false }
                candidate.waitForData(until: deadline)
            }
        } catch { return false }
        return false
    }

    private func clearSession() {
        timer?.invalidate(); timer = nil
        generation &+= 1
        requestedOff = false
        recoveryNeeded = false
        recoveryID = nil
        restorationAcknowledged = false
    }

    private func awaitRestorersExit() throws {
        let deadline = now + 2
        while true {
            // Drain output so a finished ON cannot be held up by a full pipe.
            // These children have already received cancellation; never kill
            // one or relinquish ownership while it could still write ON.
            for previous in outstandingRestorers { _ = try? previous.readFrames() }
            outstandingRestorers.removeAll { !$0.process.isRunning }
            if outstandingRestorers.isEmpty { return }
            guard now < deadline else {
                throw failure("Panel restoration is still finishing. Wait briefly and try Turn On again before quitting.")
            }
            Thread.sleep(forTimeInterval: max(0, min(0.01, deadline - now)))
        }
    }

    private func finishRestoration() throws {
        timer?.invalidate(); timer = nil
        generation &+= 1
        restorationAcknowledged = true
        requestedOff = false
        recoveryNeeded = true
        retireChild()
        // An ON acknowledgment does not mean its process has exited. Retain
        // the identity and refuse successful restore/normal quit until every
        // older mutation writer is gone, including timed-out ON fallbacks.
        try awaitRestorersExit()
        clearSession()
    }

    private func retireChild() {
        guard let previous = child else { return }
        previous.closeInput()
        if previous.process.isRunning { outstandingRestorers.append(previous) }
        child = nil
    }

    private func restoreCore() throws {
        timer?.invalidate(); timer = nil
        generation &+= 1
        child?.closeInput()
        if restorationAcknowledged { try finishRestoration(); return }
        guard let identity = recoveryID else {
            retireChild()
            requestedOff = false
            recoveryNeeded = !outstandingRestorers.isEmpty
            try awaitRestorersExit()
            clearSession()
            return
        }
        if let candidate = child, awaitRestore(candidate) { try finishRestoration(); return }
        // A slow old ON must finish before a new OFF can be allowed; logical
        // callback generations alone cannot prevent a late physical write.
        retireChild()
        requestedOff = false
        recoveryNeeded = true
        let frames = try completedOutput(arguments: ["--restore", identity])
        guard frames == ["RESTORED 1"] else { throw failure("Panel ON recovery was not confirmed.") }
        try finishRestoration()
    }

    func restore() throws {
        precondition(Thread.isMainThread)
        try restoreCore()
    }
}
