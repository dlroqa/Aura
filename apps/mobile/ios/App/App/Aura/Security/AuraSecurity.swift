import Foundation
import Security
import UIKit

// M1 entry security gate (G-1, G-3, G-4, G-7), ADR-0007 + ADR-0010.
//
// The paired server credential lives only in native code: the web layer hands the token over once,
// at pairing, and afterwards sees only the server origin and the device id/name. Authenticated
// requests are made here, never by the WebView.

// MARK: - Server origin (G-3 origin binding, G-4 HTTPS only)

enum ServerOriginError: Error, Equatable {
    case invalid
    case notHTTPS
    case containsCredentials
    case containsPathQueryOrFragment
}

/// `https://host[:port]` — the only kind of address a credential is ever bound to or sent to.
struct ServerOrigin: Equatable, Codable, Sendable {
    let host: String
    let port: Int?

    var string: String { port.map { "https://\(host):\($0)" } ?? "https://\(host)" }

    static func parse(_ input: String) throws -> ServerOrigin {
        let trimmed = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let parts = URLComponents(string: trimmed), let scheme = parts.scheme?.lowercased() else {
            throw ServerOriginError.invalid
        }
        guard scheme == "https" else { throw ServerOriginError.notHTTPS }
        guard parts.user == nil, parts.password == nil else { throw ServerOriginError.containsCredentials }
        guard parts.query == nil, parts.fragment == nil, parts.path.isEmpty || parts.path == "/" else {
            throw ServerOriginError.containsPathQueryOrFragment
        }
        guard let host = parts.host?.lowercased(), !host.isEmpty else { throw ServerOriginError.invalid }
        if let port = parts.port, !(1...65535).contains(port) { throw ServerOriginError.invalid }
        return ServerOrigin(host: host, port: parts.port == 443 ? nil : parts.port)
    }

    /// Absolute URL for an API path on this origin. Paths are fixed strings chosen by native code;
    /// anything that could change the target (scheme, host, `..`, `//`, query) is rejected.
    func url(forAPIPath path: String) -> URL? {
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/-_.")
        guard path.hasPrefix("/api/"), !path.contains(".."), !path.contains("//"),
              path.unicodeScalars.allSatisfy({ allowed.contains($0) })
        else { return nil }
        guard let url = URL(string: string + path), url.host?.lowercased() == host, url.scheme == "https" else {
            return nil
        }
        return url
    }
}

/// Server tokens are `secrets.token_urlsafe(32)` (ADR-0007): 43 base64url characters.
enum DeviceToken {
    static func isPlausible(_ token: String) -> Bool {
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")
        return (43...256).contains(token.count) && token.unicodeScalars.allSatisfy { allowed.contains($0) }
    }
}

// MARK: - Keychain credential storage (G-1)

struct StoredCredential: Codable, Equatable, Sendable {
    var origin: ServerOrigin
    var token: String
    var deviceId: String
    var deviceName: String
    var pairedAt: Date
}

protocol CredentialStoring: AnyObject {
    func load() throws -> StoredCredential?
    func save(_ credential: StoredCredential) throws
    func delete() throws
}

struct KeychainError: Error, Equatable {
    let status: OSStatus
}

/// One generic-password item. Accessibility `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`
/// (ADR-0010 §5): readable after the first unlock since boot, also while locked (so an explicitly
/// enabled locked-screen activation can reach `general` routes); never synchronised, never
/// migrated to another device or another device's backup (Apple documentation).
final class KeychainCredentialStore: CredentialStoring {
    static let accessibility = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly

    let service: String
    let account: String

    init(service: String = "io.github.dlroqa.aura.paired-server", account: String = "credential") {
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

    func load() throws -> StoredCredential? {
        var query = baseQuery
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &item)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = item as? Data else { throw KeychainError(status: status) }
        return try JSONDecoder().decode(StoredCredential.self, from: data)
    }

    func save(_ credential: StoredCredential) throws {
        try delete()
        var attributes = baseQuery
        attributes[kSecValueData as String] = try JSONEncoder().encode(credential)
        attributes[kSecAttrAccessible as String] = Self.accessibility
        let status = SecItemAdd(attributes as CFDictionary, nil)
        guard status == errSecSuccess else { throw KeychainError(status: status) }
    }

    func delete() throws {
        let status = SecItemDelete(baseQuery as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw KeychainError(status: status) }
    }

    /// The stored item's accessibility attribute (tests verify the policy on the real item).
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

// MARK: - Lock-screen policy (G-7, ADR-0010)

/// Where the request is being made from. Anything not positively `unlocked` is treated as locked.
enum AccessContext: String, Sendable {
    case unlocked
    case locked
    case unknown

    static func from(protectedDataAvailable: Bool?, appActive: Bool?) -> AccessContext {
        guard let protectedDataAvailable, let appActive else { return .unknown }
        if !protectedDataAvailable { return .locked }
        return appActive ? .unlocked : .unknown
    }

    @MainActor static func current() -> AccessContext {
        let app = UIApplication.shared
        return from(protectedDataAvailable: app.isProtectedDataAvailable, appActive: app.applicationState == .active)
    }
}

/// Mirrors the server's access classes (`server/aura_server/access.py`).
enum RouteAccess: String, Sendable {
    case general
    case sensitive
    case admin
}

enum LockScreenOperation: Equatable, Sendable {
    /// Explicit locked-screen voice activation (`StartLockScreenCheckIntent`).
    case startLockedVoiceSession(activationEnabled: Bool)
    /// Any termination path. Never requires authentication.
    case stopSession
    case serverRequest(RouteAccess)
    /// Pairing, unpairing, credential and security settings (including the lock activation toggle).
    case changeSecuritySettings
}

enum PolicyDecision: Equatable, Sendable {
    case allow
    case deny(String)
}

enum LockScreenPolicy {
    static let activationDisabledMessage =
        "Voice activation while locked is turned off. Turn it on in Aura → Settings → Security & pairing."

    static func decide(_ operation: LockScreenOperation, context: AccessContext) -> PolicyDecision {
        switch operation {
        case .stopSession:
            return .allow
        case .startLockedVoiceSession(let enabled):
            return enabled ? .allow : .deny(activationDisabledMessage)
        case .serverRequest(.general):
            return .allow
        case .serverRequest(.sensitive), .serverRequest(.admin), .changeSecuritySettings:
            return context == .unlocked ? .allow : .deny("This requires an unlocked iPhone.")
        }
    }
}

/// Owner-controlled switch for locked-screen voice activation (ADR-0010 §4). Default **off**.
/// Not a secret; stored in app-private defaults. Changed only from the in-app Settings screen.
struct LockActivationSetting {
    static let key = "aura.security.lockScreenActivationEnabled"
    var defaults: UserDefaults = .standard

    var isEnabled: Bool { defaults.bool(forKey: Self.key) }

    func set(_ enabled: Bool) { defaults.set(enabled, forKey: Self.key) }
}

// MARK: - Native authenticated HTTPS client (G-3, G-4)

enum SecureRequestError: Error, Equatable {
    case notPaired
    case invalidPath
    case deniedByPolicy(String)
    case unauthorized
    case redirectRefused(Int)
    case http(Int)
    case transport(code: Int, message: String)
    case invalidResponse

    var message: String {
        switch self {
        case .notPaired: "Not paired with an Aura server."
        case .invalidPath: "Invalid request."
        case .deniedByPolicy(let reason): reason
        case .unauthorized: "The server rejected this device's credential (revoked or invalid)."
        case .redirectRefused(let status): "The server answered with a redirect (HTTP \(status)); Aura does not follow redirects with credentials."
        case .http(let status): "Server error (HTTP \(status))."
        case .transport: Self.transportMessage
        case .invalidResponse: "Unexpected response (not an Aura server)."
        }
    }

    /// R-2 item E: one fixed, content-free text for every transport failure. The system's
    /// `localizedDescription` may name the host or URL, and `message` crosses into the WebView (the
    /// pairing screen shows it), so it is never used; the numeric code keeps the classification.
    static let transportMessage = "The Aura server could not be reached. Check the connection and try again."

    static func transportFailure(_ error: URLError) -> SecureRequestError {
        .transport(code: error.errorCode, message: transportMessage)
    }
}

/// Refuses every redirect, so an `Authorization` header can never be forwarded to another origin
/// or path. Apple: passing nil "refuse[s] the redirect and return[s] the body of the redirect response".
final class RedirectRefusingDelegate: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest, completionHandler: @escaping @Sendable (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }
    // No authentication-challenge method on purpose: server trust uses the system's default
    // certificate validation (G-4). CI fails if a trust override appears in the sources.
}

final class SecureServerClient {
    static let accessContextHeader = "Aura-Access-Context"

    let session: URLSession  // internal: the M1A signed-request extension (AuraProofs.swift) reuses it

    /// `protocolClasses` lets tests intercept requests; production uses the system stack.
    init(protocolClasses: [AnyClass]? = nil, timeout: TimeInterval = 15) {
        let config = URLSessionConfiguration.ephemeral
        config.httpCookieAcceptPolicy = .never
        config.httpShouldSetCookies = false
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.urlCredentialStorage = nil
        config.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        config.timeoutIntervalForRequest = timeout
        if let protocolClasses { config.protocolClasses = protocolClasses }
        session = URLSession(configuration: config, delegate: RedirectRefusingDelegate(), delegateQueue: nil)
    }

    deinit { session.finishTasksAndInvalidate() }

    /// Authenticated GET. The policy check happens before anything is sent.
    func get(
        origin: ServerOrigin, path: String, token: String, access: RouteAccess, context: AccessContext
    ) async throws -> Data {
        if case .deny(let reason) = LockScreenPolicy.decide(.serverRequest(access), context: context) {
            throw SecureRequestError.deniedByPolicy(reason)
        }
        guard let url = origin.url(forAPIPath: path) else { throw SecureRequestError.invalidPath }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue(context.rawValue, forHTTPHeaderField: Self.accessContextHeader)
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let error as URLError {
            throw SecureRequestError.transportFailure(error)
        }
        guard let http = response as? HTTPURLResponse else { throw SecureRequestError.invalidResponse }
        switch http.statusCode {
        case 200..<300: return data
        case 300..<400: throw SecureRequestError.redirectRefused(http.statusCode)
        case 401: throw SecureRequestError.unauthorized
        case 403:
            throw SecureRequestError.deniedByPolicy("The server requires an unlocked iPhone for this.")
        default: throw SecureRequestError.http(http.statusCode)
        }
    }
}

// MARK: - Pairing, verification, unpairing, revocation (G-3)

struct PairedServer: Equatable, Sendable {
    let origin: String
    let deviceId: String
    let deviceName: String
}

enum PairingState: Equatable, Sendable {
    case unpaired
    case paired(PairedServer)
    /// The server rejected the stored credential; it has been deleted from the Keychain.
    case revoked(origin: String)
    /// The Keychain could not be read (for example before the first unlock after a restart).
    case unavailable(String)
}

@MainActor
final class PairingService {
    static let shared = PairingService(store: KeychainCredentialStore(), client: SecureServerClient())

    private let store: CredentialStoring
    private let client: SecureServerClient
    private let now: () -> Date
    private let accessContext: @MainActor () -> AccessContext
    private var revokedOrigin: String?

    init(
        store: CredentialStoring, client: SecureServerClient, now: @escaping () -> Date = Date.init,
        accessContext: @escaping @MainActor () -> AccessContext = { AccessContext.current() }
    ) {
        self.store = store
        self.client = client
        self.now = now
        self.accessContext = accessContext
    }

    private struct SessionInfo: Decodable {
        let device_id: String
        let device_name: String
    }

    var state: PairingState {
        do {
            if let credential = try store.load() {
                return .paired(Self.publicInfo(credential))
            }
        } catch {
            return .unavailable("The secure credential store is not available right now.")
        }
        if let revokedOrigin { return .revoked(origin: revokedOrigin) }
        return .unpaired
    }

    /// Verifies the token against `GET /api/session` on the given HTTPS origin and, only on
    /// success, stores origin + token together in the Keychain. Pairing with a different origin is
    /// the explicit re-pairing step: it replaces the previous binding.
    func pair(originInput: String, token rawToken: String) async throws -> PairedServer {
        guard case .allow = LockScreenPolicy.decide(.changeSecuritySettings, context: accessContext()) else {
            throw SecureRequestError.deniedByPolicy("Unlock your iPhone to pair Aura.")
        }
        let origin = try ServerOrigin.parse(originInput)
        let token = rawToken.trimmingCharacters(in: .whitespacesAndNewlines)
        guard DeviceToken.isPlausible(token) else { throw PairingError.malformedToken }
        let data = try await client.get(origin: origin, path: "/api/session", token: token, access: .general, context: accessContext())
        guard let info = try? JSONDecoder().decode(SessionInfo.self, from: data) else {
            throw SecureRequestError.invalidResponse
        }
        let credential = StoredCredential(
            origin: origin, token: token, deviceId: info.device_id, deviceName: info.device_name, pairedAt: now()
        )
        try store.save(credential)
        revokedOrigin = nil
        return Self.publicInfo(credential)
    }

    /// Checks the stored credential with the server. A 401 means revoked (or otherwise invalid):
    /// the credential is deleted so it is no longer part of the app's state.
    func verify() async -> PairingState {
        let credential: StoredCredential
        do {
            guard let stored = try store.load() else { return state }
            credential = stored
        } catch {
            return state
        }
        do {
            _ = try await authenticatedGet(credential: credential, path: "/api/session", access: .general)
            return .paired(Self.publicInfo(credential))
        } catch SecureRequestError.unauthorized {
            return state
        } catch {
            return .paired(Self.publicInfo(credential))  // unreachable ≠ revoked; caller shows the error
        }
    }

    /// Authenticated request for native features. Never exposed as a generic JS method.
    func authenticatedGet(path: String, access: RouteAccess) async throws -> Data {
        guard let credential = try store.load() else { throw SecureRequestError.notPaired }
        return try await authenticatedGet(credential: credential, path: path, access: access)
    }

    private func authenticatedGet(credential: StoredCredential, path: String, access: RouteAccess) async throws -> Data {
        do {
            return try await client.get(
                origin: credential.origin, path: path, token: credential.token, access: access, context: accessContext()
            )
        } catch SecureRequestError.unauthorized {
            try? store.delete()
            revokedOrigin = credential.origin.string
            throw SecureRequestError.unauthorized
        }
    }

    /// Local unpairing: forgets the credential on this iPhone only. Server-side revocation is a
    /// separate step on the server (`python -m aura_server.tokens revoke <id>`).
    func unpair() throws {
        guard case .allow = LockScreenPolicy.decide(.changeSecuritySettings, context: accessContext()) else {
            throw SecureRequestError.deniedByPolicy("Unlock your iPhone to unpair Aura.")
        }
        try store.delete()
        revokedOrigin = nil
    }

    static func publicInfo(_ credential: StoredCredential) -> PairedServer {
        PairedServer(origin: credential.origin.string, deviceId: credential.deviceId, deviceName: credential.deviceName)
    }
}

enum PairingError: Error, Equatable {
    case malformedToken
}

/// User-facing text for pairing errors. Never contains the token.
func pairingMessage(for error: any Error) -> String {
    if let error = error as? SecureRequestError { return error.message }
    if let error = error as? ServerOriginError {
        switch error {
        case .notHTTPS: return "The server address must start with https://."
        case .containsCredentials: return "The server address must not contain a user name or password."
        case .containsPathQueryOrFragment: return "Enter only the server address, for example https://aura.example.ts.net."
        case .invalid: return "That is not a valid server address."
        }
    }
    if error as? PairingError == .malformedToken { return "That does not look like an Aura pairing token." }
    if error is KeychainError { return "The credential could not be stored securely." }
    return "Pairing failed."
}
