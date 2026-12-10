import ActivityKit
import AppIntents
import SwiftUI
import WidgetKit

/// Widget extension that only renders Aura's Live Activity (no Home Screen widgets).
/// The data model and the End button intent are shared with the app
/// (App/Aura/LiveActivity/Shared/AuraActivityAttributes.swift).
@main
struct AuraLiveActivityBundle: WidgetBundle {
    var body: some Widget {
        AuraSessionLiveActivity()
    }
}

struct AuraSessionLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: AuraActivityAttributes.self) { context in
            AuraLockScreenView(state: context.state)
                .padding(16)
                .activityBackgroundTint(Color.black.opacity(0.75))
                .activitySystemActionForegroundColor(.white)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    MicIndicator(listening: context.state.status == .listening)
                }
                DynamicIslandExpandedRegion(.trailing) {
                    SessionTimer(state: context.state).font(.title3.monospacedDigit())
                }
                DynamicIslandExpandedRegion(.bottom) {
                    HStack {
                        Text(statusText(context.state)).font(.subheadline)
                        Spacer()
                        if context.state.status == .listening { EndButton() }
                    }
                }
            } compactLeading: {
                Image(systemName: "mic.fill").foregroundStyle(.orange)
                    .accessibilityLabel("Aura microphone on")
            } compactTrailing: {
                SessionTimer(state: context.state).frame(maxWidth: 52).monospacedDigit()
            } minimal: {
                Image(systemName: "mic.fill").foregroundStyle(.orange)
                    .accessibilityLabel("Aura microphone on")
            }
        }
    }
}

/// Lock Screen presentation. Shows status, a microphone indicator, elapsed time and an End
/// control only: never conversation content.
struct AuraLockScreenView: View {
    let state: AuraActivityAttributes.ContentState

    var body: some View {
        HStack(spacing: 12) {
            MicIndicator(listening: state.status == .listening)
            VStack(alignment: .leading, spacing: 2) {
                Text("Aura").font(.headline)
                Text(statusText(state)).font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer()
            SessionTimer(state: state).font(.title2.monospacedDigit())
            if state.status == .listening { EndButton() }
        }
        .foregroundStyle(.white)
    }
}

struct MicIndicator: View {
    let listening: Bool

    var body: some View {
        Image(systemName: listening ? "mic.fill" : "mic.slash.fill")
            .font(.title2)
            .foregroundStyle(listening ? .orange : .gray)
            .accessibilityLabel(listening ? "Microphone on" : "Microphone off")
    }
}

/// Elapsed time, counting up from the session start and stopping at the session limit.
struct SessionTimer: View {
    let state: AuraActivityAttributes.ContentState

    var body: some View {
        if state.status == .listening {
            Text(timerInterval: state.startedAt...max(state.startedAt, state.endsBy), countsDown: false)
                .multilineTextAlignment(.trailing)
        } else {
            let seconds = Int((state.endedAt ?? state.endsBy).timeIntervalSince(state.startedAt).rounded())
            Text(Duration.seconds(max(0, seconds)).formatted(.time(pattern: .minuteSecond)))
        }
    }
}

struct EndButton: View {
    var body: some View {
        Button(intent: EndAuraSessionIntent()) {
            Label("End", systemImage: "stop.fill")
        }
        .tint(.red)
        .accessibilityLabel("End Aura session")
    }
}

func statusText(_ state: AuraActivityAttributes.ContentState) -> String {
    switch state.status {
    case .listening: "Microphone on · on-device check"
    case .ended: "Session ended"
    }
}
