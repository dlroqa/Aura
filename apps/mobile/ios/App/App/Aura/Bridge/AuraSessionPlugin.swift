import Capacitor
import Foundation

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
    ]

    private var observerId: UUID?

    override func load() {
        Task { @MainActor [weak self] in
            guard let self else { return }
            self.observerId = AuraSessionController.shared.addObserver { [weak self] snapshot in
                self?.notifyListeners("sessionState", data: SessionJSON.snapshot(snapshot))
            }
        }
    }

    deinit {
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
}
