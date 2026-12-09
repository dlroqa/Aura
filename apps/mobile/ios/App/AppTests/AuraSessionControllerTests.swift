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

    func testSessionsAreTimeBounded() async {
        _ = await controller.start(source: .appButton, maxDuration: .milliseconds(100))
        await waitUntil { self.controller.snapshot.phase == .idle }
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
        // ADR-0008 experiment: runs locked, in the background, without opening Aura.
        XCTAssertEqual(StartLockScreenCheckIntent.authenticationPolicy, .alwaysAllowed)
        XCTAssertEqual(StartLockScreenCheckIntent.supportedModes, .background)
        XCTAssertFalse(EndAuraSessionIntent.isDiscoverable)
        // Talk to Aura, lock screen check (ADR-0008), Stop.
        XCTAssertEqual(AuraShortcuts.appShortcuts.count, 3)
    }
}
