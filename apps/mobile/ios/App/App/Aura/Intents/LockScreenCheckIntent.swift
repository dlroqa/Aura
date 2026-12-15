import AppIntents

/// M0.1 feasibility experiment (ADR-0008, docs/validation/m0.1-locked-activation-feasibility.md):
/// "Hey Siri, start a lock screen check with Aura" while the iPhone stays locked.
///
/// Kept separate from `StartConversationIntent` (which asks to unlock and opens Aura) so the two
/// behaviours can be compared on a device. Uses only documented mechanisms:
/// - `AudioRecordingIntent` (iOS 18+): tells the system the app records audio; Apple requires a
///   Live Activity for the whole recording, otherwise "the audio recording stops";
/// - `LiveActivityIntent` (iOS 17+): permits starting that Live Activity from the background;
/// - `.background` mode + `.alwaysAllowed`: runs without opening or unlocking the app.
///
/// Whether iOS actually lets the microphone start from a locked phone this way is UNVERIFIED until
/// device rows L-1…L-8 are run. The session is the same bounded, on-device level check as every
/// other session (`AuraSessionController`): nothing is recorded, stored or sent.
struct StartLockScreenCheckIntent: AudioRecordingIntent, LiveActivityIntent {
    static var title: LocalizedStringResource { "Start Aura Lock Screen Check" }
    static var description = IntentDescription(
        "Experimental: starts Aura's on-device microphone check without unlocking, shown as a Live Activity. Nothing is recorded or sent."
    )
    static let supportedModes: IntentModes = .background
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @MainActor
    func perform() async throws -> some IntentResult {
        // KI-019 re-decided by ADR-0010 §4: `.alwaysAllowed` stays (a locked start needs it), but the
        // intent starts nothing unless the owner enabled "Voice activation while locked" (default off).
        let decision = LockScreenPolicy.decide(
            .startLockedVoiceSession(activationEnabled: LockActivationSetting().isEnabled),
            context: AccessContext.current()
        )
        if case .deny(let reason) = decision { throw AuraIntentError.notAllowed(reason) }
        switch await LiveActivitySessionCoordinator.shared.start() {
        case .started, .alreadyActive:
            return .result()
        case .failed(let message):
            throw AuraIntentError.couldNotStart(message)
        }
    }
}
