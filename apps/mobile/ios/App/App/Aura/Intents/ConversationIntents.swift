import AppIntents

/// Error Siri speaks or shows when Aura cannot start. Message text comes from the audio stack.
enum AuraIntentError: Error, CustomLocalizedStringResourceConvertible {
    case couldNotStart(String)
    /// The stop intent did not end a session (KI-022). The message states what was observed.
    case stopNotPerformed(String)
    /// Locked-screen activation is switched off by the owner (ADR-0010 §4, KI-019).
    case notAllowed(String)

    var localizedStringResource: LocalizedStringResource {
        switch self {
        case .couldNotStart(let message): "Aura could not start listening. \(message)"
        case .stopNotPerformed(let message): "\(message)"
        case .notAllowed(let message): "\(message)"
        }
    }
}

/// "Hey Siri, talk to Aura." Siri only *activates* Aura: it does not hand over its microphone
/// stream or conversation. Aura opens in the foreground (the system runs `perform()` after
/// bringing the app forward) and starts its own audio session through the shared controller.
///
/// - `supportedModes = .foreground`: microphone capture is started by a visible app.
/// - `.requiresAuthentication`: on a locked iPhone the system asks the person to unlock first.
///   Whether a background/locked start is possible is a separate, unverified question tracked
///   in docs/validation/m0.1-ios-siri-activation.md — this intent does not claim it.
struct StartConversationIntent: AppIntent {
    static var title: LocalizedStringResource { "Talk to Aura" }
    static var description = IntentDescription(
        "Opens Aura and starts a voice session. In this build the session is an on-device audio check; nothing is recorded or sent."
    )
    static let supportedModes: IntentModes = .foreground
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresAuthentication

    @MainActor
    func perform() async throws -> some IntentResult {
        switch await AuraSessionController.shared.start(source: .appIntent) {
        case .started, .alreadyActive:
            return .result()
        case .failed(let message):
            throw AuraIntentError.couldNotStart(message)
        }
    }
}

/// Ends the current session. Stopping the microphone exposes no data, so it is allowed while
/// the device is locked and runs in the background.
///
/// KI-022 (diagnostic-only change, owner-authorised 2026-12-09): the stop itself is unchanged
/// (`AuraSessionController.stop(reason: .stopIntent)`, called exactly as before). Added:
/// - every invocation is recorded by `StopIntentRunner` (shown and copyable in the app);
/// - success is reported only when a session was actually stopped. "No session found" and other
///   non-success outcomes are thrown as errors, so Siri / Shortcuts / the Action button no longer
///   report a silent success. No root-cause fix is attempted here.
struct StopConversationIntent: AppIntent {
    static var title: LocalizedStringResource { "Stop Talking to Aura" }
    static var description = IntentDescription("Ends Aura's voice session and releases the microphone.")
    static let supportedModes: IntentModes = .background
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let mode = systemContext.currentMode
        let record = await StopIntentRunner(
            controller: .shared,
            liveActivity: .shared,
            log: .shared,
            executionMode: Self.describe(mode),
            canContinueInForeground: mode.canContinueInForeground
        ).run()
        let message = record.resultMessage ?? ""
        guard record.outcome == .stopped else { throw AuraIntentError.stopNotPerformed(message) }
        return .result(dialog: "\(message)")
    }

    static func describe(_ mode: IntentModes.Current) -> String {
        if mode == .background { return "background" }
        if mode == .foreground { return "foreground" }
        return String(describing: mode)
    }
}

/// The stop request plus its KI-022 evidence. Separate from the intent so unit tests can run it
/// against a fake audio driver and a fake Live Activity host.
@MainActor
struct StopIntentRunner {
    var controller: AuraSessionController
    var liveActivity: LiveActivitySessionCoordinator
    var log: AuraDiagnosticsLog
    var executionMode: String
    var canContinueInForeground: Bool?
    /// ActivityKit may report the new activity state shortly after `end` returns (the real-ActivityKit
    /// simulator test also polls), so a remaining activity is re-checked for up to this long.
    var liveActivityGrace: Duration = .seconds(2)

    func run() async -> StopIntentRecord {
        let context = controller.lifecycleContext()
        let before = controller.snapshot
        var record = StopIntentRecord(
            invocationId: UUID(),
            intent: "StopConversationIntent",
            invokedAt: Date(),
            completedAt: nil,
            processId: ProcessInfo.processInfo.processIdentifier,
            bundleId: Bundle.main.bundleIdentifier ?? "unknown",
            secondsSinceProcessStart: context.secondsSinceProcessStart,
            executionMode: executionMode,
            canContinueInForeground: canContinueInForeground,
            applicationState: context.applicationState,
            protectedDataAvailable: context.protectedDataAvailable,
            deviceLock: StopIntentRecord.deviceLock(protectedDataAvailable: context.protectedDataAvailable),
            controllerInstanceId: controller.instanceId,
            controllerPhase: before.phase.rawValue,
            sessionFound: before.sessionId != nil,
            activeSessionId: before.sessionId,
            activeSessionSource: before.source?.rawValue,
            liveActivityCoupled: liveActivity.activityId != nil,
            liveActivitiesBefore: liveActivity.activeActivityCount,
            terminationRequested: false,
            microphoneStopped: nil,
            endedSessionId: nil,
            endReason: nil,
            liveActivitiesAfter: nil,
            liveActivityTermination: .notMeasured,
            outcome: .pending,
            resultMessage: nil
        )
        // Written before stopping, so an invocation that never finishes still leaves a record.
        log.upsert(record)

        // Same call as before KI-022: it also waits for an in-flight start.
        record.terminationRequested = true
        let report = await controller.stop(reason: .stopIntent)
        record.microphoneStopped = report != nil
        record.endedSessionId = report?.sessionId
        record.endReason = report?.endReason.rawValue

        await liveActivity.settle()
        var after = liveActivity.activeActivityCount
        let deadline = ContinuousClock.now + liveActivityGrace
        while after > 0, ContinuousClock.now < deadline {
            try? await Task.sleep(for: .milliseconds(100))
            after = liveActivity.activeActivityCount
        }
        record.liveActivitiesAfter = after
        if after > 0 {
            record.liveActivityTermination = .incomplete
        } else {
            record.liveActivityTermination = record.liveActivitiesBefore > 0 ? .completed : .notApplicable
        }

        switch (report != nil, record.sessionFound) {
        case (true, _):
            record.outcome = after > 0 ? .liveActivityRemaining : .stopped
        case (false, true):
            record.outcome = .stopNotConfirmed
        case (false, false):
            record.outcome = .noActiveSession
        }
        record.resultMessage = Self.message(for: record)
        record.completedAt = Date()
        log.upsert(record)
        return record
    }

    static func message(for record: StopIntentRecord) -> String {
        let ref = "Diagnostic \(record.invocationId.uuidString.prefix(8))."
        switch record.outcome {
        case .stopped:
            return "Aura stopped listening."
        case .noActiveSession:
            return "No active Aura session was found, so nothing was stopped. \(ref)"
        case .stopNotConfirmed:
            return "Aura found a session but could not confirm that it stopped. \(ref)"
        case .liveActivityRemaining:
            return "Aura stopped listening, but its Live Activity is still shown. \(ref)"
        case .pending:
            return "Aura did not finish the stop request. \(ref)"
        }
    }
}
