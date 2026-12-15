// DIAGNOSTIC BUILD ONLY — M1-9 (owner decision S11-4, KI-032; docs/DEPLOYMENT-M1A-DEV.md §4.3).
//
// Everything in this file is compiled only with the Swift condition AURA_DIAGNOSTIC_NO_LOCK_CANCEL, which
// is set ONLY in the App target's `Diagnostic` build configuration (scheme "App-Diagnostic", Run action).
// Debug, Release, the test targets and every archive (both schemes archive Release) are built without it.
// The iOS workflow proves the marker below and the type names are absent from the Release archive and
// present in a Diagnostic simulator build. Never distributed (no TestFlight, no App Store archive).
//
// What the diagnostic build changes (and nothing else):
//  1. Lock / resign-active no longer stop the turn (LeaseKeeper only records them here).
//  2. A refused lease renewal no longer closes the stream: only the server can end the turn.
//  3. Lease renewals are sent as a NON-COOPERATING client would (ProofSession.diagnosticRenew): no
//     client lock-screen policy, no locked-state refusal, the unlocked access context asserted. The
//     K_unlock Secure Enclave key (WhenUnlockedThisDeviceOnly) and the server remain the only barriers;
//     the server verifies these requests exactly like any other (no server change).
//  4. A background task keeps the app running for the time iOS grants after locking, so renewal attempts
//     (and Secure Enclave refusals) are observed rather than hidden by suspension.
//  5. A permanent banner, and a timeline (UTC, no ids, tokens, proofs or content) to compare with
//     `docker compose logs -t`.
#if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
import SwiftUI
import UIKit

enum AuraDiagnosticBuild {
    /// Checked by the iOS workflow (longer than 15 bytes, so it is stored as a C string, not inline).
    static let marker = "AURA_DIAGNOSTIC_NO_LOCK_CANCEL_BUILD"
}

/// Timeline of the current turn for M1-9. In memory only, cleared at each turn start.
@MainActor
final class DiagnosticLeaseLog: ObservableObject {
    static let shared = DiagnosticLeaseLog()

    @Published private(set) var entries: [String] = []
    private var observers: [NSObjectProtocol] = []
    private var backgroundTask: UIBackgroundTaskIdentifier = .invalid
    private let formatter: ISO8601DateFormatter = {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        formatter.timeZone = TimeZone(identifier: "UTC")
        return formatter
    }()

    func record(_ event: String) {
        entries.append("\(formatter.string(from: Date())) \(event)")
        if entries.count > 80 { entries.removeFirst(entries.count - 80) }
    }

    /// Turn start: clears the timeline, records lock-related notifications (recording only — nothing is
    /// stopped) and asks for background execution time so renewal attempts continue after locking.
    func turnStarted() {
        entries = []
        record("turn started (diagnostic build: no lock/resign cancellation)")
        observeNotifications()
        beginBackground()
    }

    func turnEnded(_ outcome: String) {
        record("turn ended on the device: \(outcome)")
        endBackground()
    }

    private func observeNotifications() {
        guard observers.isEmpty else { return }
        let names: [(Notification.Name, String)] = [
            (UIApplication.willResignActiveNotification, "willResignActive (lock button / app switch)"),
            (UIApplication.didEnterBackgroundNotification, "didEnterBackground"),
            (UIApplication.protectedDataWillBecomeUnavailableNotification, "protectedDataWillBecomeUnavailable"),
            (UIApplication.protectedDataDidBecomeAvailableNotification, "protectedDataDidBecomeAvailable"),
            (UIApplication.didBecomeActiveNotification, "didBecomeActive"),
        ]
        observers = names.map { name, label in
            NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let self else { return }
                    var text = label
                    if name == UIApplication.didEnterBackgroundNotification, self.backgroundTask != .invalid {
                        text += String(format: " (background time %.0f s)", UIApplication.shared.backgroundTimeRemaining)
                    }
                    self.record(text)
                }
            }
        }
    }

    private func beginBackground() {
        guard backgroundTask == .invalid else { return }
        backgroundTask = UIApplication.shared.beginBackgroundTask(withName: "aura-m1-9-diagnostic") { [weak self] in
            MainActor.assumeIsolated {
                self?.record("background time expired: iOS suspends the app now")
                self?.endBackground()
            }
        }
        if backgroundTask == .invalid { record("background task NOT granted") }
    }

    private func endBackground() {
        guard backgroundTask != .invalid else { return }
        UIApplication.shared.endBackgroundTask(backgroundTask)
        backgroundTask = .invalid
    }
}

/// Permanent indicator of the diagnostic build; tap to show the M1-9 timeline.
struct DiagnosticBuildBanner: View {
    @ObservedObject private var log = DiagnosticLeaseLog.shared
    @State private var expanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button {
                expanded.toggle()
            } label: {
                Text("DIAGNOSTIC BUILD · M1-9 only · not for distribution")
                    .font(.caption.bold())
                    .foregroundStyle(.white)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 3)
                    .background(Color.red)
            }
            .accessibilityIdentifier(AuraDiagnosticBuild.marker)
            if expanded {
                ScrollView {
                    VStack(alignment: .leading, spacing: 2) {
                        ForEach(Array(log.entries.enumerated()), id: \.offset) { _, line in
                            Text(line).font(.caption2.monospaced())
                        }
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .textSelection(.enabled)
                }
                .frame(maxHeight: 300)
                .padding(6)
                .background(.regularMaterial)
            }
        }
    }
}
#endif
