import ActivityKit
import AppIntents
import Foundation

// Compiled into BOTH the App target and the AuraLiveActivity widget extension.
// The extension renders the Live Activity; the app starts, updates and ends it.

/// Live Activity for an Aura microphone session (M0.1 lock-screen feasibility experiment).
///
/// Privacy: the lock screen shows only status, a microphone indicator and timing. There is no
/// static data, and the content state carries no conversation content, names or audio data.
struct AuraActivityAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        enum Status: String, Codable, Hashable {
            case listening
            case ended
        }

        var status: Status
        /// When the microphone session started (timer origin).
        var startedAt: Date
        /// The session's hard limit (`AuraSessionController` max duration).
        var endsBy: Date
        var endedAt: Date?
    }
}

/// The Live Activity's End button. Apple: a `LiveActivityIntent` used by a Live Activity button
/// runs in the app's process, and the type must be in the app target. On a locked device the
/// system performs Live Activity buttons only after the person authenticates; ending without
/// unlocking is possible by dismissing the Live Activity or with "Stop talking to Aura".
struct EndAuraSessionIntent: LiveActivityIntent {
    static var title: LocalizedStringResource { "End Aura Session" }
    static var description = IntentDescription("Ends Aura's microphone session and its Live Activity.")
    static var isDiscoverable: Bool { false }

    init() {}

    @MainActor
    func perform() async throws -> some IntentResult {
        #if AURA_APP
            await AuraSessionController.shared.stop(reason: .liveActivityButton)
        #endif
        return .result()
    }
}
