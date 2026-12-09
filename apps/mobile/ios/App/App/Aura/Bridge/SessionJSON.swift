import Foundation

/// JSON-compatible dictionaries for the Capacitor bridge. Optional values are omitted, never
/// encoded as null, so the TypeScript side sees `undefined`.
enum SessionJSON {
    private static let iso: ISO8601DateFormatter = {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return formatter
    }()

    static func date(_ date: Date) -> String { iso.string(from: date) }

    static func snapshot(_ snapshot: SessionSnapshot) -> [String: Any] {
        var json: [String: Any] = [
            "phase": snapshot.phase.rawValue,
            "permission": snapshot.permission.rawValue,
        ]
        json["sessionId"] = snapshot.sessionId?.uuidString
        json["source"] = snapshot.source?.rawValue
        json["startedAt"] = snapshot.startedAt.map(date)
        json["maxDurationSeconds"] = snapshot.maxDurationSeconds
        json["liveRmsDbfs"] = snapshot.liveRmsDbfs
        json["lastError"] = snapshot.lastError
        json["lastReport"] = snapshot.lastReport.map(report)
        return json
    }

    static func report(_ report: SessionReport) -> [String: Any] {
        var json: [String: Any] = [
            "sessionId": report.sessionId.uuidString,
            "source": report.source.rawValue,
            "startedAt": date(report.startedAt),
            "endedAt": date(report.endedAt),
            "durationMs": report.durationMs,
            "endReason": report.endReason.rawValue,
            "startContext": [
                "applicationState": report.startContext.applicationState,
                "protectedDataAvailable": report.startContext.protectedDataAvailable,
                "secondsSinceProcessStart": report.startContext.secondsSinceProcessStart,
            ],
            "capture": [
                "frames": report.capture.frames,
                "buffers": report.capture.buffers,
                "rmsDbfs": report.capture.rmsDbfs,
                "peakDbfs": report.capture.peakDbfs,
                "backgroundFrames": report.capture.backgroundFrames,
                "lockedFrames": report.capture.lockedFrames,
            ],
            "events": report.events.map { event -> [String: Any] in
                var item: [String: Any] = ["t": event.t, "name": event.name]
                item["detail"] = event.detail
                return item
            },
        ]
        json["format"] = report.format.map(format)
        json["error"] = report.error
        return json
    }

    static func format(_ format: CaptureFormat) -> [String: Any] {
        [
            "sampleRate": format.sampleRate,
            "channelCount": format.channelCount,
            "voiceProcessing": format.voiceProcessing,
            "category": format.category,
            "mode": format.mode,
            "inputs": format.inputs,
            "outputs": format.outputs,
        ]
    }

    /// Shape of `ProbeReport` in apps/web/src/lib/micProbe.ts.
    static func probe(outcome: StartOutcome, report: SessionReport?, permission: MicPermission) -> [String: Any] {
        var json: [String: Any] = [
            "platform": "ios",
            "permission": permission.rawValue,
            "captured": (report?.capture.frames ?? 0) > 0,
        ]
        if let report {
            json["durationMs"] = report.durationMs
            json["rmsDbfs"] = report.capture.rmsDbfs
            json["peakDbfs"] = report.capture.peakDbfs
            if let format = report.format {
                json["sampleRate"] = format.sampleRate
                json["channelCount"] = format.channelCount
                json["echoCancellation"] = format.voiceProcessing
            }
            json["details"] = [
                "endReason": report.endReason.rawValue,
                "frames": report.capture.frames,
                "category": report.format?.category ?? "",
                "mode": report.format?.mode ?? "",
                "inputs": report.format?.inputs.joined(separator: ",") ?? "",
                "outputs": report.format?.outputs.joined(separator: ",") ?? "",
                "events": report.events.count,
            ] as [String: Any]
        }
        switch outcome {
        case .failed(let message): json["error"] = message
        case .alreadyActive: json["error"] = "A voice session is active; end it before running the probe."
        case .started: if let error = report?.error { json["error"] = error }
        }
        return json
    }
}
