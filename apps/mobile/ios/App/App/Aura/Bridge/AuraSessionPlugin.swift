import Capacitor
import Foundation
import UIKit

/// Bridge between the shared React UI and `AuraSessionController`.
/// JS name `AuraSession`; TypeScript side: apps/web/src/lib/nativeSession.ts.
/// Emits `sessionState` with the full snapshot whenever it changes.
@objc(AuraSessionPlugin)
final class AuraSessionPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "AuraSessionPlugin"
    let jsName = "AuraSession"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "getState", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "start", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "stop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "probe", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "getDiagnostics", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "copyDiagnostics", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "clearDiagnostics", returnType: CAPPluginReturnPromise),
    ]

    private var observerId: UUID?
    private var diagnosticsObserver: NSObjectProtocol?

    override func load() {
        Task { @MainActor [weak self] in
            guard let self else { return }
            self.observerId = AuraSessionController.shared.addObserver { [weak self] snapshot in
                self?.notifyListeners("sessionState", data: SessionJSON.snapshot(snapshot))
            }
            // KI-022: tell the UI when a stop intent (or a session) wrote new diagnostics.
            self.diagnosticsObserver = NotificationCenter.default.addObserver(
                forName: AuraDiagnosticsLog.didChange, object: nil, queue: .main
            ) { [weak self] _ in
                self?.notifyListeners("diagnosticsChanged", data: [:])
            }
        }
    }

    deinit {
        if let diagnosticsObserver { NotificationCenter.default.removeObserver(diagnosticsObserver) }
        if let observerId {
            Task { @MainActor in AuraSessionController.shared.removeObserver(observerId) }
        }
    }

    @objc func getState(_ call: CAPPluginCall) {
        Task { @MainActor in
            call.resolve(SessionJSON.snapshot(AuraSessionController.shared.snapshot))
        }
    }

    @objc func start(_ call: CAPPluginCall) {
        Task { @MainActor in
            let controller = AuraSessionController.shared
            let outcome = await controller.start(source: .appButton)
            var result: [String: Any] = [
                "outcome": outcome.label,
                "state": SessionJSON.snapshot(controller.snapshot),
            ]
            if case .failed(let message) = outcome { result["error"] = message }
            call.resolve(result)
        }
    }

    @objc func stop(_ call: CAPPluginCall) {
        Task { @MainActor in
            let controller = AuraSessionController.shared
            await controller.stop(reason: .user)
            call.resolve(SessionJSON.snapshot(controller.snapshot))
        }
    }

    @objc func probe(_ call: CAPPluginCall) {
        let durationMs = min(max(call.getInt("durationMs") ?? 1000, 100), 5000)
        Task { @MainActor in
            let controller = AuraSessionController.shared
            let (outcome, report) = await controller.probe(duration: .milliseconds(durationMs))
            call.resolve(SessionJSON.probe(outcome: outcome, report: report, permission: controller.snapshot.permission))
        }
    }

    // MARK: KI-022 diagnostics

    @objc func getDiagnostics(_ call: CAPPluginCall) {
        Task { @MainActor in
            call.resolve(SessionJSON.diagnostics(log: .shared, controller: .shared))
        }
    }

    /// Copies the complete report with `UIPasteboard` (native, so it does not depend on the web
    /// view's clipboard permissions).
    @objc func copyDiagnostics(_ call: CAPPluginCall) {
        Task { @MainActor in
            let text = SessionJSON.text(SessionJSON.diagnostics(log: .shared, controller: .shared))
            // Confirmed via changeCount, not by reading the text back (reading could trigger the iOS
            // paste prompt). Apple: the count increments at the end of the current event loop.
            let before = UIPasteboard.general.changeCount
            UIPasteboard.general.string = text
            try? await Task.sleep(for: .milliseconds(300))
            call.resolve(["copied": UIPasteboard.general.changeCount != before, "characters": text.count])
        }
    }

    @objc func clearDiagnostics(_ call: CAPPluginCall) {
        Task { @MainActor in
            AuraDiagnosticsLog.shared.clear()
            call.resolve(SessionJSON.diagnostics(log: .shared, controller: .shared))
        }
    }
}
