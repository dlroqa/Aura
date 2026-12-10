import ActivityKit
import XCTest
@testable import App

/// Fake ActivityKit: records calls; no system Live Activity involved.
@MainActor
final class FakeActivityHost: LiveActivityHosting {
    var activitiesEnabled = true
    var startError: Error?
    private(set) var started: [String] = []
    private(set) var ended: [String: AuraActivityAttributes.ContentState] = [:]
    private(set) var updates: [String: [AuraActivityAttributes.ContentState]] = [:]
    private var onEnd: [String: @MainActor (String) -> Void] = [:]

    func start(_ state: AuraActivityAttributes.ContentState) throws -> String {
        if let startError { throw startError }
        let id = "activity-\(started.count + 1)"
        started.append(id)
        return id
    }

    func update(id: String, _ state: AuraActivityAttributes.ContentState) async {
        updates[id, default: []].append(state)
    }

    func end(id: String, _ final: AuraActivityAttributes.ContentState) async {
        ended[id] = final
        onEnd[id] = nil
    }

    func observeEnd(id: String, _ onEnd: @escaping @MainActor (String) -> Void) {
        self.onEnd[id] = onEnd
    }

    /// Simulates the person swiping the Live Activity away (ActivityState.dismissed).
    func dismiss(_ id: String) {
        onEnd.removeValue(forKey: id)?("dismissed")
    }

    var live: [String] { started.filter { ended[$0] == nil } }

    var activeActivityCount: Int { live.count }
}

@MainActor
final class LiveActivitySessionCoordinatorTests: XCTestCase {
    private var driver: FakeDriver!
    private var controller: AuraSessionController!
    private var host: FakeActivityHost!
    private var coordinator: LiveActivitySessionCoordinator!

    override func setUp() async throws {
        driver = FakeDriver()
        controller = AuraSessionController(driver: driver)
        host = FakeActivityHost()
        coordinator = LiveActivitySessionCoordinator(controller: controller, host: host)
    }

    private func waitUntil(_ condition: () -> Bool, timeout: Duration = .seconds(2)) async {
        let deadline = ContinuousClock.now + timeout
        while !condition(), ContinuousClock.now < deadline {
            try? await Task.sleep(for: .milliseconds(10))
        }
    }

    func testStartCreatesOneActivityAndOneSession() async {
        let outcome = await coordinator.start()
        guard case .started = outcome else { return XCTFail("expected started, got \(outcome)") }
        XCTAssertEqual(host.started, ["activity-1"])
        XCTAssertEqual(host.live, ["activity-1"])
        XCTAssertEqual(driver.startCalls, 1)
        XCTAssertEqual(controller.snapshot.phase, .active)
        XCTAssertEqual(controller.snapshot.source, .audioRecordingIntent)
        // Timer aligned with the real session start and the controller's limit.
        let state = host.updates["activity-1"]?.last
        XCTAssertEqual(state?.status, .listening)
        XCTAssertEqual(state?.startedAt, controller.snapshot.startedAt)
        XCTAssertEqual(
            state.map { $0.endsBy.timeIntervalSince($0.startedAt) } ?? -1,
            Double(AuraSessionController.defaultMaxDuration.components.seconds),
            accuracy: 0.001
        )
    }

    func testNoMicrophoneWhenLiveActivitiesAreDisabled() async {
        host.activitiesEnabled = false
        let outcome = await coordinator.start()
        XCTAssertTrue(outcome.isFailure)
        XCTAssertEqual(driver.startCalls, 0, "the microphone must not start without a Live Activity")
        XCTAssertTrue(host.started.isEmpty)
        XCTAssertEqual(controller.snapshot.phase, .idle)
    }

    func testNoMicrophoneWhenTheActivityRequestFails() async {
        host.startError = FakeError()
        let outcome = await coordinator.start()
        XCTAssertEqual(outcome, .failed("Could not start the Live Activity: fake start failure"))
        XCTAssertEqual(driver.startCalls, 0)
    }

    func testActivityEndsWhenTheMicrophoneFailsToStart() async {
        driver.startError = FakeError()
        let outcome = await coordinator.start()
        XCTAssertTrue(outcome.isFailure)
        XCTAssertEqual(host.started, ["activity-1"])
        XCTAssertEqual(host.ended["activity-1"]?.status, .ended)
        XCTAssertNil(coordinator.activityId)
    }

    func testActivityEndsWhenTheSessionStopsForAnyReason() async {
        _ = await coordinator.start()
        await controller.stop(reason: .stopIntent)
        await waitUntil { self.host.ended["activity-1"] != nil }
        XCTAssertEqual(host.ended["activity-1"]?.status, .ended)
        XCTAssertNotNil(host.ended["activity-1"]?.endedAt)
        XCTAssertTrue(host.live.isEmpty)
    }

    func testActivityEndsAtTheSessionTimeLimit() async {
        _ = await coordinator.start(maxDuration: .milliseconds(100))
        await waitUntil { self.host.ended["activity-1"] != nil }
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .timeLimit)
        XCTAssertTrue(host.live.isEmpty)
    }

    func testActivityEndsWhenTheSessionIsInterrupted() async {
        _ = await coordinator.start()
        driver.onEvent?(.interrupted("began"))
        await waitUntil { self.host.ended["activity-1"] != nil }
        XCTAssertEqual(controller.snapshot.lastReport?.endReason, .interrupted)
        XCTAssertTrue(host.live.isEmpty)
    }

    func testDismissingTheActivityStopsTheMicrophone() async {
        _ = await coordinator.start()
        host.dismiss("activity-1")
        await waitUntil { self.controller.snapshot.phase == .idle }
        XCTAssertEqual(driver.stopCalls, 1)
        let report = controller.snapshot.lastReport
        XCTAssertEqual(report?.endReason, .liveActivityEnded)
        XCTAssertEqual(report?.events.map(\.name), ["liveActivityStarted", "liveActivityEnded"])
        XCTAssertNil(coordinator.activityId)
    }

    func testConcurrentStartsCreateOneActivity() async {
        driver.startDelay = .milliseconds(100)
        let a = Task { await self.coordinator.start() }
        let b = Task { await self.coordinator.start() }
        let results = [await a.value, await b.value]
        XCTAssertEqual(host.started.count, 1)
        XCTAssertEqual(driver.startCalls, 1)
        XCTAssertEqual(results.filter { if case .started = $0 { true } else { false } }.count, 1)
        XCTAssertEqual(results.filter { if case .alreadyActive = $0 { true } else { false } }.count, 1)
    }

    func testRepeatedStartWhileActiveReusesTheActivity() async {
        guard case .started(let id) = await coordinator.start() else { return XCTFail("not started") }
        let second = await coordinator.start()
        XCTAssertEqual(second, .alreadyActive(id))
        XCTAssertEqual(host.started.count, 1)
    }

    func testJoiningAnInAppSessionAttachesOneActivity() async {
        guard case .started(let id) = await controller.start(source: .appButton) else { return XCTFail("not started") }
        let outcome = await coordinator.start()
        XCTAssertEqual(outcome, .alreadyActive(id))
        XCTAssertEqual(driver.startCalls, 1, "no second audio session")
        XCTAssertEqual(host.live, ["activity-1"])
        await controller.stop(reason: .user)
        await waitUntil { self.host.live.isEmpty }
        XCTAssertTrue(host.live.isEmpty)
    }

    func testEndButtonIntentIsSafeWithoutASession() async throws {
        // EndAuraSessionIntent targets AuraSessionController.shared (real audio driver), so this
        // test only checks that it is safe when no session is running.
        _ = try await EndAuraSessionIntent().perform()
        XCTAssertEqual(AuraSessionController.shared.snapshot.phase, .idle)
    }
}

/// Real ActivityKit on the simulator (no microphone): checks that this build's configuration
/// (NSSupportsLiveActivities, widget extension, attributes) is accepted by the system and that an
/// activity can be started, observed and ended. Simulator evidence only, not iPhone evidence.
@MainActor
final class ActivityKitHostSimulatorTests: XCTestCase {
    func testRealLiveActivityStartsAndEnds() async throws {
        let host = ActivityKitHost()
        XCTAssertTrue(host.activitiesEnabled, "ActivityAuthorizationInfo().areActivitiesEnabled")
        let now = Date()
        let id = try host.start(.init(status: .listening, startedAt: now, endsBy: now.addingTimeInterval(60)))
        XCTAssertTrue(Activity<AuraActivityAttributes>.activities.contains { $0.id == id })
        await host.end(id: id, .init(status: .ended, startedAt: now, endsBy: now, endedAt: Date()))
        let deadline = ContinuousClock.now + .seconds(5)
        while ContinuousClock.now < deadline,
              Activity<AuraActivityAttributes>.activities.contains(where: { $0.id == id && $0.activityState == .active }) {
            try await Task.sleep(for: .milliseconds(50))
        }
        let state = Activity<AuraActivityAttributes>.activities.first { $0.id == id }?.activityState
        XCTAssertTrue(state == nil || state == .ended || state == .dismissed, "state after end: \(String(describing: state))")
    }
}
