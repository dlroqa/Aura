import XCTest
@testable import App

// M1 entry security gate: G-1 (Keychain), G-3 (pairing, origin binding, unpairing, revocation),
// G-4 (HTTPS only, certificate validation, no redirects with credentials), G-7 (lock policy).
// Network tests use `StubURLProtocol` (synthetic responses, no network) except
// `testInvalidCertificateIsRejected`, which talks to a real local TLS server started by CI.

/// Records every request the client issues and answers from a per-host table. Synthetic.
final class StubURLProtocol: URLProtocol {
    struct Reply {
        var status: Int
        var body: Data = Data()
        var headers: [String: String] = [:]
    }

    nonisolated(unsafe) static var replies: [String: Reply] = [:]
    nonisolated(unsafe) static var requests: [URLRequest] = []
    private static let lock = NSLock()

    static func reset() {
        lock.lock(); defer { lock.unlock() }
        replies = [:]
        requests = []
    }

    static var recorded: [URLRequest] {
        lock.lock(); defer { lock.unlock() }
        return requests
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.lock.lock()
        Self.requests.append(request)
        let reply = Self.replies[request.url?.host ?? ""] ?? Reply(status: 404)
        Self.lock.unlock()
        let response = HTTPURLResponse(url: request.url!, statusCode: reply.status, httpVersion: "HTTP/1.1", headerFields: reply.headers)!
        if (300..<400).contains(reply.status), let location = reply.headers["Location"], let target = URL(string: location) {
            client?.urlProtocol(self, wasRedirectedTo: URLRequest(url: target), redirectResponse: response)
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: reply.body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

final class InMemoryCredentialStore: CredentialStoring {
    var credential: StoredCredential?
    var saves = 0
    func load() throws -> StoredCredential? { credential }
    func save(_ credential: StoredCredential) throws { self.credential = credential; saves += 1 }
    func delete() throws { credential = nil }
}

private let token = String(repeating: "A", count: 21) + "b-_" + String(repeating: "z", count: 19)  // 43 chars
private let sessionBody = Data(#"{"device_id":"ab12cd34","device_name":"Owner iPhone"}"#.utf8)

@MainActor
final class SecurityGateTests: XCTestCase {
    private var store: InMemoryCredentialStore!
    private var context: AccessContext = .unlocked

    override func setUp() async throws {
        StubURLProtocol.reset()
        store = InMemoryCredentialStore()
        context = .unlocked
    }

    private func service() -> PairingService {
        PairingService(
            store: store, client: SecureServerClient(protocolClasses: [StubURLProtocol.self]),
            now: { Date(timeIntervalSince1970: 0) }, accessContext: { [unowned self] in self.context }
        )
    }

    // MARK: G-4 / G-3 — origin validation

    func testOriginAcceptsOnlyPlainHTTPSOrigins() throws {
        XCTAssertEqual(try ServerOrigin.parse(" https://Aura.Tail1234.ts.net/ ").string, "https://aura.tail1234.ts.net")
        XCTAssertEqual(try ServerOrigin.parse("https://aura.example:8443").string, "https://aura.example:8443")
        XCTAssertEqual(try ServerOrigin.parse("https://aura.example:443").string, "https://aura.example")
        let rejected: [(String, ServerOriginError)] = [
            ("http://aura.example", .notHTTPS),
            ("http://localhost:8000", .notHTTPS),
            ("ws://aura.example", .notHTTPS),
            ("aura.example", .invalid),
            ("", .invalid),
            ("https://user:pw@aura.example", .containsCredentials),
            ("https://aura.example/api", .containsPathQueryOrFragment),
            ("https://aura.example/?token=x", .containsPathQueryOrFragment),
            ("https://aura.example/#x", .containsPathQueryOrFragment),
        ]
        for (input, expected) in rejected {
            XCTAssertThrowsError(try ServerOrigin.parse(input), input) { XCTAssertEqual($0 as? ServerOriginError, expected, input) }
        }
    }

    func testAPIPathsCannotLeaveTheOrigin() throws {
        let origin = try ServerOrigin.parse("https://aura.example")
        XCTAssertEqual(origin.url(forAPIPath: "/api/session")?.absoluteString, "https://aura.example/api/session")
        for bad in ["api/session", "/api/../x", "//evil.example/api/x", "/api/x?token=1", "/api/x#f", "/api/@evil", "https://evil.example/api/x", "/other"] {
            XCTAssertNil(origin.url(forAPIPath: bad), bad)
        }
    }

    func testTokenFormat() {
        XCTAssertTrue(DeviceToken.isPlausible(token))
        XCTAssertFalse(DeviceToken.isPlausible("short"))
        XCTAssertFalse(DeviceToken.isPlausible(token + " "))
        XCTAssertFalse(DeviceToken.isPlausible(token.replacingOccurrences(of: "b", with: "/")))
    }

    // MARK: G-3 — pairing

    func testPairingVerifiesWithTheServerThenStoresOriginAndToken() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let paired = try await service().pair(originInput: "https://aura.example", token: " \(token)\n")
        XCTAssertEqual(paired, PairedServer(origin: "https://aura.example", deviceId: "ab12cd34", deviceName: "Owner iPhone"))
        XCTAssertEqual(store.credential?.token, token)
        XCTAssertEqual(store.credential?.origin.string, "https://aura.example")
        let request = try XCTUnwrap(StubURLProtocol.recorded.first)
        XCTAssertEqual(StubURLProtocol.recorded.count, 1)
        XCTAssertEqual(request.url?.absoluteString, "https://aura.example/api/session")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer \(token)")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Aura-Access-Context"), "unlocked")
        XCTAssertNil(request.url?.query)
    }

    func testRejectedTokenIsNotStored() async {
        StubURLProtocol.replies["aura.example"] = .init(status: 401)
        do {
            _ = try await service().pair(originInput: "https://aura.example", token: token)
            XCTFail("expected failure")
        } catch {
            XCTAssertEqual(error as? SecureRequestError, .unauthorized)
        }
        XCTAssertNil(store.credential)
    }

    func testInsecureOriginIsRejectedBeforeAnyRequest() async {
        for origin in ["http://aura.example", "http://192.168.1.20:8000", "http://localhost:8000"] {
            do {
                _ = try await service().pair(originInput: origin, token: token)
                XCTFail("expected rejection for \(origin)")
            } catch {
                XCTAssertEqual(error as? ServerOriginError, .notHTTPS)
            }
        }
        XCTAssertTrue(StubURLProtocol.recorded.isEmpty, "no request may be sent to an insecure origin")
        XCTAssertNil(store.credential)
    }

    func testNonAuraResponseIsNotStored() async {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: Data("<html>".utf8))
        do {
            _ = try await service().pair(originInput: "https://aura.example", token: token)
            XCTFail("expected failure")
        } catch {
            XCTAssertEqual(error as? SecureRequestError, .invalidResponse)
        }
        XCTAssertNil(store.credential)
    }

    func testPairingRequiresAnUnlockedDevice() async {
        context = .locked
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        do {
            _ = try await service().pair(originInput: "https://aura.example", token: token)
            XCTFail("expected denial")
        } catch {
            guard case .deniedByPolicy = error as? SecureRequestError else { return XCTFail("\(error)") }
        }
        XCTAssertTrue(StubURLProtocol.recorded.isEmpty)
    }

    // MARK: G-4 — redirects never carry the credential

    func testRedirectIsRefusedAndCredentialIsNotForwarded() async {
        StubURLProtocol.replies["aura.example"] = .init(status: 302, headers: ["Location": "https://evil.example/api/session"])
        StubURLProtocol.replies["evil.example"] = .init(status: 200, body: sessionBody)
        do {
            _ = try await service().pair(originInput: "https://aura.example", token: token)
            XCTFail("expected redirect refusal")
        } catch {
            XCTAssertEqual(error as? SecureRequestError, .redirectRefused(302))
        }
        XCTAssertFalse(StubURLProtocol.recorded.contains { $0.url?.host == "evil.example" }, "redirect target must not be requested")
        XCTAssertNil(store.credential)
    }

    // MARK: G-2 (native side) — no cookies, nothing returned to JS

    func testClientNeitherStoresNorSendsCookies() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody, headers: ["Set-Cookie": "sid=leak; Path=/; Secure"])
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        _ = try await s.authenticatedGet(path: "/api/session", access: .general)
        XCTAssertEqual(StubURLProtocol.recorded.count, 2)
        XCTAssertNil(StubURLProtocol.recorded[1].value(forHTTPHeaderField: "Cookie"))
        XCTAssertTrue(HTTPCookieStorage.shared.cookies(for: URL(string: "https://aura.example")!)?.isEmpty ?? true)
    }

    func testBridgeResultsNeverContainTheToken() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        for state in [s.state, .revoked(origin: "https://aura.example"), .unpaired] {
            let json = try JSONSerialization.data(withJSONObject: PairingJSON.state(state))
            XCTAssertFalse(String(decoding: json, as: UTF8.self).contains(token))
        }
        let keys = Set(PairingJSON.state(s.state).keys)
        // M1A (ADR-0014) adds the public enrollment flag, and the K_unlock fingerprint once enrolled.
        XCTAssertEqual(keys, ["state", "origin", "deviceId", "deviceName", "enrolled"])
        let enrolled = PairingJSON.state(s.state, enrollment: .enrolled(keyId: String(repeating: "a", count: 32)))
        XCTAssertEqual(Set(enrolled.keys), ["state", "origin", "deviceId", "deviceName", "enrolled", "keyId"])
    }

    // MARK: G-3 — origin binding, revocation, unpairing

    func testRequestsGoOnlyToTheBoundOriginAndRePairingReplacesIt() async throws {
        StubURLProtocol.replies["a.example"] = .init(status: 200, body: sessionBody)
        StubURLProtocol.replies["b.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://a.example", token: token)
        _ = try await s.authenticatedGet(path: "/api/session", access: .general)
        XCTAssertEqual(Set(StubURLProtocol.recorded.compactMap { $0.url?.host }), ["a.example"])
        _ = try await s.pair(originInput: "https://b.example", token: token)
        StubURLProtocol.reset()
        StubURLProtocol.replies["b.example"] = .init(status: 200, body: sessionBody)
        _ = try await s.authenticatedGet(path: "/api/session", access: .general)
        XCTAssertEqual(StubURLProtocol.recorded.compactMap { $0.url?.host }, ["b.example"])
    }

    func testRevokedCredentialIsClearedFromState() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        StubURLProtocol.replies["aura.example"] = .init(status: 401)
        let state = await s.verify()
        XCTAssertEqual(state, .revoked(origin: "https://aura.example"))
        XCTAssertNil(store.credential, "revoked credential must be deleted")
        do {
            _ = try await s.authenticatedGet(path: "/api/session", access: .general)
            XCTFail("expected notPaired")
        } catch {
            XCTAssertEqual(error as? SecureRequestError, .notPaired)
        }
    }

    func testUnreachableServerIsNotTreatedAsRevoked() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        StubURLProtocol.replies["aura.example"] = .init(status: 503)
        let state = await s.verify()
        guard case .paired = state else { return XCTFail("\(state)") }
        XCTAssertNotNil(store.credential)
    }

    func testLocalUnpairDeletesWithoutContactingTheServer() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        StubURLProtocol.reset()
        try s.unpair()
        XCTAssertNil(store.credential)
        XCTAssertEqual(s.state, .unpaired)
        XCTAssertTrue(StubURLProtocol.recorded.isEmpty)
    }

    // MARK: G-7 — lock-screen policy

    func testAccessContextDefaultsToNotUnlocked() {
        XCTAssertEqual(AccessContext.from(protectedDataAvailable: true, appActive: true), .unlocked)
        XCTAssertEqual(AccessContext.from(protectedDataAvailable: false, appActive: true), .locked)
        XCTAssertEqual(AccessContext.from(protectedDataAvailable: false, appActive: false), .locked)
        XCTAssertEqual(AccessContext.from(protectedDataAvailable: true, appActive: false), .unknown)
        XCTAssertEqual(AccessContext.from(protectedDataAvailable: nil, appActive: true), .unknown)
    }

    func testLockScreenPolicyTable() {
        for ctx in [AccessContext.unlocked, .locked, .unknown] {
            XCTAssertEqual(LockScreenPolicy.decide(.stopSession, context: ctx), .allow, "stop is always allowed")
            XCTAssertEqual(LockScreenPolicy.decide(.serverRequest(.general), context: ctx), .allow)
            XCTAssertEqual(LockScreenPolicy.decide(.startLockedVoiceSession(activationEnabled: true), context: ctx), .allow)
            XCTAssertNotEqual(LockScreenPolicy.decide(.startLockedVoiceSession(activationEnabled: false), context: ctx), .allow)
            let unlockedOnly: [LockScreenOperation] = [.serverRequest(.sensitive), .serverRequest(.admin), .changeSecuritySettings]
            for op in unlockedOnly {
                XCTAssertEqual(LockScreenPolicy.decide(op, context: ctx) == .allow, ctx == .unlocked, "\(op) in \(ctx)")
            }
        }
    }

    func testSensitiveRequestWhileLockedIsNeverSent() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        StubURLProtocol.reset()
        for ctx in [AccessContext.locked, .unknown] {
            context = ctx
            for access in [RouteAccess.sensitive, .admin] {
                do {
                    _ = try await s.authenticatedGet(path: "/api/memory", access: access)
                    XCTFail("expected denial")
                } catch {
                    guard case .deniedByPolicy = error as? SecureRequestError else { return XCTFail("\(error)") }
                }
            }
        }
        XCTAssertTrue(StubURLProtocol.recorded.isEmpty)
        XCTAssertNotNil(store.credential, "a policy denial must not unpair")
    }

    func testLockedGeneralRequestCarriesTheLockedContext() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        context = .locked
        _ = try await s.authenticatedGet(path: "/api/session", access: .general)
        XCTAssertEqual(StubURLProtocol.recorded.last?.value(forHTTPHeaderField: "Aura-Access-Context"), "locked")
    }

    func testUnpairAndSettingsChangesRequireUnlock() async throws {
        StubURLProtocol.replies["aura.example"] = .init(status: 200, body: sessionBody)
        let s = service()
        _ = try await s.pair(originInput: "https://aura.example", token: token)
        context = .locked
        XCTAssertThrowsError(try s.unpair())
        XCTAssertNotNil(store.credential)
    }

    func testLockActivationDefaultsOff() throws {
        let defaults = try XCTUnwrap(UserDefaults(suiteName: "aura.tests.\(UUID().uuidString)"))
        let setting = LockActivationSetting(defaults: defaults)
        XCTAssertFalse(setting.isEnabled)
        setting.set(true)
        XCTAssertTrue(setting.isEnabled)
    }
}

// MARK: - G-1 Keychain (real Security framework on the simulator)

final class KeychainCredentialStoreTests: XCTestCase {
    private var store: KeychainCredentialStore!

    override func setUp() {
        store = KeychainCredentialStore(service: "io.github.dlroqa.aura.tests.\(UUID().uuidString)")
    }

    override func tearDown() {
        try? store.delete()
    }

    private func credential(_ origin: String = "https://aura.example") throws -> StoredCredential {
        StoredCredential(origin: try ServerOrigin.parse(origin), token: token, deviceId: "ab12cd34", deviceName: "Owner iPhone", pairedAt: Date(timeIntervalSince1970: 1))
    }

    func testRoundTripReplaceAndDelete() throws {
        XCTAssertNil(try store.load())
        try store.save(try credential())
        XCTAssertEqual(try store.load(), try credential())
        try store.save(try credential("https://other.example"))
        XCTAssertEqual(try store.load()?.origin.string, "https://other.example", "save replaces the single item")
        try store.delete()
        XCTAssertNil(try store.load())
        XCTAssertNoThrow(try store.delete(), "deleting a missing item is not an error")
    }

    func testItemIsThisDeviceOnlyAfterFirstUnlock() throws {
        try store.save(try credential())
        XCTAssertEqual(try store.storedAccessibility(), kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly as String)
    }

    func testItemIsNotSynchronizable() throws {
        try store.save(try credential())
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: store.service,
            kSecAttrSynchronizable as String: kCFBooleanTrue as Any,
            kSecReturnAttributes as String: true,
        ]
        var item: CFTypeRef?
        XCTAssertEqual(SecItemCopyMatching(query as CFDictionary, &item), errSecItemNotFound)
    }
}

// MARK: - R-2 item E: transport errors carry a fixed message across the bridge

@MainActor
final class TransportMessageTests: XCTestCase {
    private let canary = "aura-canary-host-3f9a.example"

    private func hostileURLError() -> URLError {
        URLError(.cannotConnectToHost, userInfo: [
            NSURLErrorFailingURLStringErrorKey: "https://\(canary)/api/pairing",
            NSLocalizedDescriptionKey: "Could not connect to \(canary).",
        ])
    }

    /// REGRESSION: neither the stored message nor `message` repeats the system text (it may name the
    /// host); the numeric code is kept for classification.
    func testTransportErrorsUseTheFixedMessageAndKeepTheCode() {
        let error = SecureRequestError.transportFailure(hostileURLError())
        guard case let .transport(code, stored) = error else { return XCTFail("not a transport error") }
        XCTAssertEqual(code, URLError.Code.cannotConnectToHost.rawValue)
        XCTAssertFalse(stored.contains(canary))
        XCTAssertEqual(error.message, SecureRequestError.transportMessage)
        // Even a value built with system text never shows it.
        XCTAssertEqual(SecureRequestError.transport(code: -1005, message: "lost \(canary)").message,
                       SecureRequestError.transportMessage)
    }

    /// REGRESSION: the pairing screen (`pairingMessage`) and the conversation bridge never receive it.
    func testThePairingAndConversationBridgesNeverReceiveTheSystemText() {
        let error = SecureRequestError.transportFailure(hostileURLError())
        XCTAssertFalse(pairingMessage(for: error).contains(canary))
        XCTAssertEqual(pairingMessage(for: error), SecureRequestError.transportMessage)
        let (message, code) = AuraConversationPlugin.errorCode(error)
        XCTAssertFalse(message.contains(canary))
        XCTAssertEqual(code, "network")
    }
}

// MARK: - G-4 certificate validation against a real TLS server

final class CertificateValidationTests: XCTestCase {
    /// CI starts an HTTPS server with a self-signed certificate and passes its URL through
    /// `TEST_RUNNER_AURA_UNTRUSTED_TLS_URL`. Without it the test is skipped (reported as skipped,
    /// and the iOS workflow fails if it was skipped there).
    func testInvalidCertificateIsRejected() async throws {
        guard let raw = ProcessInfo.processInfo.environment["AURA_UNTRUSTED_TLS_URL"] else {
            throw XCTSkip("AURA_UNTRUSTED_TLS_URL not set (CI provides a self-signed TLS server)")
        }
        let origin = try ServerOrigin.parse(raw)
        let client = SecureServerClient(timeout: 10)
        do {
            _ = try await client.get(origin: origin, path: "/api/session", token: token, access: .general, context: .unlocked)
            XCTFail("a self-signed certificate must not be trusted")
        } catch let SecureRequestError.transport(code, message) {
            let tlsFailures = [
                NSURLErrorServerCertificateUntrusted, NSURLErrorServerCertificateHasUnknownRoot,
                NSURLErrorServerCertificateHasBadDate, NSURLErrorServerCertificateNotYetValid,
                NSURLErrorSecureConnectionFailed, NSURLErrorClientCertificateRejected,
            ]
            print("AURA_TLS_REJECTION code=\(code) message=\(message)")
            XCTAssertTrue(tlsFailures.contains(code), "expected a TLS trust failure, got \(code): \(message)")
        }
    }
}
