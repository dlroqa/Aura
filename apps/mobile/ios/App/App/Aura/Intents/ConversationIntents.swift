import AppIntents

/// Error Siri speaks or shows when Aura cannot start. Message text comes from the audio stack.
enum AuraIntentError: Error, CustomLocalizedStringResourceConvertible {
    case couldNotStart(String)

    var localizedStringResource: LocalizedStringResource {
        switch self {
        case .couldNotStart(let message): "Aura could not start listening. \(message)"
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
struct StopConversationIntent: AppIntent {
    static var title: LocalizedStringResource { "Stop Talking to Aura" }
    static var description = IntentDescription("Ends Aura's voice session and releases the microphone.")
    static let supportedModes: IntentModes = .background
    static let authenticationPolicy: IntentAuthenticationPolicy = .alwaysAllowed

    @MainActor
    func perform() async throws -> some IntentResult {
        await AuraSessionController.shared.stop(reason: .stopIntent)
        return .result()
    }
}
