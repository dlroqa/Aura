import Capacitor
import Foundation
import UIKit

/// Bridge for pairing and security settings (gate G-1/G-3/G-7). JS name `AuraPairing`;
/// TypeScript side: apps/web/src/lib/pairing.ts.
///
/// The token crosses the bridge exactly once, as an argument of `pair`. No method ever returns it:
/// results carry only the state, the server origin, the device id/name and (M1A) whether proof keys
/// are enrolled plus the public K_unlock fingerprint (`PairingJSON`). The enrollment code is typed into
/// a **native** prompt (`enroll`), never into the WebView (ADR-0014 §2).
@objc(AuraPairingPlugin)
final class AuraPairingPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "AuraPairingPlugin"
    let jsName = "AuraPairing"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "status", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "pair", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "verify", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "unpair", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "getLockActivation", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "setLockActivation", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "enroll", returnType: CAPPluginReturnPromise),
    ]

    @MainActor private func current() -> [String: Any] {
        PairingJSON.state(PairingService.shared.state, enrollment: ProofSession.shared.enrollment)
    }

    @objc func status(_ call: CAPPluginCall) {
        Task { @MainActor in call.resolve(self.current()) }
    }

    /// Native prompt for the enrollment code, then key creation and enrollment (ADR-0014 §2).
    @objc func enroll(_ call: CAPPluginCall) {
        Task { @MainActor in
            guard case .paired = PairingService.shared.state else {
                call.reject("Pair with an Aura server first.", "NOT_PAIRED")
                return
            }
            guard let presenter = self.bridge?.viewController else {
                call.reject("Cannot show the enrollment prompt.", "NO_UI")
                return
            }
            let alert = UIAlertController(
                title: "Enroll this iPhone",
                message: "Enter the enrollment code shown by `aura_server.tokens enroll` on your server.",
                preferredStyle: .alert
            )
            alert.addTextField { field in
                field.autocapitalizationType = .allCharacters
                field.autocorrectionType = .no
                field.spellCheckingType = .no
                field.textContentType = .oneTimeCode
                field.isSecureTextEntry = true  // codes never appear in screenshots or recordings
                field.accessibilityIdentifier = "enrollment-code"
            }
            alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in
                call.reject("Enrollment cancelled.", "CANCELLED")
            })
            alert.addAction(UIAlertAction(title: "Enroll", style: .default) { _ in
                let code = alert.textFields?.first?.text ?? ""
                Task { @MainActor in
                    do {
                        _ = try await ProofSession.shared.enroll(code: code)
                        call.resolve(self.current())
                    } catch let error as ProofError {
                        call.reject(error.message, "ENROLL_FAILED")
                    } catch {
                        call.reject(pairingMessage(for: error), "ENROLL_FAILED")
                    }
                }
            })
            presenter.present(alert, animated: true)
        }
    }

    @objc func pair(_ call: CAPPluginCall) {
        let origin = call.getString("origin") ?? ""
        let token = call.getString("token") ?? ""
        Task { @MainActor in
            do {
                _ = try await PairingService.shared.pair(originInput: origin, token: token)
                ProofSession.shared.forgetKeys()  // keys belong to the previous pairing, if any
                ProofSession.shared.epochs.reset()
                call.resolve(self.current())
            } catch {
                call.reject(pairingMessage(for: error), "PAIRING_FAILED")
            }
        }
    }

    @objc func verify(_ call: CAPPluginCall) {
        Task { @MainActor in
            let service = PairingService.shared
            do {
                _ = try await service.authenticatedGet(path: "/api/session", access: .general)
                call.resolve(self.current())
            } catch let error as SecureRequestError where error != .unauthorized && error != .notPaired {
                var result = self.current()
                result["error"] = error.message
                call.resolve(result)
            } catch {
                ProofSession.shared.forgetKeys()  // revoked or not paired: keys are useless and removed
                call.resolve(self.current())
            }
        }
    }

    @objc func unpair(_ call: CAPPluginCall) {
        Task { @MainActor in
            do {
                try PairingService.shared.unpair()
                ProofSession.shared.forgetKeys()
                call.resolve(self.current())
            } catch {
                call.reject(pairingMessage(for: error), "UNPAIR_FAILED")
            }
        }
    }

    @objc func getLockActivation(_ call: CAPPluginCall) {
        call.resolve(["enabled": LockActivationSetting().isEnabled])
    }

    @objc func setLockActivation(_ call: CAPPluginCall) {
        let enabled = call.getBool("enabled") ?? false
        Task { @MainActor in
            guard case .allow = LockScreenPolicy.decide(.changeSecuritySettings, context: AccessContext.current()) else {
                call.reject("Unlock your iPhone to change security settings.", "DENIED")
                return
            }
            LockActivationSetting().set(enabled)
            call.resolve(["enabled": LockActivationSetting().isEnabled])
        }
    }
}

enum PairingJSON {
    static func state(_ state: PairingState, enrollment: EnrollmentState = .notEnrolled) -> [String: Any] {
        switch state {
        case .unpaired:
            return ["state": "unpaired"]
        case .paired(let server):
            var result: [String: Any] = [
                "state": "paired", "origin": server.origin, "deviceId": server.deviceId, "deviceName": server.deviceName,
                "enrolled": false,
            ]
            if case .enrolled(let keyId) = enrollment {
                result["enrolled"] = true
                result["keyId"] = keyId  // public-key fingerprint, compared with `tokens list` on the server
            }
            return result
        case .revoked(let origin):
            return ["state": "revoked", "origin": origin]
        case .unavailable(let message):
            return ["state": "unavailable", "error": message]
        }
    }
}
