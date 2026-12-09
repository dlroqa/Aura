import Foundation

/// Platform audio behind the session controller. The real implementation is
/// `NativeAudioSessionDriver`; unit tests inject a fake.
@MainActor
protocol AudioSessionDriving: AnyObject {
    var permission: MicPermission { get }
    func requestPermission() async -> Bool
    func lifecycleContext() -> LifecycleContext
    /// Activates the audio session and starts capture. Must clean up after itself if it throws.
    func start(onEvent: @escaping @MainActor (DriverEvent) -> Void) async throws -> CaptureFormat
    /// Linear RMS since the previous call, or nil when no audio arrived.
    func liveRms() -> Double?
    /// Stops capture and deactivates the audio session. Safe to call after an interruption.
    func stop() -> CaptureSummary
}

/// The single native session lifecycle for every activation surface: the in-app microphone
/// button, the Siri / Shortcuts / Action-button App Intent and the diagnostic probe.
///
/// Guarantees (unit-tested in `AuraSessionControllerTests`):
/// - at most one session exists; `start` while starting or active joins the existing session;
/// - `stop` is idempotent and waits for an in-flight start;
/// - every session is bounded by `maxDuration` and ends on audio interruptions.
@MainActor
final class AuraSessionController {
    static let shared = AuraSessionController(driver: NativeAudioSessionDriver())

    /// Upper bound for one M0.1 diagnostic session. Audio is never kept, but capture is still
    /// bounded so a forgotten session cannot keep the microphone open indefinitely.
    static let defaultMaxDuration: Duration = .seconds(120)

    private let driver: AudioSessionDriving
    private(set) var snapshot = SessionSnapshot()
    private var observers: [UUID: @MainActor (SessionSnapshot) -> Void] = [:]
    private var startTask: Task<StartOutcome, Never>?
    private var running: Running?
    private var limitTask: Task<Void, Never>?
    private var levelTask: Task<Void, Never>?

    private struct Running {
        var id: UUID
        var source: ActivationSource
        var requestedAt: Date
        var startContext: LifecycleContext
        var format: CaptureFormat?
        var events: [SessionEvent] = []
    }

    init(driver: AudioSessionDriving) {
        self.driver = driver
        snapshot.permission = driver.permission
    }

    // MARK: Observation

    @discardableResult
    func addObserver(_ observer: @escaping @MainActor (SessionSnapshot) -> Void) -> UUID {
        let id = UUID()
        observers[id] = observer
        observer(snapshot)
        return id
    }

    func removeObserver(_ id: UUID) {
        observers[id] = nil
    }

    private func update(_ change: (inout SessionSnapshot) -> Void) {
        change(&snapshot)
        for observer in observers.values { observer(snapshot) }
    }

    // MARK: Lifecycle

    func start(source: ActivationSource, maxDuration: Duration = defaultMaxDuration) async -> StartOutcome {
        // Join an in-flight start first: `startTask` is set synchronously below, while the phase only
        // becomes `.starting` once that task runs. Checking the phase alone let two concurrent
        // requests create two sessions (caught by testConcurrentStartsCreateOneSession, CI run 48272171908).
        if let startTask {
            let outcome = await startTask.value
            if case .started(let id) = outcome { return .alreadyActive(id) }
            return outcome
        }
        switch snapshot.phase {
        case .active:
            if let running { return .alreadyActive(running.id) }
        case .stopping:
            return .failed("A session is still stopping; try again.")
        case .idle, .starting:
            break
        }
        let task = Task { @MainActor in await self.performStart(source: source, maxDuration: maxDuration) }
        startTask = task
        let outcome = await task.value
        startTask = nil
        return outcome
    }

    private func performStart(source: ActivationSource, maxDuration: Duration) async -> StartOutcome {
        let id = UUID()
        running = Running(id: id, source: source, requestedAt: Date(), startContext: driver.lifecycleContext())
        update {
            $0.phase = .starting
            $0.sessionId = id
            $0.source = source
            $0.lastError = nil
        }
        if driver.permission != .granted {
            let granted = await driver.requestPermission()
            update { $0.permission = self.driver.permission }
            if !granted { return finishFailedStart(id: id, message: "Microphone permission not granted") }
        }
        do {
            let format = try await driver.start(onEvent: { [weak self] event in
                self?.handle(event, sessionId: id)
            })
            running?.format = format
            update {
                $0.phase = .active
                $0.startedAt = Date()
                $0.maxDurationSeconds = Double(maxDuration.components.seconds)
                $0.permission = self.driver.permission
            }
            scheduleLimit(id: id, after: maxDuration)
            scheduleLevels(id: id)
            return .started(id)
        } catch {
            return finishFailedStart(id: id, message: Self.describe(error))
        }
    }

    private func finishFailedStart(id: UUID, message: String) -> StartOutcome {
        let report = makeReport(reason: .startFailed, capture: .empty, error: message)
        running = nil
        update {
            $0.phase = .idle
            $0.sessionId = nil
            $0.source = nil
            $0.startedAt = nil
            $0.maxDurationSeconds = nil
            $0.liveRmsDbfs = nil
            $0.lastError = message
            $0.lastReport = report
        }
        return .failed(message)
    }

    /// Ends the current session. Returns its report, or nil if no session was active.
    @discardableResult
    func stop(reason: EndReason) async -> SessionReport? {
        if let startTask { _ = await startTask.value }
        guard snapshot.phase == .active, running != nil else { return nil }
        // No suspension point from here on: a concurrent stop sees `.stopping`/`.idle` and returns nil.
        update { $0.phase = .stopping }
        limitTask?.cancel()
        levelTask?.cancel()
        limitTask = nil
        levelTask = nil
        let capture = driver.stop()
        let report = makeReport(reason: reason, capture: capture, error: nil)
        running = nil
        update {
            $0.phase = .idle
            $0.sessionId = nil
            $0.source = nil
            $0.startedAt = nil
            $0.maxDurationSeconds = nil
            $0.liveRmsDbfs = nil
            $0.lastReport = report
        }
        return report
    }

    /// Appends a diagnostic event to the running session's report (no-op when idle).
    func note(_ name: String, _ detail: String? = nil) {
        guard let id = running?.id else { return }
        handle(.note(name, detail), sessionId: id)
    }

    /// Bounded diagnostic capture through the same lifecycle (no second audio engine).
    func probe(duration: Duration) async -> (outcome: StartOutcome, report: SessionReport?) {
        let outcome = await start(source: .probe, maxDuration: duration + .seconds(1))
        guard case .started(let id) = outcome else {
            return (outcome, outcome.isFailure ? snapshot.lastReport : nil)
        }
        try? await Task.sleep(for: duration)
        if running?.id == id, let report = await stop(reason: .probeComplete) { return (outcome, report) }
        return (outcome, snapshot.lastReport?.sessionId == id ? snapshot.lastReport : nil)
    }

    // MARK: Internals

    private func makeReport(reason: EndReason, capture: CaptureSummary, error: String?) -> SessionReport {
        let current = running ?? Running(
            id: UUID(), source: .appButton, requestedAt: Date(), startContext: driver.lifecycleContext()
        )
        return SessionReport(
            sessionId: current.id,
            source: current.source,
            startedAt: current.requestedAt,
            endedAt: Date(),
            endReason: reason,
            startContext: current.startContext,
            format: current.format,
            capture: capture,
            events: current.events,
            error: error
        )
    }

    private func handle(_ event: DriverEvent, sessionId: UUID) {
        guard var current = running, current.id == sessionId else { return }
        let t = (Date().timeIntervalSince(current.requestedAt) * 1000).rounded() / 1000
        switch event {
        case .note(let name, let detail):
            current.events.append(SessionEvent(t: t, name: name, detail: detail))
            running = current
        case .interrupted(let detail):
            current.events.append(SessionEvent(t: t, name: "interrupted", detail: detail))
            running = current
            Task { await self.stopIfCurrent(sessionId, reason: .interrupted) }
        case .mediaServicesReset:
            current.events.append(SessionEvent(t: t, name: "mediaServicesReset", detail: nil))
            running = current
            Task { await self.stopIfCurrent(sessionId, reason: .mediaServicesReset) }
        }
    }

    private func stopIfCurrent(_ id: UUID, reason: EndReason) async {
        guard running?.id == id else { return }
        await stop(reason: reason)
    }

    private func scheduleLimit(id: UUID, after duration: Duration) {
        limitTask = Task { [weak self] in
            try? await Task.sleep(for: duration)
            guard !Task.isCancelled else { return }
            await self?.stopIfCurrent(id, reason: .timeLimit)
        }
    }

    private func scheduleLevels(id: UUID) {
        levelTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .milliseconds(250))
                guard let self, !Task.isCancelled, self.running?.id == id else { return }
                let rms = self.driver.liveRms()
                self.update { $0.liveRmsDbfs = rms.map(AudioLevelStats.dbfs) }
            }
        }
    }

    static func describe(_ error: Error) -> String {
        let ns = error as NSError
        if ns.domain == NSOSStatusErrorDomain || ns.domain == "com.apple.coreaudio.avfaudio" {
            return "\(ns.domain) \(ns.code) '\(fourCC(ns.code))'"
        }
        return error.localizedDescription
    }

    /// Core Audio errors are four-character codes (e.g. '!rec', '!pri'); show them readably.
    static func fourCC(_ code: Int) -> String {
        let value = UInt32(truncatingIfNeeded: code)
        let bytes = [24, 16, 8, 0].map { UInt8((value >> UInt32($0)) & 0xFF) }
        guard bytes.allSatisfy({ $0 >= 0x20 && $0 < 0x7F }) else { return String(code) }
        return String(decoding: bytes, as: UTF8.self)
    }
}

extension StartOutcome {
    var isFailure: Bool {
        if case .failed = self { return true }
        return false
    }
}
