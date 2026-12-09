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

    var durationMs: Int { Int((endedAt.timeIntervalSince(startedAt) * 1000).rounded()) }
}

struct SessionSnapshot: Equatable, Sendable {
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
