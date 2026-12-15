import AppIntents
import XCTest
@testable import App

/// Fake audio driver: no audio hardware involved. Tests the shared session lifecycle only.
@MainActor
final class FakeDriver: AudioSessionDriving {
    var permission: MicPermission = .granted
    var grantOnRequest = true
    var startDelay: Duration = .zero
    var startError: Error?
    private(set) var startCalls = 0
    private(set) var stopCalls = 0
    private(set) var onEvent: (@MainActor (DriverEvent) -> Void)?

    func requestPermission() async -> Bool {
        permission = grantOnRequest ? .granted : .denied
        return grantOnRequest
    }

    func lifecycleContext() -> LifecycleContext {
        LifecycleContext(applicationState: "active", protectedDataAvailable: true, secondsSinceProcessStart: 1)
    }

    func start(onEvent: @escaping @MainActor (DriverEvent) -> Void) async throws -> CaptureFormat {
        startCalls += 1
        self.onEvent = onEvent
        if startDelay > .zero { try await Task.sleep(for: startDelay) }
        if let startError { throw startError }
        return CaptureFormat(
            sampleRate: 48_000, channelCount: 1, voiceProcessing: true,
            category: "AVAudioSessionCategoryPlayAndRecord", mode: "AVAudioSessionModeVoiceChat",
            inputs: ["MicrophoneBuiltIn"], outputs: ["Speaker"]
        )
    }

    func liveRms() -> Double? { 0.1 }

    func stop() -> CaptureSummary {
        stopCalls += 1
        return CaptureSummary(frames: 4800, buffers: 2, rmsDbfs: -20, peakDbfs: -6, backgroundFrames: 0, lockedFrames: 0)
    }
}

/// Manually advanced sleeper for deterministic time-limit tests (KI-031-F). `sleep` suspends until
/// `elapse()`; `waitForRequest()` returns once a sleep has been requested.
actor ManualSleeper {
    private(set) var requested: [Duration] = []
    private var sleeping: [CheckedContinuation<Void, Never>] = []
    private var requestWaiters: [CheckedContinuation<Void, Never>] = []

    func sleep(for duration: Duration) async {
        requested.append(duration)
        let waiters = requestWaiters
        requestWaiters = []
        for waiter in waiters { waiter.resume() }
        await withCheckedContinuation { sleeping.append($0) }
    }

    func waitForRequest() async {
        if !requested.isEmpty { return }
        await withCheckedContinuation { requestWaiters.append($0) }
    }

    func elapse() {
        let ready = sleeping
        sleeping = []
        for continuation in ready { continuation.resume() }
    }
}

struct FakeError: LocalizedError {
    var errorDescription: String? { "fake start failure" }
}

@MainActor
final class AuraSessionControllerTests: XCTestCase {
    private var driver: FakeDriver!
    private var controller: AuraSessionController!

    override func setUp() async throws {
        driver = FakeDriver()
        controller = AuraSessionController(driver: driver)
    }

    private func waitUntil(_ condition: () -> Bool, timeout: Duration = .seconds(2)) async {
        let deadline = ContinuousClock.now + timeout
        while !condition(), ContinuousClock.now < deadline {
            try? await Task.sleep(for: .milliseconds(10))
        }
    }

    func testRepeatedStartJoinsTheActiveSession() async {
        let first = await controller.start(source: .appButton)
        guard case .started(let id) = first else { return XCTFail("expected started, got \(first)") }
        let second = await controller.start(source: .appIntent)
        XCTAssertEqual(second, .alreadyActive(id))
        XCTAssertEqual(driver.startCalls, 1)
        XCTAssertEqual(controller.snapshot.phase, .active)
        XCTAssertEqual(controller.snapshot.source, .appButton)
    }

    func testConcurrentStartsCreateOneSession() async {
        driver.startDelay = .milliseconds(100)
        let a = Task { await self.controller.start(source: .appButton) }
        let b = Task { await self.controller.start(source: .appIntent) }
        let results = [await a.value, await b.value]
        XCTAssertEqual(driver.startCalls, 1)
        let started = results.compactMap { result -> UUID? in
            if case .started(let id) = result { return id }
            return nil
        }
        let joined = results.compactMap { result -> UUID? in
            if case .alreadyActive(let id) = result { return id }
            return nil
        }
        XCTAssertEqual(started.count, 1)
        XCTAssertEqual(joined, started)
    }

    func testStopIsIdempotent() async {
        _ = await controller.start(source: .appButton)
        let report = await controller.stop(reason: .user)
        XCTAssertEqual(report?.endReason, .user)
        XCTAssertEqual(report?.capture.frames, 4800)
        let again = await controller.stop(reason: .user)
        XCTAssertNil(again)
        XCTAssertEqual(driver.stopCalls, 1)
        XCTAssertEqual(controller.snapshot.phase, .idle)
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .user)
    }

    func testStopWithoutSessionDoesNothing() async {
        let report = await controller.stop(reason: .stopIntent)
        XCTAssertNil(report)
        XCTAssertEqual(driver.stopCalls, 0)
    }

    func testStopDuringStartWaitsAndThenStops() async {
        driver.startDelay = .milliseconds(100)
        let start = Task { await self.controller.start(source: .appIntent) }
        await waitUntil { self.controller.snapshot.phase == .starting }
        XCTAssertEqual(controller.snapshot.phase, .starting)
        let report = await controller.stop(reason: .stopIntent)
        _ = await start.value
        XCTAssertEqual(report?.endReason, .stopIntent)
        XCTAssertEqual(driver.startCalls, 1)
        XCTAssertEqual(driver.stopCalls, 1)
        XCTAssertEqual(controller.snapshot.phase, .idle)
    }

    func testStartFailureIsReportedAndRetryWorks() async {
        driver.startError = FakeError()
        let failed = await controller.start(source: .appIntent)
        XCTAssertEqual(failed, .failed("fake start failure"))
        XCTAssertEqual(controller.snapshot.phase, .idle)
        XCTAssertEqual(controller.snapshot.lastError, "fake start failure")
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .startFailed)

        driver.startError = nil
        let retried = await controller.start(source: .appIntent)
        guard case .started = retried else { return XCTFail("expected started, got \(retried)") }
        XCTAssertNil(controller.snapshot.lastError)
    }

    func testDeniedPermissionNeverStartsAudio() async {
        driver.permission = .prompt
        driver.grantOnRequest = false
        let outcome = await controller.start(source: .appIntent)
        XCTAssertEqual(outcome, .failed("Microphone permission not granted"))
        XCTAssertEqual(driver.startCalls, 0)
        XCTAssertEqual(controller.snapshot.permission, .denied)
    }

    func testInterruptionEndsTheSession() async {
        _ = await controller.start(source: .appIntent)
        driver.onEvent?(.note("routeChange", "reason=1"))
        driver.onEvent?(.interrupted("began reason=0"))
        await waitUntil { self.controller.snapshot.phase == .idle }
        let report = controller.snapshot.lastReport
        XCTAssertEqual(report?.endReason, .interrupted)
        XCTAssertEqual(report?.events.map(\.name), ["routeChange", "interrupted"])
        XCTAssertEqual(driver.stopCalls, 1)
    }

    // KI-031-F (owner-approved 2026-12-15): the limit is driven by an injected sleeper instead of a 2 s
    // wall-clock wait, so host-app main-thread stalls (KI-031) cannot fail the test. Same assertion.
    func testSessionsAreTimeBounded() async {
        let sleeper = ManualSleeper()
        controller = AuraSessionController(driver: driver, limitSleep: { await sleeper.sleep(for: $0) })
        _ = await controller.start(source: .appButton, maxDuration: .milliseconds(100))
        let limit = controller.pendingLimitTask
        XCTAssertNotNil(limit)
        await sleeper.waitForRequest()
        let requested = await sleeper.requested
        XCTAssertEqual(requested, [.milliseconds(100)])
        XCTAssertEqual(controller.snapshot.phase, .active, "must not end before the limit elapses")
        await sleeper.elapse()
        await limit?.value
        XCTAssertEqual(controller.snapshot.phase, .idle)
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .timeLimit)
    }

    // Regression coverage of the real production timeout path (default sleeper, continuous clock).
    // Awaits the limit task itself rather than polling against a wall-clock budget.
    func testProductionTimeLimitEndsTheSessionOnTheRealClock() async {
        let started = ContinuousClock.now
        _ = await controller.start(source: .appButton, maxDuration: .milliseconds(100))
        let limit = controller.pendingLimitTask
        XCTAssertNotNil(limit)
        await limit?.value
        XCTAssertGreaterThanOrEqual(ContinuousClock.now - started, .milliseconds(100))
        XCTAssertEqual(controller.snapshot.phase, .idle)
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .timeLimit)
    }

    func testObserversSeeEveryPhase() async {
        var phases: [SessionPhase] = []
        controller.addObserver { snapshot in
            if phases.last != snapshot.phase { phases.append(snapshot.phase) }
        }
        _ = await controller.start(source: .appButton)
        await controller.stop(reason: .user)
        XCTAssertEqual(phases, [.idle, .starting, .active, .stopping, .idle])
    }

    func testProbeUsesTheSameLifecycleAndRefusesDuplicates() async {
        let (outcome, report) = await controller.probe(duration: .milliseconds(50))
        guard case .started = outcome else { return XCTFail("expected started, got \(outcome)") }
        XCTAssertEqual(report?.endReason, .probeComplete)
        XCTAssertEqual(report?.source, .probe)

        _ = await controller.start(source: .appButton)
        let (busy, none) = await controller.probe(duration: .milliseconds(50))
        guard case .alreadyActive = busy else { return XCTFail("expected alreadyActive, got \(busy)") }
        XCTAssertNil(none)
        XCTAssertEqual(driver.startCalls, 2)
    }

    func testFourCharacterCodes() {
        XCTAssertEqual(AuraSessionController.fourCC(0x2172_6563), "!rec")
        XCTAssertEqual(AuraSessionController.fourCC(-50), "-50")
    }

    func testSnapshotJSONIsSerializableAndOmitsMissingValues() async throws {
        _ = await controller.start(source: .appIntent)
        await controller.stop(reason: .user)
        let json = SessionJSON.snapshot(controller.snapshot)
        XCTAssertTrue(JSONSerialization.isValidJSONObject(json))
        XCTAssertEqual(json["phase"] as? String, "idle")
        XCTAssertNil(json["sessionId"])
        let report = try XCTUnwrap(json["lastReport"] as? [String: Any])
        XCTAssertEqual(report["source"] as? String, "app-intent")
        XCTAssertEqual(report["endReason"] as? String, "user")

        let probe = SessionJSON.probe(outcome: .failed("x"), report: nil, permission: .denied)
        XCTAssertTrue(JSONSerialization.isValidJSONObject(probe))
        XCTAssertEqual(probe["platform"] as? String, "ios")
        XCTAssertEqual(probe["captured"] as? Bool, false)
        XCTAssertEqual(probe["error"] as? String, "x")
    }

    func testIntentPoliciesMatchTheDesign() {
        XCTAssertEqual(StartConversationIntent.authenticationPolicy, .requiresAuthentication)
        XCTAssertEqual(StartConversationIntent.supportedModes, .foreground)
        XCTAssertEqual(StopConversationIntent.authenticationPolicy, .alwaysAllowed)
        // KI-022 diagnostics must not change how the stop intent runs.
        XCTAssertEqual(StopConversationIntent.supportedModes, .background)
        // ADR-0008 experiment: runs locked, in the background, without opening Aura.
        XCTAssertEqual(StartLockScreenCheckIntent.authenticationPolicy, .alwaysAllowed)
        XCTAssertEqual(StartLockScreenCheckIntent.supportedModes, .background)
        XCTAssertFalse(EndAuraSessionIntent.isDiscoverable)
        // Talk to Aura, lock screen check (ADR-0008), Stop.
        XCTAssertEqual(AuraShortcuts.appShortcuts.count, 3)
    }
}

/// KI-022 diagnostic-only change: `StopConversationIntent` records what it found and reports
/// success only when a session was stopped. Fake audio driver and fake ActivityKit host; the real
/// on-device log implementation writes to a temporary directory.
@MainActor
final class StopIntentDiagnosticsTests: XCTestCase {
    private var driver: FakeDriver!
    private var controller: AuraSessionController!
    private var host: FakeActivityHost!
    private var coordinator: LiveActivitySessionCoordinator!
    private var logURL: URL!
    private var log: AuraDiagnosticsLog!

    override func setUp() async throws {
        driver = FakeDriver()
        controller = AuraSessionController(driver: driver)
        host = FakeActivityHost()
        coordinator = LiveActivitySessionCoordinator(controller: controller, host: host)
        logURL = FileManager.default.temporaryDirectory
            .appendingPathComponent("aura-diag-\(UUID().uuidString)", isDirectory: true)
            .appendingPathComponent("ki022-diagnostics.json")
        log = AuraDiagnosticsLog(url: logURL)
        controller.diagnostics = log
    }

    override func tearDown() async throws {
        try? FileManager.default.removeItem(at: logURL.deletingLastPathComponent())
    }

    private func runner() -> StopIntentRunner {
        StopIntentRunner(
            controller: controller, liveActivity: coordinator, log: log,
            executionMode: "background", canContinueInForeground: false,
            liveActivityGrace: .milliseconds(200)
        )
    }

    func testStopRequestEndsLiveActivitySessionAndRecordsEvidence() async throws {
        guard case .started(let id) = await coordinator.start() else { return XCTFail("not started") }
        XCTAssertEqual(host.live.count, 1)

        let record = await runner().run()

        XCTAssertEqual(record.outcome, .stopped)
        XCTAssertEqual(record.resultMessage, "Aura stopped listening.")
        XCTAssertTrue(record.sessionFound)
        XCTAssertEqual(record.controllerPhase, "active")
        XCTAssertEqual(record.activeSessionId, id)
        XCTAssertEqual(record.activeSessionSource, "audio-recording-intent")
        XCTAssertTrue(record.terminationRequested)
        XCTAssertEqual(record.microphoneStopped, true)
        XCTAssertEqual(record.endedSessionId, id)
        XCTAssertEqual(record.endReason, "stop-intent")
        XCTAssertTrue(record.liveActivityCoupled)
        XCTAssertEqual(record.liveActivitiesBefore, 1)
        XCTAssertEqual(record.liveActivitiesAfter, 0)
        XCTAssertEqual(record.liveActivityTermination, .completed)
        XCTAssertEqual(record.processId, ProcessInfo.processInfo.processIdentifier)
        XCTAssertEqual(record.controllerInstanceId, controller.instanceId)
        XCTAssertEqual(record.executionMode, "background")
        XCTAssertEqual(record.deviceLock, "unlocked-or-no-passcode")
        XCTAssertNotNil(record.completedAt)

        XCTAssertEqual(driver.stopCalls, 1)
        XCTAssertEqual(controller.snapshot.phase, .idle)
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .stopIntent)
        XCTAssertTrue(host.live.isEmpty, "Live Activity must be ended by the time the intent returns")
    }

    func testStopRequestWithoutSessionIsReportedAsNoActiveSession() async {
        let record = await runner().run()

        XCTAssertEqual(record.outcome, .noActiveSession)
        XCTAssertFalse(record.sessionFound)
        XCTAssertNil(record.activeSessionId)
        XCTAssertEqual(record.controllerPhase, "idle")
        XCTAssertEqual(record.microphoneStopped, false)
        XCTAssertNil(record.endedSessionId)
        XCTAssertEqual(record.liveActivityTermination, .notApplicable)
        XCTAssertEqual(driver.stopCalls, 0)
        let message = try? XCTUnwrap(record.resultMessage)
        XCTAssertTrue(message?.hasPrefix("No active Aura session was found, so nothing was stopped.") == true, "\(String(describing: message))")
        XCTAssertFalse(message?.contains("stopped listening") == true, "must not claim success")
        XCTAssertTrue(message?.contains(String(record.invocationId.uuidString.prefix(8))) == true)
    }

    func testStopRequestEndsInAppSessionWithoutLiveActivity() async {
        guard case .started(let id) = await controller.start(source: .appButton) else { return XCTFail("not started") }
        let record = await runner().run()
        XCTAssertEqual(record.outcome, .stopped)
        XCTAssertEqual(record.endedSessionId, id)
        XCTAssertFalse(record.liveActivityCoupled)
        XCTAssertEqual(record.liveActivityTermination, .notApplicable)
    }

    func testRemainingLiveActivityIsNotReportedAsSuccess() async throws {
        _ = await controller.start(source: .appButton)
        // An Aura Live Activity the coordinator does not own (e.g. left by another code path).
        _ = try host.start(.init(status: .listening, startedAt: Date(), endsBy: Date().addingTimeInterval(60)))

        let record = await runner().run()

        XCTAssertEqual(record.microphoneStopped, true)
        XCTAssertEqual(record.liveActivitiesAfter, 1)
        XCTAssertEqual(record.liveActivityTermination, .incomplete)
        XCTAssertEqual(record.outcome, .liveActivityRemaining)
        XCTAssertNotEqual(record.resultMessage, "Aura stopped listening.")
    }

    func testPendingRecordIsPersistedBeforeTheStop() async {
        _ = await controller.start(source: .appIntent)
        var seenWhileStopping: [StopIntentRecord] = []
        let currentLog: AuraDiagnosticsLog = log
        controller.addObserver { snapshot in
            if snapshot.phase == .stopping { seenWhileStopping = currentLog.load().stopIntents }
        }
        let record = await runner().run()
        XCTAssertEqual(seenWhileStopping.map(\.invocationId), [record.invocationId])
        XCTAssertEqual(seenWhileStopping.first?.outcome, .pending)
        XCTAssertEqual(seenWhileStopping.first?.liveActivityTermination, .notMeasured)
    }

    func testRecordsAreReadableByAnotherLogInstance() async {
        // Another process reads the same file: simulated by a second log instance on the same URL.
        guard case .started(let id) = await controller.start(source: .appIntent) else { return XCTFail("not started") }
        let record = await runner().run()
        let other = AuraDiagnosticsLog(url: logURL).load()
        // Dates are stored with millisecond precision, so compare fields rather than whole records.
        XCTAssertEqual(other.stopIntents.map(\.invocationId), [record.invocationId])
        let stored = try? XCTUnwrap(other.stopIntents.first)
        XCTAssertEqual(stored?.outcome, .stopped)
        XCTAssertEqual(stored?.endedSessionId, id)
        XCTAssertEqual(stored?.controllerInstanceId, controller.instanceId)
        XCTAssertEqual(stored?.processId, record.processId)
        XCTAssertEqual(stored.map { abs($0.invokedAt.timeIntervalSince(record.invokedAt)) < 0.002 }, true)
        XCTAssertEqual(other.sessions.count, 1)
        let session = other.sessions[0]
        XCTAssertEqual(session.sessionId, id)
        XCTAssertEqual(session.source, "app-intent")
        XCTAssertEqual(session.processId, ProcessInfo.processInfo.processIdentifier)
        XCTAssertEqual(session.controllerInstanceId, controller.instanceId)
        XCTAssertEqual(session.endReason, "stop-intent")
        XCTAssertNotNil(session.endedAt)
    }

    func testLogIsBoundedAndClearable() async {
        for _ in 0..<(AuraDiagnosticsLog.limit + 5) { _ = await runner().run() }
        XCTAssertEqual(log.load().stopIntents.count, AuraDiagnosticsLog.limit)
        log.clear()
        XCTAssertEqual(log.load(), DiagnosticsFile())
    }

    func testUnwritableLogKeepsRecordInMemoryAndReportsTheError() async {
        let blocker = FileManager.default.temporaryDirectory.appendingPathComponent("aura-blocker-\(UUID().uuidString)")
        FileManager.default.createFile(atPath: blocker.path, contents: Data())
        defer { try? FileManager.default.removeItem(at: blocker) }
        log = AuraDiagnosticsLog(url: blocker.appendingPathComponent("sub/ki022.json"))
        let record = await runner().run()
        XCTAssertEqual(log.load().stopIntents, [record])
        XCTAssertNotNil(log.lastError)
        let report = SessionJSON.diagnostics(log: log, controller: controller)
        XCTAssertNotNil(report["storageError"] as? String)
    }

    func testDiagnosticReportIsCompleteAndSerializable() async throws {
        _ = await controller.start(source: .appIntent)
        _ = await runner().run()
        let missing = await runner().run()

        let json = SessionJSON.diagnostics(log: log, controller: controller)
        XCTAssertTrue(JSONSerialization.isValidJSONObject(json))
        XCTAssertEqual(json["kind"] as? String, "aura-ki022-diagnostics")
        let current = try XCTUnwrap(json["currentProcess"] as? [String: Any])
        XCTAssertEqual(current["controllerInstanceId"] as? String, controller.instanceId.uuidString)
        XCTAssertEqual(current["processId"] as? Int, Int(ProcessInfo.processInfo.processIdentifier))
        let app = try XCTUnwrap(json["app"] as? [String: Any])
        XCTAssertFalse((app["iosVersion"] as? String ?? "").isEmpty)

        let intents = try XCTUnwrap(json["stopIntents"] as? [[String: Any]])
        XCTAssertEqual(intents.map { $0["outcome"] as? String }, ["stopped", "no-active-session"])
        let last = try XCTUnwrap(intents.last)
        XCTAssertEqual(last["invocationId"] as? String, missing.invocationId.uuidString)
        XCTAssertEqual(last["sessionFound"] as? Bool, false)
        XCTAssertNotNil(last["invokedAt"] as? String)
        XCTAssertEqual(last["deviceLock"] as? String, "unlocked-or-no-passcode")
        let sessions = try XCTUnwrap(json["sessions"] as? [[String: Any]])
        XCTAssertEqual(sessions.count, 1)
        XCTAssertEqual(sessions[0]["endReason"] as? String, "stop-intent")

        let session = try XCTUnwrap(json["session"] as? [String: Any])
        let lastReport = try XCTUnwrap(session["lastReport"] as? [String: Any])
        XCTAssertEqual(lastReport["controllerInstanceId"] as? String, controller.instanceId.uuidString)
        XCTAssertNotNil(lastReport["processId"] as? Int)

        let text = SessionJSON.text(json)
        XCTAssertTrue(text.contains("\"no-active-session\""))
    }

    func testIntentHelpersAndErrorText() {
        XCTAssertEqual(StopConversationIntent.describe(.background), "background")
        XCTAssertEqual(StopConversationIntent.describe(.foreground), "foreground")
        let error = AuraIntentError.stopNotPerformed("No active Aura session was found, so nothing was stopped.")
        XCTAssertEqual(
            String(localized: error.localizedStringResource),
            "No active Aura session was found, so nothing was stopped."
        )
        XCTAssertEqual(StopIntentRecord.deviceLock(protectedDataAvailable: false), "locked")
    }
}
