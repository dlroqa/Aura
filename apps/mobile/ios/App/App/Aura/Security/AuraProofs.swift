import CryptoKit
import Foundation
import LocalAuthentication
import Security
import UIKit

// M1A native security bridge (ADR-0014 rev. 2 + rev. 2.1 freshness addendum).
//
// Two P-256 proof keys per device, created in the Secure Enclave with explicit access control
// `kSecAttrAccessibleWhenUnlockedThisDeviceOnly`: K_unlock (`.privateKeyUsage`) and K_presence
// (`.privateKeyUsage` + `.userPresence`). Every `sensitive`/`admin` request carries an `Aura-Proof`
// header: an ECDSA signature over the canonical string that `server/aura_server/proofs.py` verifies
// (shared vectors: `tests/vectors/proof-v1.json`). Private keys never leave the Secure Enclave; only
// the Enclave's encrypted key blobs are stored, in the Keychain, this-device-only. Nothing here is
// ever passed to the WebView: no token, no key, no proof, no enrollment code.
//
// UNVERIFIED until measured on the owner's iPhone (M1-9, M1-10): that K_unlock cannot sign while the
// device is locked, and the presence prompt behaviour. Simulator tests use software P-256 stand-ins.

// MARK: - Canonical proof format (must match proofs.py byte for byte)

enum ProofFormat {
    static let version = "v1"
    static let prefix = "aura-proof-v1"
    static let header = "Aura-Proof"
    static let epochHeader = "Aura-Proof-Epoch"

    static func canonical(
        origin: String, method: String, target: String, bodySHA256Hex: String, tokenId: String,
        epoch: String, timestamp: Int, nonce: String, challengeId: String
    ) -> String {
        [
            prefix, origin.lowercased(), method.uppercased(), target, bodySHA256Hex, tokenId, epoch,
            String(timestamp), nonce, challengeId,
        ].joined(separator: "\n")
    }

    static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    static func base64url(_ data: Data) -> String {
        data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    static func base64urlDecode(_ text: String) -> Data? {
        var base64 = text.replacingOccurrences(of: "-", with: "+").replacingOccurrences(of: "_", with: "/")
        base64 += String(repeating: "=", count: (4 - base64.count % 4) % 4)
        return Data(base64Encoded: base64)
    }

    /// Key fingerprint: first 128 bits of SHA-256 over the SubjectPublicKeyInfo DER, lower-case hex.
    static func keyId(publicKeyDER: Data) -> String { String(sha256Hex(publicKeyDER).prefix(32)) }

    static func randomNonce() -> String {
        var bytes = [UInt8](repeating: 0, count: 16)
        let status = SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes)
        precondition(status == errSecSuccess, "SecRandomCopyBytes failed")
        return base64url(Data(bytes))
    }

    static func headerValue(
        keyId: String, epoch: String, timestamp: Int, nonce: String, challengeId: String, signature: Data
    ) -> String {
        [version, keyId, epoch, String(timestamp), nonce, challengeId, base64url(signature)].joined(separator: ";")
    }
}

// MARK: - Signing keys

protocol ProofSigning {
    var keyId: String { get }
    var publicKeyDER: Data { get }
    /// ECDSA P-256 / SHA-256 signature over `message`, DER encoded.
    func sign(_ message: Data) throws -> Data
}

enum ProofKeyKind: String, Codable, Sendable {
    case unlock
    case presence
}

/// Access-control policy of the two Secure Enclave keys (ADR-0014 §1). The SDK default for
/// `SecureEnclave.P256.Signing.PrivateKey` is `…AfterFirstUnlockThisDeviceOnly` (VERIFIED, CI run
/// 49476327108), which could sign while locked — Aura always passes this explicit policy.
enum ProofKeyPolicy {
    static let accessibility = kSecAttrAccessibleWhenUnlockedThisDeviceOnly

    static func flags(_ kind: ProofKeyKind) -> SecAccessControlCreateFlags {
        switch kind {
        case .unlock: [.privateKeyUsage]
        case .presence: [.privateKeyUsage, .userPresence]
        }
    }

    static func accessControl(_ kind: ProofKeyKind) throws -> SecAccessControl {
        var error: Unmanaged<CFError>?
        guard let control = SecAccessControlCreateWithFlags(nil, accessibility, flags(kind), &error) else {
            throw ProofError.keyCreation(error?.takeRetainedValue().localizedDescription ?? "access control")
        }
        return control
    }

    /// A new context for every privileged operation, with no reuse of an earlier authentication.
    static func freshPresenceContext() -> LAContext {
        let context = LAContext()
        context.touchIDAuthenticationAllowableReuseDuration = 0
        context.localizedReason = "Confirm this action in Aura"
        return context
    }
}

struct SecureEnclaveSigner: ProofSigning {
    let key: SecureEnclave.P256.Signing.PrivateKey
    var publicKeyDER: Data { key.publicKey.derRepresentation }
    var keyId: String { ProofFormat.keyId(publicKeyDER: publicKeyDER) }

    func sign(_ message: Data) throws -> Data {
        try key.signature(for: message).derRepresentation
    }
}

/// Creates and reloads proof keys. Production: the Secure Enclave. Tests inject software stand-ins.
protocol ProofKeyFactory {
    var isAvailable: Bool { get }
    /// New key pair; returns the stored blob (Enclave-encrypted on devices) and a signer for each.
    func makeKey(_ kind: ProofKeyKind) throws -> (blob: Data, signer: ProofSigning)
    func loadKey(_ kind: ProofKeyKind, blob: Data, context: LAContext?) throws -> ProofSigning
}

struct SecureEnclaveKeyFactory: ProofKeyFactory {
    var isAvailable: Bool { SecureEnclave.isAvailable }

    func makeKey(_ kind: ProofKeyKind) throws -> (blob: Data, signer: ProofSigning) {
        guard SecureEnclave.isAvailable else { throw ProofError.secureEnclaveUnavailable }
        let key = try SecureEnclave.P256.Signing.PrivateKey(
            compactRepresentable: false, accessControl: try ProofKeyPolicy.accessControl(kind)
        )
        return (key.dataRepresentation, SecureEnclaveSigner(key: key))
    }

    func loadKey(_ kind: ProofKeyKind, blob: Data, context: LAContext?) throws -> ProofSigning {
        let key = try SecureEnclave.P256.Signing.PrivateKey(dataRepresentation: blob, authenticationContext: context)
        return SecureEnclaveSigner(key: key)
    }
}

#if targetEnvironment(simulator)
/// **Simulator builds only** (the simulator has no Secure Enclave). Software P-256 keys stand in for the
/// Enclave keys so the end-to-end UI test can enroll and sign real proofs against a local server. This
/// type is not compiled into device builds: the iOS workflow checks that the archived (device) binary
/// does not contain it. Nothing produced with it is evidence of Secure Enclave behaviour.
struct SimulatorSoftwareKeyFactory: ProofKeyFactory {
    private struct Signer: ProofSigning {
        let signing: P256.Signing.PrivateKey
        var publicKeyDER: Data { signing.publicKey.derRepresentation }
        var keyId: String { ProofFormat.keyId(publicKeyDER: publicKeyDER) }
        func sign(_ message: Data) throws -> Data { try signing.signature(for: message).derRepresentation }
    }

    var isAvailable: Bool { true }

    func makeKey(_ kind: ProofKeyKind) throws -> (blob: Data, signer: ProofSigning) {
        let key = P256.Signing.PrivateKey()
        return (key.rawRepresentation, Signer(signing: key))
    }

    func loadKey(_ kind: ProofKeyKind, blob: Data, context: LAContext?) throws -> ProofSigning {
        Signer(signing: try P256.Signing.PrivateKey(rawRepresentation: blob))
    }
}
#endif

/// The key factory of this build: the Secure Enclave on devices (no software fallback, ADR-0014 §1).
func platformKeyFactory() -> ProofKeyFactory {
    #if targetEnvironment(simulator)
    return SimulatorSoftwareKeyFactory()
    #else
    return SecureEnclaveKeyFactory()
    #endif
}

// MARK: - Key storage (Keychain, this device only, only while unlocked)

struct StoredProofKeys: Codable, Equatable, Sendable {
    var unlockBlob: Data
    var presenceBlob: Data
    var unlockKeyId: String
    var presenceKeyId: String
    var deviceId: String
    var enrolledAt: Date
}

protocol ProofKeyStoring: AnyObject {
    func load() throws -> StoredProofKeys?
    func save(_ keys: StoredProofKeys) throws
    func delete() throws
}

final class KeychainProofKeyStore: ProofKeyStoring {
    let service: String
    let account: String

    init(service: String = "io.github.dlroqa.aura.proof-keys", account: String = "keys") {
        self.service = service
        self.account = account
    }

    private var baseQuery: [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecAttrSynchronizable as String: kCFBooleanFalse as Any,
        ]
    }

    func load() throws -> StoredProofKeys? {
        var query = baseQuery
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = item as? Data else { throw KeychainError(status: status) }
        return try JSONDecoder().decode(StoredProofKeys.self, from: data)
    }

    func save(_ keys: StoredProofKeys) throws {
        try delete()
        var attributes = baseQuery
        attributes[kSecValueData as String] = try JSONEncoder().encode(keys)
        attributes[kSecAttrAccessible as String] = ProofKeyPolicy.accessibility
        let status = SecItemAdd(attributes as CFDictionary, nil)
        guard status == errSecSuccess else { throw KeychainError(status: status) }
    }

    func delete() throws {
        let status = SecItemDelete(baseQuery as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw KeychainError(status: status) }
    }

    func storedAccessibility() throws -> String? {
        var query = baseQuery
        query[kSecReturnAttributes as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let attributes = item as? [String: Any] else {
            throw KeychainError(status: status)
        }
        return attributes[kSecAttrAccessible as String] as? String
    }
}

// MARK: - Errors

enum ProofError: Error, Equatable {
    case secureEnclaveUnavailable
    case keyCreation(String)
    case notEnrolled
    case locked
    case server(code: String, status: Int)
    case presenceCancelled

    var message: String {
        switch self {
        case .secureEnclaveUnavailable: "This iPhone cannot create Secure Enclave keys, so it cannot be enrolled."
        case .keyCreation: "The security keys could not be created."
        case .notEnrolled: "This iPhone needs to be enrolled. Ask for an enrollment code on the server."
        case .locked: "Unlock your iPhone to continue."
        case .server(let code, _): ProofError.serverMessage(code)
        case .presenceCancelled: "Not confirmed. Nothing was changed."
        }
    }

    static func serverMessage(_ code: String) -> String {
        switch code {
        case "enrollment_invalid": "The enrollment code is not valid (wrong, used or expired)."
        case "already_enrolled": "This iPhone is already enrolled."
        case "enrollment_required": "This iPhone needs to be enrolled."
        case "forbidden_client": "This device is not allowed to do that."
        case "rate_limited": "Too many attempts. Try again in a minute."
        default: "Unlock your iPhone to continue."
        }
    }
}

// MARK: - Signed requests

/// Latest proof epoch seen in any server response (ADR-0014 rev. 2.1).
final class EpochCache: @unchecked Sendable {
    private let lock = NSLock()
    private var value: String?

    var current: String? {
        lock.lock(); defer { lock.unlock() }
        return value
    }

    func reset() {
        lock.lock(); value = nil; lock.unlock()
    }

    func update(from response: HTTPURLResponse) {
        guard let epoch = response.value(forHTTPHeaderField: ProofFormat.epochHeader), epoch.count == 22 else { return }
        lock.lock(); value = epoch; lock.unlock()
    }
}

struct ProofContext {
    let origin: ServerOrigin
    let tokenId: String
    let signer: ProofSigning
    let epoch: String
    var challengeId: String = ""
}

extension ServerOrigin {
    /// URL for a fixed API path plus an optional fixed query (`op=delete_all`). Same restrictions as
    /// `url(forAPIPath:)`; the query may contain only lower-case letters, digits, `_`, `=` and `&`.
    func url(forAPIPath path: String, query: String) -> URL? {
        guard url(forAPIPath: path) != nil else { return nil }
        if query.isEmpty { return url(forAPIPath: path) }
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyz0123456789_=&")
        guard query.unicodeScalars.allSatisfy({ allowed.contains($0) }) else { return nil }
        return URL(string: string + path + "?" + query)
    }
}

struct SignedResponse {
    let status: Int
    let data: Data
    let http: HTTPURLResponse

    var errorCode: String? {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let error = object["error"] as? [String: Any] else { return nil }
        return error["code"] as? String
    }
}

extension SecureServerClient {
    /// Builds the exact request that is signed: same method, raw target and body bytes.
    static func signedRequest(
        url: URL, method: String, target: String, body: Data, token: String, context: AccessContext,
        proof: ProofContext?, now: Date = Date()
    ) throws -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue(context.rawValue, forHTTPHeaderField: accessContextHeader)
        if !body.isEmpty {
            request.httpBody = body
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        if let proof {
            let timestamp = Int(now.timeIntervalSince1970)
            let nonce = ProofFormat.randomNonce()
            let message = ProofFormat.canonical(
                origin: proof.origin.string, method: method, target: target,
                bodySHA256Hex: ProofFormat.sha256Hex(body), tokenId: proof.tokenId, epoch: proof.epoch,
                timestamp: timestamp, nonce: nonce, challengeId: proof.challengeId
            )
            let signature = try proof.signer.sign(Data(message.utf8))
            request.setValue(
                ProofFormat.headerValue(
                    keyId: proof.signer.keyId, epoch: proof.epoch, timestamp: timestamp, nonce: nonce,
                    challengeId: proof.challengeId, signature: signature
                ),
                forHTTPHeaderField: ProofFormat.header
            )
        }
        return request
    }

    /// Sends one request; refuses redirects (same session and delegate as the gate client).
    func send(_ request: URLRequest) async throws -> SignedResponse {
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let error as URLError {
            throw SecureRequestError.transportFailure(error)
        }
        guard let http = response as? HTTPURLResponse else { throw SecureRequestError.invalidResponse }
        if (300..<400).contains(http.statusCode) { throw SecureRequestError.redirectRefused(http.statusCode) }
        return SignedResponse(status: http.statusCode, data: data, http: http)
    }
}

// MARK: - Proof session: enrollment and signed requests for native features

enum EnrollmentState: Equatable, Sendable {
    case notEnrolled
    case enrolled(keyId: String)
}

@MainActor
final class ProofSession {
    static let shared = ProofSession(
        credentials: KeychainCredentialStore(), keys: KeychainProofKeyStore(), factory: platformKeyFactory(),
        client: SecureServerClient()
    )

    private let credentials: CredentialStoring
    private let keys: ProofKeyStoring
    private let factory: ProofKeyFactory
    private let client: SecureServerClient
    private let accessContext: @MainActor () -> AccessContext
    private let now: () -> Date
    let epochs = EpochCache()
    /// Called when the server answers 401: credential and keys are already deleted.
    var onRevoked: (@MainActor () -> Void)?

    init(
        credentials: CredentialStoring, keys: ProofKeyStoring, factory: ProofKeyFactory, client: SecureServerClient,
        accessContext: @escaping @MainActor () -> AccessContext = { AccessContext.current() },
        now: @escaping () -> Date = Date.init
    ) {
        self.credentials = credentials
        self.keys = keys
        self.factory = factory
        self.client = client
        self.accessContext = accessContext
        self.now = now
    }

    var enrollment: EnrollmentState {
        guard let credential = try? credentials.load(), let stored = try? keys.load(),
              stored.deviceId == credential.deviceId else { return .notEnrolled }
        return .enrolled(keyId: stored.unlockKeyId)
    }

    /// Deletes the proof keys (unpairing, revocation, re-pairing to another device id).
    func forgetKeys() {
        try? keys.delete()
    }

    /// Enrollment with a code issued by `python -m aura_server.tokens enroll <id>` and typed into a
    /// native prompt. Creates both keys, posts the public keys with a proof signed by the new
    /// K_unlock (proof of possession), and stores the key blobs only after the server accepted them.
    func enroll(code rawCode: String) async throws -> EnrollmentState {
        guard accessContext() == .unlocked else { throw ProofError.locked }
        guard let credential = try credentials.load() else { throw SecureRequestError.notPaired }
        guard factory.isAvailable else { throw ProofError.secureEnclaveUnavailable }
        let code = rawCode.trimmingCharacters(in: .whitespacesAndNewlines)
        let unlock = try factory.makeKey(.unlock)
        let presence = try factory.makeKey(.presence)
        let payload: [String: String] = [
            "code": code,
            "unlock_key": unlock.signer.publicKeyDER.base64EncodedString(),
            "presence_key": presence.signer.publicKeyDER.base64EncodedString(),
        ]
        let body = try JSONSerialization.data(withJSONObject: payload, options: [.sortedKeys])
        let path = "/api/device/keys"
        let response = try await signedSend(
            credential: credential, method: "POST", path: path, query: "", body: body, access: .general,
            signer: unlock.signer, challengeId: ""
        )
        guard response.status == 201 else {
            throw ProofError.server(code: response.errorCode ?? "unknown", status: response.status)
        }
        try keys.save(
            StoredProofKeys(
                unlockBlob: unlock.blob, presenceBlob: presence.blob, unlockKeyId: unlock.signer.keyId,
                presenceKeyId: presence.signer.keyId, deviceId: credential.deviceId, enrolledAt: now()
            )
        )
        return .enrolled(keyId: unlock.signer.keyId)
    }

    /// A `sensitive` request signed with K_unlock.
    func sensitive(method: String, path: String, query: String = "", body: Data = Data()) async throws -> SignedResponse {
        let (credential, stored) = try loadEnrolled()
        let signer = try factory.loadKey(.unlock, blob: stored.unlockBlob, context: nil)
        return try await signedSend(
            credential: credential, method: method, path: path, query: query, body: body, access: .sensitive,
            signer: signer, challengeId: ""
        )
    }

    /// A privileged (`admin`) request: fetch a single-use challenge for `operation` (K_unlock proof),
    /// then sign with K_presence through a **new** `LAContext` with no reuse window.
    func privileged(operation: String, method: String, path: String, body: Data = Data()) async throws -> SignedResponse {
        let challengeResponse = try await sensitive(method: "GET", path: "/api/auth/challenge", query: "op=\(operation)")
        guard challengeResponse.status == 200,
              let object = try? JSONSerialization.jsonObject(with: challengeResponse.data) as? [String: Any],
              let challenge = object["challenge"] as? String else {
            throw ProofError.server(code: challengeResponse.errorCode ?? "unknown", status: challengeResponse.status)
        }
        let (credential, stored) = try loadEnrolled()
        let context = ProofKeyPolicy.freshPresenceContext()
        let signer: ProofSigning
        do {
            signer = try factory.loadKey(.presence, blob: stored.presenceBlob, context: context)
        } catch {
            throw ProofError.presenceCancelled
        }
        do {
            return try await signedSend(
                credential: credential, method: method, path: path, query: "", body: body, access: .admin,
                signer: signer, challengeId: challenge
            )
        } catch let error as ProofError {
            throw error
        } catch let error as SecureRequestError {
            throw error
        } catch {
            throw ProofError.presenceCancelled  // signing refused: prompt cancelled or failed
        }
    }

    /// A signed `sensitive` request for the streaming client (ADR-0012 §4). The caller sends it with
    /// `bytes(for:delegate:)`, feeds the response to `observe(_:)` and calls this again once if the
    /// server answered `proof_stale`.
    func signedStreamRequest(method: String, path: String, body: Data) async throws -> URLRequest {
        let (credential, stored) = try loadEnrolled()
        if case .deny(let reason) = LockScreenPolicy.decide(.serverRequest(.sensitive), context: accessContext()) {
            throw SecureRequestError.deniedByPolicy(reason)
        }
        guard let url = credential.origin.url(forAPIPath: path) else { throw SecureRequestError.invalidPath }
        let signer = try factory.loadKey(.unlock, blob: stored.unlockBlob, context: nil)
        let proof = ProofContext(
            origin: credential.origin, tokenId: credential.deviceId, signer: signer,
            epoch: try await epoch(for: credential)
        )
        return try SecureServerClient.signedRequest(
            url: url, method: method, target: path, body: body, token: credential.token, context: accessContext(),
            proof: proof, now: now()
        )
    }

    /// Records the epoch of a streamed response and applies the revocation path on 401.
    func observe(_ response: SignedResponse) throws {
        epochs.update(from: response.http)
        try handleUnauthorized(response)
    }

    private func loadEnrolled() throws -> (StoredCredential, StoredProofKeys) {
        guard accessContext() == .unlocked else { throw ProofError.locked }
        guard let credential = try credentials.load() else { throw SecureRequestError.notPaired }
        guard let stored = try keys.load(), stored.deviceId == credential.deviceId else { throw ProofError.notEnrolled }
        return (credential, stored)
    }

    private func epoch(for credential: StoredCredential) async throws -> String {
        if let epoch = epochs.current { return epoch }
        guard let url = credential.origin.url(forAPIPath: "/api/session") else { throw SecureRequestError.invalidPath }
        let request = try SecureServerClient.signedRequest(
            url: url, method: "GET", target: "/api/session", body: Data(), token: credential.token,
            context: accessContext(), proof: nil
        )
        let response = try await client.send(request)
        try handleUnauthorized(response)
        epochs.update(from: response.http)
        guard let epoch = epochs.current else { throw SecureRequestError.invalidResponse }
        return epoch
    }

    private func signedSend(
        credential: StoredCredential, method: String, path: String, query: String, body: Data,
        access: RouteAccess, signer: ProofSigning, challengeId: String
    ) async throws -> SignedResponse {
        if case .deny(let reason) = LockScreenPolicy.decide(.serverRequest(access), context: accessContext()) {
            throw SecureRequestError.deniedByPolicy(reason)
        }
        guard let url = credential.origin.url(forAPIPath: path, query: query) else { throw SecureRequestError.invalidPath }
        let target = query.isEmpty ? path : path + "?" + query
        var attempt = 0
        while true {
            attempt += 1
            let proof = ProofContext(
                origin: credential.origin, tokenId: credential.deviceId, signer: signer,
                epoch: try await epoch(for: credential), challengeId: challengeId
            )
            let request = try SecureServerClient.signedRequest(
                url: url, method: method, target: target, body: body, token: credential.token,
                context: accessContext(), proof: proof, now: now()
            )
            let response = try await client.send(request)
            epochs.update(from: response.http)
            try handleUnauthorized(response)
            // proof_stale: the server's epoch moved on (or the clocks disagree). Retry once with the
            // epoch from this response. A challenge is single-use, so privileged requests never retry.
            if response.status == 403, response.errorCode == "proof_stale", attempt == 1, challengeId.isEmpty {
                continue
            }
            return response
        }
    }

    private func handleUnauthorized(_ response: SignedResponse) throws {
        guard response.status == 401 else { return }
        try? credentials.delete()
        try? keys.delete()
        onRevoked?()
        throw SecureRequestError.unauthorized
    }
}

// MARK: - Lease keeping and lock/resign cancellation (ADR-0014 §4)

/// The answer to one lease renewal (KI-043, ADR-0014 §4 rev. 2.2). Only HTTP 409 **and** the code
/// `turn_ended` mean "the turn already ended: stop renewing, keep reading"; everything else that is not a
/// 200 is a refusal (unknown, foreign, evicted, lease expired, locked, revoked, transport error).
enum LeaseRenewal: Equatable {
    case renewed
    case turnEnded
    case refused

    static func classify(status: Int, errorCode: String?) -> LeaseRenewal {
        if status == 200 { return .renewed }
        if status == 409, errorCode == "turn_ended" { return .turnEnded }
        return .refused
    }
}

/// Renews a streamed turn's lease while the app is active and the device unlocked, and cancels the
/// turn as soon as protected data becomes unavailable (lock) or the app resigns active. The server's
/// lease timer is the backstop when this cooperation does not happen (M1-9 measures that bound).
@MainActor
final class LeaseKeeper {
    private let center: NotificationCenter
    private var observers: [NSObjectProtocol] = []
    /// The renewal loop. Readable for tests only (KI-038), so they can await its end deterministically.
    private(set) var task: Task<Void, Never>?
    private var onStop: (@MainActor () -> Void)?
    private(set) var stoppedReason: String?

    init(center: NotificationCenter = .default) {
        self.center = center
    }

    /// `renew` returns false when the lease could not be renewed (the turn ended or was refused).
    func start(
        interval: Duration, renew: @escaping @MainActor () async -> Bool, onStop: @escaping @MainActor () -> Void
    ) {
        start(interval: interval, renewal: { await renew() ? .renewed : .refused }, onStop: onStop)
    }

    /// Three-way renewal (KI-043): `.turnEnded` stops renewing only. The lock and resign-active
    /// observers and `onStop` stay in place until `stop` is called (terminal event or end of stream),
    /// so a lock before the terminal event still stops the turn.
    func start(
        interval: Duration, renewal: @escaping @MainActor () async -> LeaseRenewal,
        onStop: @escaping @MainActor () -> Void
    ) {
        stop(reason: nil)
        stoppedReason = nil
        self.onStop = onStop
        #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
        // DIAGNOSTIC BUILD ONLY (M1-9, AuraDiagnosticBuild.swift): lock and resign-active are recorded,
        // never acted on, so only the server's lease (or revocation) can end the turn.
        DiagnosticLeaseLog.shared.turnStarted()
        #else
        let names: [Notification.Name] = [
            UIApplication.protectedDataWillBecomeUnavailableNotification,
            UIApplication.willResignActiveNotification,
        ]
        observers = names.map { name in
            center.addObserver(forName: name, object: nil, queue: .main) { [weak self] note in
                MainActor.assumeIsolated { self?.stop(reason: note.name.rawValue) }
            }
        }
        #endif
        task = Task { @MainActor [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: interval)
                guard !Task.isCancelled, let self else { return }
                switch await renewal() {
                case .renewed:
                    continue
                case .turnEnded:
                    // KI-043: the server already ended the turn; its terminal event follows on the
                    // stream. Stop renewing only; lock/resign-active handling stays until `stop`.
                    return
                case .refused:
                    // KI-038 P1: the keeper may have been stopped while this renewal was in flight (the
                    // turn completed or was stopped); a refusal that returns afterwards is stale and must
                    // not act. A genuine refusal of a live turn still stops it below.
                    guard !Task.isCancelled else { return }
                    #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
                    _ = self  // DIAGNOSTIC BUILD ONLY: a refused renewal does not close the stream
                    continue
                    #else
                    self.stop(reason: "renewal refused")
                    return
                    #endif
                }
            }
        }
    }

    /// Stops renewing; with a reason, also stops the turn (`onStop`). Idempotent.
    func stop(reason: String?) {
        #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
        if task != nil { DiagnosticLeaseLog.shared.turnEnded(reason ?? "renewals stopped") }
        #endif
        task?.cancel()
        task = nil
        for observer in observers { center.removeObserver(observer) }
        observers = []
        guard let reason else {
            onStop = nil  // stopped without stopping the turn: the callback is obsolete from now on
            return
        }
        if let onStop {
            stoppedReason = reason
            self.onStop = nil
            onStop()
        }
    }
}

#if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
// MARK: - DIAGNOSTIC BUILD ONLY (M1-9): lease renewals of a non-cooperating client

/// Signer wrapper that remembers why signing failed (the Secure Enclave refusing while locked).
final class DiagnosticSigningProbe: ProofSigning {
    private let base: ProofSigning
    private(set) var refusal: Error?

    init(_ base: ProofSigning) { self.base = base }

    var keyId: String { base.keyId }
    var publicKeyDER: Data { base.publicKeyDER }

    func sign(_ message: Data) throws -> Data {
        do {
            return try base.sign(message)
        } catch {
            refusal = error
            throw error
        }
    }
}

/// Credential and K_unlock signer loaded while unlocked at turn start, kept in memory for the turn.
struct DiagnosticRenewal {
    fileprivate let credential: StoredCredential
    fileprivate let signer: ProofSigning
}

enum DiagnosticRenewalOutcome {
    case accepted
    case refusedByServer(status: Int, code: String)
    case signingRefused(String)
    case failed(String)

    var accepted: Bool {
        if case .accepted = self { return true }
        return false
    }

    /// Status words only: no ids, tokens, proofs or content.
    var summary: String {
        switch self {
        case .accepted: "signed, server accepted (200)"
        case .refusedByServer(let status, let code): "signed, server refused (\(status) \(code))"
        case .signingRefused(let error): "SECURE ENCLAVE REFUSED TO SIGN (\(error)) — nothing sent"
        case .failed(let error): "not sent or no answer (\(error))"
        }
    }
}

extension ProofSession {
    func diagnosticPrepareRenewal() throws -> DiagnosticRenewal {
        let (credential, stored) = try loadEnrolled()  // requires the unlocked state, as at any turn start
        return DiagnosticRenewal(
            credential: credential, signer: try factory.loadKey(.unlock, blob: stored.unlockBlob, context: nil)
        )
    }

    /// A lease renewal as a NON-COOPERATING client would send it: no lock-screen policy check, no
    /// locked-state refusal, the unlocked access context asserted. The Secure Enclave key policy and the
    /// server's verification are the only barriers left.
    func diagnosticRenew(_ prepared: DiagnosticRenewal, path: String) async -> DiagnosticRenewalOutcome {
        guard let url = prepared.credential.origin.url(forAPIPath: path) else { return .failed("invalid path") }
        for attempt in 1...2 {
            let probe = DiagnosticSigningProbe(prepared.signer)
            do {
                let proof = ProofContext(
                    origin: prepared.credential.origin, tokenId: prepared.credential.deviceId, signer: probe,
                    epoch: try await epoch(for: prepared.credential)
                )
                let request = try SecureServerClient.signedRequest(
                    url: url, method: "POST", target: path, body: Data("{}".utf8), token: prepared.credential.token,
                    context: .unlocked, proof: proof, now: now()
                )
                let response = try await client.send(request)
                epochs.update(from: response.http)
                try handleUnauthorized(response)
                if response.status == 200 { return .accepted }
                if response.status == 403, response.errorCode == "proof_stale", attempt == 1 { continue }
                return .refusedByServer(status: response.status, code: response.errorCode ?? "unknown")
            } catch {
                if let refusal = probe.refusal { return .signingRefused(Self.diagnosticDescribe(refusal)) }
                return .failed(Self.diagnosticDescribe(error))
            }
        }
        return .failed("proof_stale twice")
    }

    private static func diagnosticDescribe(_ error: Error) -> String {
        let error = error as NSError
        return "\(error.domain) \(error.code)"
    }
}
#endif
