import AVFoundation
import UIKit

enum AudioDriverError: LocalizedError {
    case noInput(String)

    var errorDescription: String? {
        switch self {
        case .noInput(let detail): "No usable audio input: \(detail)"
        }
    }
}

/// AVAudioSession + AVAudioEngine implementation of the session driver (M0.1 feasibility).
///
/// - Category `.playAndRecord`, mode `.voiceChat`, options `.defaultToSpeaker` and
///   `.allowBluetoothHFP` (two-way voice; Bluetooth HFP input allowed).
/// - Voice processing (echo cancellation) is requested on the input node; the report records
///   whether the system granted it.
/// - Audio buffers are reduced to level sums by `CaptureAccumulator` on the tap thread and then
///   dropped. Nothing is written to disk or sent anywhere.
/// - A short activation tone plays when capture starts; iOS additionally shows its own
///   microphone-in-use indicator.
@MainActor
final class NativeAudioSessionDriver: AudioSessionDriving {
    /// Set when the app process starts (touched from `AppDelegate`); used to tell cold launches apart.
    static let processStart = Date()

    private let session = AVAudioSession.sharedInstance()
    private var engine: AVAudioEngine?
    private var tapInstalled = false
    private var tone: ActivationTone?
    private var accumulator: CaptureAccumulator?
    private var observers: [NSObjectProtocol] = []
    private var onEvent: (@MainActor (DriverEvent) -> Void)?

    var permission: MicPermission {
        switch AVAudioApplication.shared.recordPermission {
        case .granted: .granted
        case .denied: .denied
        case .undetermined: .prompt
        @unknown default: .unknown
        }
    }

    func requestPermission() async -> Bool {
        await AVAudioApplication.requestRecordPermission()
    }

    func lifecycleContext() -> LifecycleContext {
        let app = UIApplication.shared
        return LifecycleContext(
            applicationState: Self.name(app.applicationState),
            protectedDataAvailable: app.isProtectedDataAvailable,
            secondsSinceProcessStart: (Date().timeIntervalSince(Self.processStart) * 1000).rounded() / 1000
        )
    }

    func start(onEvent: @escaping @MainActor (DriverEvent) -> Void) async throws -> CaptureFormat {
        self.onEvent = onEvent
        do {
            return try await startCapture()
        } catch {
            teardown()
            throw error
        }
    }

    func liveRms() -> Double? {
        accumulator?.drainWindowRms()
    }

    func stop() -> CaptureSummary {
        let summary = accumulator?.summary() ?? .empty
        teardown()
        return summary
    }

    // MARK: Start

    private func startCapture() async throws -> CaptureFormat {
        try session.setCategory(.playAndRecord, mode: .voiceChat, options: [.defaultToSpeaker, .allowBluetoothHFP])
        try await activateSession()

        let engine = AVAudioEngine()
        self.engine = engine
        let input = engine.inputNode
        var voiceProcessing = false
        do {
            try input.setVoiceProcessingEnabled(true)
            voiceProcessing = true
        } catch {
            emit("voiceProcessingUnavailable", AuraSessionController.describe(error))
        }

        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            throw AudioDriverError.noInput("input format \(format.sampleRate) Hz × \(format.channelCount) ch")
        }
        let accumulator = CaptureAccumulator()
        let app = UIApplication.shared
        accumulator.setContext(
            inBackground: app.applicationState == .background,
            deviceLocked: !app.isProtectedDataAvailable
        )
        self.accumulator = accumulator
        input.installTap(onBus: 0, bufferSize: 4096, format: format, block: Self.tapBlock(accumulator))
        tapInstalled = true

        let tone = ActivationTone(engine: engine)
        self.tone = tone
        engine.prepare()
        try engine.start()
        tone.play()
        observeSystem(engine: engine)

        let route = session.currentRoute
        return CaptureFormat(
            sampleRate: format.sampleRate,
            channelCount: Int(format.channelCount),
            voiceProcessing: voiceProcessing,
            category: session.category.rawValue,
            mode: session.mode.rawValue,
            inputs: route.inputs.map(\.portType.rawValue),
            outputs: route.outputs.map(\.portType.rawValue)
        )
    }

    /// Siri may still own the audio hardware when a foreground intent runs, so activation is
    /// retried a few times. Every failed attempt is recorded in the session report.
    private func activateSession() async throws {
        var lastError: Error?
        for attempt in 1...3 {
            do {
                try session.setActive(true)
                if attempt > 1 { emit("sessionActivated", "attempt \(attempt)") }
                return
            } catch {
                lastError = error
                emit("activationFailed", "attempt \(attempt): \(AuraSessionController.describe(error))")
                try await Task.sleep(for: .milliseconds(400))
            }
        }
        throw lastError ?? AudioDriverError.noInput("audio session activation failed")
    }

    /// Built outside the main actor: the tap block runs on a real-time audio thread.
    private nonisolated static func tapBlock(_ accumulator: CaptureAccumulator) -> AVAudioNodeTapBlock {
        { buffer, _ in
            guard let channels = buffer.floatChannelData else { return }
            accumulator.add(UnsafeBufferPointer(start: channels[0], count: Int(buffer.frameLength)))
        }
    }

    // MARK: System events

    private func observeSystem(engine: AVAudioEngine) {
        let center = NotificationCenter.default
        func on(_ name: Notification.Name, _ object: AnyObject? = nil, _ handler: @escaping @MainActor (Notification) -> Void) {
            observers.append(center.addObserver(forName: name, object: object, queue: .main) { note in
                MainActor.assumeIsolated { handler(note) }
            })
        }
        on(AVAudioSession.interruptionNotification, session) { [weak self] note in self?.interruption(note) }
        on(AVAudioSession.routeChangeNotification, session) { [weak self] note in self?.routeChange(note) }
        on(AVAudioSession.mediaServicesWereResetNotification, session) { [weak self] _ in
            self?.onEvent?(.mediaServicesReset)
        }
        on(.AVAudioEngineConfigurationChange, engine) { [weak self] _ in self?.configurationChanged() }
        on(UIApplication.didEnterBackgroundNotification) { [weak self] _ in
            self?.accumulator?.setContext(inBackground: true)
            self?.emit("enteredBackground", nil)
        }
        on(UIApplication.willEnterForegroundNotification) { [weak self] _ in
            self?.accumulator?.setContext(inBackground: false)
            self?.emit("enteringForeground", nil)
        }
        on(UIApplication.protectedDataWillBecomeUnavailableNotification) { [weak self] _ in
            self?.accumulator?.setContext(deviceLocked: true)
            self?.emit("deviceLocked", "protected data unavailable")
        }
        on(UIApplication.protectedDataDidBecomeAvailableNotification) { [weak self] _ in
            self?.accumulator?.setContext(deviceLocked: false)
            self?.emit("deviceUnlocked", "protected data available")
        }
    }

    private func interruption(_ note: Notification) {
        let info = note.userInfo ?? [:]
        guard let raw = info[AVAudioSessionInterruptionTypeKey] as? UInt,
              let type = AVAudioSession.InterruptionType(rawValue: raw) else { return }
        var detail: [String] = []
        if let reason = info[AVAudioSessionInterruptionReasonKey] as? UInt { detail.append("reason=\(reason)") }
        switch type {
        case .began: onEvent?(.interrupted("began " + detail.joined(separator: " ")))
        case .ended: emit("interruptionEnded", detail.joined(separator: " "))
        @unknown default: emit("interruption", "type=\(raw)")
        }
    }

    private func routeChange(_ note: Notification) {
        let reason = (note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt).map(String.init) ?? "?"
        let route = session.currentRoute
        let inputs = route.inputs.map(\.portType.rawValue).joined(separator: ",")
        let outputs = route.outputs.map(\.portType.rawValue).joined(separator: ",")
        emit("routeChange", "reason=\(reason) in=[\(inputs)] out=[\(outputs)]")
    }

    /// AVAudioEngine stops itself when the hardware configuration changes (for example a
    /// Bluetooth headset connecting). Re-install the tap with the new input format and restart.
    private func configurationChanged() {
        guard let engine, let accumulator else { return }
        let input = engine.inputNode
        if tapInstalled {
            input.removeTap(onBus: 0)
            tapInstalled = false
        }
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            onEvent?(.interrupted("no usable input after configuration change"))
            return
        }
        input.installTap(onBus: 0, bufferSize: 4096, format: format, block: Self.tapBlock(accumulator))
        tapInstalled = true
        do {
            try engine.start()
            emit("engineRestarted", "\(format.sampleRate) Hz × \(format.channelCount) ch")
        } catch {
            onEvent?(.interrupted("engine restart failed: \(AuraSessionController.describe(error))"))
        }
    }

    // MARK: Teardown

    private func teardown() {
        for observer in observers { NotificationCenter.default.removeObserver(observer) }
        observers = []
        if let engine {
            if tapInstalled { engine.inputNode.removeTap(onBus: 0) }
            engine.stop()
        }
        tapInstalled = false
        engine = nil
        tone = nil
        accumulator = nil
        do {
            try session.setActive(false, options: .notifyOthersOnDeactivation)
        } catch {
            emit("deactivationFailed", AuraSessionController.describe(error))
        }
        onEvent = nil
    }

    private func emit(_ name: String, _ detail: String?) {
        onEvent?(.note(name, detail))
    }

    private static func name(_ state: UIApplication.State) -> String {
        switch state {
        case .active: "active"
        case .inactive: "inactive"
        case .background: "background"
        @unknown default: "unknown"
        }
    }
}
