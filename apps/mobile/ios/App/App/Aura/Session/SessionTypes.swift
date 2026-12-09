import Foundation

/// Where an activation request came from. Siri, the Shortcuts app, Spotlight and the Action button
/// all run the same App Intent, and the intent cannot reliably tell them apart, so they share `appIntent`.
enum ActivationSource: String, Sendable, CaseIterable {
    case appButton = "app-button"
    case appIntent = "app-intent"
    /// Experimental lock-screen start (`StartLockScreenCheckIntent`, an `AudioRecordingIntent`
    /// with a Live Activity). See docs/validation/m0.1-locked-activation-feasibility.md.
    case audioRecordingIntent = "audio-recording-intent"
    case probe
}

enum SessionPhase: String, Sendable {
    case idle, starting, active, stopping
}

enum EndReason: String, Sendable {
    case user
    case stopIntent = "stop-intent"
    case timeLimit = "time-limit"
    case probeComplete = "probe-complete"
    case interrupted
    case mediaServicesReset = "media-services-reset"
    case startFailed = "start-failed"
    /// The Live Activity's End button (runs `EndAuraSessionIntent` in the app process).
    case liveActivityButton = "live-activity-button"
    /// The person dismissed the Live Activity, or the system ended it. Apple: an
    /// `AudioRecordingIntent` recording stops without a Live Activity, so the session ends too.
    case liveActivityEnded = "live-activity-ended"
}

enum MicPermission: String, Sendable {
    case granted, denied, prompt, unknown
}

enum StartOutcome: Equatable, Sendable {
    case started(UUID)
    /// A session was already active or starting; no second session was created.
    case alreadyActive(UUID)
    case failed(String)

    var label: String {
        switch self {
        case .started: "started"
        case .alreadyActive: "already-active"
        case .failed: "failed"
        }
    }
}

/// App lifecycle facts captured when a session starts (for the device acceptance matrix).
struct LifecycleContext: Equatable, Sendable {
    var applicationState: String
    var protectedDataAvailable: Bool
    var secondsSinceProcessStart: Double
}

/// What the audio stack actually delivered. Route entries are port *types* only (never port
/// names, which can contain personal device names).
struct CaptureFormat: Equatable, Sendable {
    var sampleRate: Double
    var channelCount: Int
    var voiceProcessing: Bool
    var category: String
    var mode: String
    var inputs: [String]
    var outputs: [String]
}

struct SessionEvent: Equatable, Sendable {
    /// Seconds since the session start request.
    var t: Double
    var name: String
    var detail: String?
}

enum DriverEvent: Sendable {
    case note(String, String?)
    /// The system took the audio session away (call, Siri, alarm…); the session must end.
    case interrupted(String)
    case mediaServicesReset
}

struct SessionReport: Equatable, Sendable {
    var sessionId: UUID
    var source: ActivationSource
    var startedAt: Date
    var endedAt: Date
    var endReason: EndReason
    var startContext: LifecycleContext
    var format: CaptureFormat?
    var capture: CaptureSummary
    var events: [SessionEvent]
    var error: String?
    /// KI-022 diagnostics: which process and which controller instance owned this session, so a
    /// stop-intent record can be compared with it.
    var processId: Int32 = ProcessInfo.processInfo.processIdentifier
    var controllerInstanceId: UUID?

    var durationMs: Int { Int((endedAt.timeIntervalSince(startedAt) * 1000).rounded()) }
}

struct SessionSnapshot: Equatable, Sendable {
    /// Identity of the `AuraSessionController` instance that publishes this snapshot (KI-022).
    var controllerInstanceId: UUID?
    var phase: SessionPhase = .idle
    var sessionId: UUID?
    var source: ActivationSource?
    var startedAt: Date?
    var maxDurationSeconds: Double?
    var liveRmsDbfs: Double?
    var permission: MicPermission = .unknown
    var lastError: String?
    var lastReport: SessionReport?
}

// MARK: - KI-022 stop-intent diagnostics

/// One `StopConversationIntent` invocation, as observed by the intent itself (KI-022 diagnostic).
/// Written to disk when the intent starts (`outcome: pending`) and again when it finishes, so an
/// invocation that is killed half-way still leaves a trace.
///
/// Privacy: identifiers, timestamps, process/lifecycle facts and counters only. No audio, no
/// transcripts, no device or user names, no credentials.
struct StopIntentRecord: Codable, Equatable, Sendable {
    enum Outcome: String, Codable, Sendable {
        /// The intent started but did not record an end (still running, or killed).
        case pending
        /// A session was found, the microphone was stopped and no Aura Live Activity remains.
        case stopped
        /// No session was active in the controller the intent reached. Nothing was stopped.
        case noActiveSession = "no-active-session"
        /// A session was found but the stop did not produce a report (e.g. a concurrent stop won).
        case stopNotConfirmed = "stop-not-confirmed"
        /// The microphone was stopped, but an Aura Live Activity is still active afterwards.
        case liveActivityRemaining = "live-activity-remaining"
    }

    enum LiveActivityTermination: String, Codable, Sendable {
        /// No active Aura Live Activity before the stop.
        case notApplicable = "not-applicable"
        /// Active before, none active after the stop settled.
        case completed
        /// At least one still active after the stop settled.
        case incomplete
        /// Not measured yet (record still pending).
        case notMeasured = "not-measured"
    }

    var invocationId: UUID
    var intent: String
    var invokedAt: Date
    var completedAt: Date?

    // Execution context
    var processId: Int32
    var bundleId: String
    var secondsSinceProcessStart: Double
    /// `systemContext.currentMode` (iOS 26): "background", "foreground" or the raw description.
    var executionMode: String
    var canContinueInForeground: Bool?
    var applicationState: String
    var protectedDataAvailable: Bool
    /// Apple: `isProtectedDataAvailable` is false only "if data protection is enabled and the device
    /// is currently locked". True means unlocked **or** no passcode, so it is not proof of unlock.
    var deviceLock: String

    // Session found by this invocation
    var controllerInstanceId: UUID
    var controllerPhase: String
    var sessionFound: Bool
    var activeSessionId: UUID?
    var activeSessionSource: String?
    var liveActivityCoupled: Bool
    var liveActivitiesBefore: Int

    // Termination
    var terminationRequested: Bool
    /// nil while pending or when nothing was requested.
    var microphoneStopped: Bool?
    var endedSessionId: UUID?
    var endReason: String?
    var liveActivitiesAfter: Int?
    var liveActivityTermination: LiveActivityTermination
    var outcome: Outcome
    /// Text returned to Siri / Shortcuts / the Action button (dialog or error).
    var resultMessage: String?

    static func deviceLock(protectedDataAvailable: Bool) -> String {
        protectedDataAvailable ? "unlocked-or-no-passcode" : "locked"
    }
}

/// One session as seen by the process that ran it (KI-022). Persisted next to the stop-intent
/// records so that a stop intent running in another process (or another controller instance) can
/// be compared with the session it was meant to end.
struct SessionLedgerEntry: Codable, Equatable, Sendable {
    var sessionId: UUID
    var source: String
    var processId: Int32
    var controllerInstanceId: UUID
    var startedAt: Date
    var applicationState: String
    var protectedDataAvailable: Bool
    var endedAt: Date?
    var endReason: String?
}

/// Everything the KI-022 diagnostics keep on disk (bounded; see `AuraDiagnosticsLog.limit`).
struct DiagnosticsFile: Codable, Equatable, Sendable {
    var schema = 1
    var stopIntents: [StopIntentRecord] = []
    var sessions: [SessionLedgerEntry] = []
}
