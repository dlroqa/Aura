import Capacitor
import Foundation

/// Bridge for pairing and security settings (gate G-1/G-3/G-7). JS name `AuraPairing`;
/// TypeScript side: apps/web/src/lib/pairing.ts.
///
/// The token crosses the bridge exactly once, as an argument of `pair`. No method ever returns it:
/// results carry only the state, the server origin and the device id/name (`PairingJSON`).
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
    ]

    @objc func status(_ call: CAPPluginCall) {
        Task { @MainActor in call.resolve(PairingJSON.state(PairingService.shared.state)) }
    }

    @objc func pair(_ call: CAPPluginCall) {
        let origin = call.getString("origin") ?? ""
        let token = call.getString("token") ?? ""
        Task { @MainActor in
            do {
                _ = try await PairingService.shared.pair(originInput: origin, token: token)
                call.resolve(PairingJSON.state(PairingService.shared.state))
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
                call.resolve(PairingJSON.state(service.state))
            } catch let error as SecureRequestError where error != .unauthorized && error != .notPaired {
                var result = PairingJSON.state(service.state)
                result["error"] = error.message
                call.resolve(result)
            } catch {
                call.resolve(PairingJSON.state(service.state))
            }
        }
    }

    @objc func unpair(_ call: CAPPluginCall) {
        Task { @MainActor in
            do {
                try PairingService.shared.unpair()
                call.resolve(PairingJSON.state(PairingService.shared.state))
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
    static func state(_ state: PairingState) -> [String: Any] {
        switch state {
        case .unpaired:
            return ["state": "unpaired"]
        case .paired(let server):
            return ["state": "paired", "origin": server.origin, "deviceId": server.deviceId, "deviceName": server.deviceName]
        case .revoked(let origin):
            return ["state": "revoked", "origin": origin]
        case .unavailable(let message):
            return ["state": "unavailable", "error": message]
        }
    }
}
