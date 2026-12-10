import ActivityKit
import Foundation

/// ActivityKit behind the coordinator. `ActivityKitHost` is the real one; unit tests inject a fake.
@MainActor
protocol LiveActivityHosting: AnyObject {
    var activitiesEnabled: Bool { get }
    /// Requests a Live Activity and returns its id. Throws `ActivityAuthorizationError` etc.
    func start(_ state: AuraActivityAttributes.ContentState) throws -> String
    func update(id: String, _ state: AuraActivityAttributes.ContentState) async
    /// Ends the activity and removes it from the Lock Screen immediately.
    func end(id: String, _ final: AuraActivityAttributes.ContentState) async
    /// Calls `onEnd` once if the person dismisses the activity or the system ends it.
    func observeEnd(id: String, _ onEnd: @escaping @MainActor (String) -> Void)
    /// Aura Live Activities the system still reports as not ended/dismissed (KI-022 diagnostics).
    var activeActivityCount: Int { get }
}

/// Couples one Live Activity to one `AuraSessionController` session (M0.1 lock-screen experiment).
///
/// There is no second audio path: the microphone is always started and stopped by
/// `AuraSessionController.shared`. This type only keeps the Live Activity and the session alive
/// together, in both directions:
/// - the Live Activity is requested **before** the microphone starts; if that fails, the microphone
///   is never started (Apple: an `AudioRecordingIntent` recording stops without a Live Activity);
/// - when the session ends for any reason (time limit, Stop intent, app button, interruption,
///   start failure) the Live Activity is ended and removed;
/// - when the person dismisses the Live Activity or the system ends it, the session is stopped.
@MainActor
final class LiveActivitySessionCoordinator {
    static let shared = LiveActivitySessionCoordinator(controller: .shared, host: ActivityKitHost())

    private let controller: AuraSessionController
    private let host: LiveActivityHosting
    private var current: (activityId: String, sessionId: UUID)?
    private var inFlight: Task<StartOutcome, Never>?
    private var pendingEnd: Task<Void, Never>?

    init(controller: AuraSessionController, host: LiveActivityHosting) {
        self.controller = controller
        self.host = host
        controller.addObserver { [weak self] snapshot in self?.sessionChanged(snapshot) }
    }

    /// Id of the Live Activity coupled to the running session, if any (for tests and diagnostics).
    var activityId: String? { current?.activityId }

    /// Aura Live Activities still active according to the system (KI-022 diagnostics).
    var activeActivityCount: Int { host.activeActivityCount }

    /// Waits until a Live Activity end triggered by a session end has completed (KI-022 diagnostics:
    /// lets the stop intent report whether Live Activity termination actually finished).
    func settle() async {
        await pendingEnd?.value
    }

    func start(maxDuration: Duration = AuraSessionController.defaultMaxDuration) async -> StartOutcome {
        if let inFlight {
            let outcome = await inFlight.value
            if case .started(let id) = outcome { return .alreadyActive(id) }
            return outcome
        }
        let task = Task { @MainActor in await self.performStart(maxDuration: maxDuration) }
        inFlight = task
        let outcome = await task.value
        inFlight = nil
        return outcome
    }

    private func performStart(maxDuration: Duration) async -> StartOutcome {
        if let current, controller.snapshot.sessionId == current.sessionId {
            return .alreadyActive(current.sessionId)
        }
        guard host.activitiesEnabled else {
            return .failed("Live Activities are turned off for Aura (Settings › Aura › Live Activities).")
        }
        let requested = Date()
        let activityId: String
        do {
            activityId = try host.start(.init(
                status: .listening, startedAt: requested, endsBy: requested.addingTimeInterval(Self.seconds(maxDuration))
            ))
        } catch {
            return .failed("Could not start the Live Activity: \(AuraSessionController.describe(error))")
        }

        let outcome = await controller.start(source: .audioRecordingIntent, maxDuration: maxDuration)
        let sessionId: UUID
        switch outcome {
        case .started(let id), .alreadyActive(let id):
            sessionId = id
        case .failed:
            await host.end(id: activityId, Self.ended(startedAt: requested, endsBy: requested))
            return outcome
        }
        // The session may already have ended (e.g. an immediate interruption) while we awaited.
        guard controller.snapshot.sessionId == sessionId, controller.snapshot.phase == .active else {
            await host.end(id: activityId, Self.ended(startedAt: requested, endsBy: requested))
            return outcome
        }
        current = (activityId, sessionId)
        // Align the timer with the session's real start and limit (also when joining a session
        // that the in-app button started earlier).
        let startedAt = controller.snapshot.startedAt ?? requested
        let limit = controller.snapshot.maxDurationSeconds ?? Self.seconds(maxDuration)
        await host.update(id: activityId, .init(
            status: .listening, startedAt: startedAt, endsBy: startedAt.addingTimeInterval(limit)
        ))
        controller.note("liveActivityStarted")
        host.observeEnd(id: activityId) { [weak self] state in
            self?.activityEnded(activityId: activityId, state: state)
        }
        return outcome
    }

    /// Session → Live Activity: end the activity once its session is gone.
    private func sessionChanged(_ snapshot: SessionSnapshot) {
        guard let current, snapshot.sessionId != current.sessionId else { return }
        self.current = nil
        let report = snapshot.lastReport
        let startedAt = report?.startedAt ?? Date()
        pendingEnd = Task {
            await self.host.end(id: current.activityId, Self.ended(startedAt: startedAt, endsBy: report?.endedAt ?? Date()))
        }
    }

    /// Live Activity → session: stop the microphone when the activity is dismissed or ended.
    private func activityEnded(activityId: String, state: String) {
        guard let current, current.activityId == activityId else { return }
        self.current = nil
        guard controller.snapshot.sessionId == current.sessionId else { return }
        controller.note("liveActivityEnded", state)
        Task { await self.controller.stop(reason: .liveActivityEnded) }
    }

    private static func ended(startedAt: Date, endsBy: Date) -> AuraActivityAttributes.ContentState {
        .init(status: .ended, startedAt: startedAt, endsBy: max(startedAt, endsBy), endedAt: Date())
    }

    private static func seconds(_ duration: Duration) -> TimeInterval {
        Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
    }
}

/// Real ActivityKit host.
@MainActor
final class ActivityKitHost: LiveActivityHosting {
    private var activities: [String: Activity<AuraActivityAttributes>] = [:]
    private var watchers: [String: Task<Void, Never>] = [:]

    var activitiesEnabled: Bool { ActivityAuthorizationInfo().areActivitiesEnabled }

    var activeActivityCount: Int {
        Activity<AuraActivityAttributes>.activities.filter {
            $0.activityState != .ended && $0.activityState != .dismissed
        }.count
    }

    func start(_ state: AuraActivityAttributes.ContentState) throws -> String {
        let activity = try Activity.request(
            attributes: AuraActivityAttributes(),
            content: .init(state: state, staleDate: state.endsBy),
            pushType: nil
        )
        activities[activity.id] = activity
        return activity.id
    }

    func update(id: String, _ state: AuraActivityAttributes.ContentState) async {
        await activities[id]?.update(.init(state: state, staleDate: state.endsBy))
    }

    func end(id: String, _ final: AuraActivityAttributes.ContentState) async {
        watchers.removeValue(forKey: id)?.cancel()
        guard let activity = activities.removeValue(forKey: id) else { return }
        await activity.end(.init(state: final, staleDate: nil), dismissalPolicy: .immediate)
    }

    func observeEnd(id: String, _ onEnd: @escaping @MainActor (String) -> Void) {
        guard let activity = activities[id] else { return onEnd("missing") }
        watchers[id] = Task { @MainActor in
            for await state in activity.activityStateUpdates {
                if state == .dismissed || state == .ended {
                    onEnd(String(describing: state))
                    return
                }
            }
        }
    }

    /// A new process cannot own a running microphone session, so any Aura Live Activity that
    /// exists at launch is left over from a previous process (crash, termination) and is removed.
    /// The list is captured synchronously at launch, before any intent can start a new activity.
    static func endActivitiesFromPreviousProcess() {
        let stale = Activity<AuraActivityAttributes>.activities
        guard !stale.isEmpty else { return }
        Task {
            for activity in stale { await activity.end(nil, dismissalPolicy: .immediate) }
        }
    }
}
