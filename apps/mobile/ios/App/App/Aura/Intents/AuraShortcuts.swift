import AppIntents

/// App Shortcuts are available as soon as the app is installed (no user setup): Siri phrases,
/// Spotlight, the Shortcuts app and the Action button (Settings → Action Button → Shortcut).
/// Every phrase must contain the `.applicationName` token.
struct AuraShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: StartConversationIntent(),
            phrases: [
                "Talk to \(.applicationName)",
                "Start a conversation with \(.applicationName)",
            ],
            shortTitle: "Talk to Aura",
            systemImageName: "waveform"
        )
        // M0.1 experiment (ADR-0008): may start the microphone without unlocking; see the intent.
        AppShortcut(
            intent: StartLockScreenCheckIntent(),
            phrases: [
                "Start a lock screen check with \(.applicationName)",
                "Run the \(.applicationName) lock screen check",
            ],
            shortTitle: "Aura Lock Screen Check",
            systemImageName: "mic.fill"
        )
        AppShortcut(
            intent: StopConversationIntent(),
            phrases: [
                "Stop talking to \(.applicationName)",
                "End the conversation with \(.applicationName)",
            ],
            shortTitle: "Stop Aura",
            systemImageName: "stop.circle"
        )
    }
}
