import CryptoKit
import LocalAuthentication
import XCTest
@testable import App

// M1A native security bridge (ADR-0014 rev. 2 + 2.1). SOFTWARE P-256 keys stand in for the Secure
// Enclave keys (the simulator has no Secure Enclave); these tests are NOT evidence of Secure Enclave
// behaviour, lock-state signing or Face ID (M1-9, M1-10 on the owner's iPhone). Synthetic data only.

/// Software stand-in for a Secure Enclave signing key.
struct SoftwareSigner: ProofSigning {
    let signing: P256.Signing.PrivateKey
    var publicKeyDER: Data { signing.publicKey.derRepresentation }
    var keyId: String { ProofFormat.keyId(publicKeyDER: publicKeyDER) }
    func sign(_ message: Data) throws -> Data { try signing.signature(for: message).derRepresentation }
}

final class SoftwareKeyFactory: ProofKeyFactory {
    var isAvailable = true
    var refusePresence = false
    private(set) var presenceContexts: [LAContext] = []

    func makeKey(_ kind: ProofKeyKind) throws -> (blob: Data, signer: ProofSigning) {
        let key = P256.Signing.PrivateKey()
        return (key.rawRepresentation, SoftwareSigner(signing: key))
    }

    func loadKey(_ kind: ProofKeyKind, blob: Data, context: LAContext?) throws -> ProofSigning {
        if kind == .presence {
            guard let context else { throw ProofError.presenceCancelled }
            presenceContexts.append(context)
            if refusePresence { throw ProofError.presenceCancelled }
        }
        return SoftwareSigner(signing: try P256.Signing.PrivateKey(rawRepresentation: blob))
    }
}

final class InMemoryProofKeyStore: ProofKeyStoring {
    var keys: StoredProofKeys?
    func load() throws -> StoredProofKeys? { keys }
    func save(_ keys: StoredProofKeys) throws { self.keys = keys }
    func delete() throws { keys = nil }
}

/// Answers by "METHOD /path[?query]" from per-route queues (the last reply repeats) and records every
/// request with its body. Synthetic; no network.
final class RouteStub: URLProtocol {
    struct Reply {
        var status: Int
        var body: Data = Data()
        var headers: [String: String] = [:]
    }

    nonisolated(unsafe) static var replies: [String: [Reply]] = [:]
    nonisolated(unsafe) static var recorded: [(request: URLRequest, body: Data)] = []
    private static let lock = NSLock()

    static func reset() {
        lock.lock(); defer { lock.unlock() }
        replies = [:]
        recorded = []
    }

    static func on(_ route: String, _ reply: Reply) {
        lock.lock(); defer { lock.unlock() }
        replies[route, default: []].append(reply)
    }

    static var requests: [(request: URLRequest, body: Data)] {
        lock.lock(); defer { lock.unlock() }
        return recorded
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    static func readBody(_ request: URLRequest) -> Data {
        if let body = request.httpBody { return body }
        guard let stream = request.httpBodyStream else { return Data() }
        stream.open()
        defer { stream.close() }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while stream.hasBytesAvailable {
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count <= 0 { break }
            data.append(buffer, count: count)
        }
        return data
    }

    override func startLoading() {
        let body = Self.readBody(request)
        var route = "\(request.httpMethod ?? "GET") \(request.url?.path ?? "")"
        if let query = request.url?.query { route += "?\(query)" }
        Self.lock.lock()
        Self.recorded.append((request, body))
        var reply = Reply(status: 404)
        if var queue = Self.replies[route], let first = queue.first {
            reply = first
            if queue.count > 1 { queue.removeFirst(); Self.replies[route] = queue }
        }
        Self.lock.unlock()
        let response = HTTPURLResponse(url: request.url!, statusCode: reply.status, httpVersion: "HTTP/1.1", headerFields: reply.headers)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: reply.body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

private let proofToken = String(repeating: "Q", count: 21) + "x-_" + String(repeating: "k", count: 19)
private let epochA = "ZXBvY2gtYS1zeW50aGV0Yw"  // 16 bytes, base64url: 22 characters like a server epoch
private let epochB = "ZXBvY2gtYi1zeW50aGV0Yw"

private func json(_ object: Any) -> Data { try! JSONSerialization.data(withJSONObject: object) }

/// The repository root, from this file's location (simulator tests run on the host Mac).
private func repositoryFile(_ relative: String) -> URL {
    var url = URL(fileURLWithPath: #filePath)
    for _ in 0..<6 { url.deleteLastPathComponent() }
    return url.appendingPathComponent(relative)
}

/// Parses an `Aura-Proof` header into its 7 fields.
private func proofFields(_ request: URLRequest) -> [String]? {
    request.value(forHTTPHeaderField: ProofFormat.header)?.components(separatedBy: ";")
}

/// Verifies a recorded request's proof against the canonical string rebuilt from what was sent.
private func verifyProof(_ recorded: (request: URLRequest, body: Data), publicKey: P256.Signing.PublicKey) -> Bool {
    guard let fields = proofFields(recorded.request), fields.count == 7, let url = recorded.request.url,
          let timestamp = Int(fields[3]), let der = ProofFormat.base64urlDecode(fields[6]),
          let signature = try? P256.Signing.ECDSASignature(derRepresentation: der) else { return false }
    var target = url.path
    if let query = url.query { target += "?" + query }
    let canonical = ProofFormat.canonical(
        origin: "https://aura.example", method: recorded.request.httpMethod ?? "GET", target: target,
        bodySHA256Hex: ProofFormat.sha256Hex(recorded.body), tokenId: "dev1", epoch: fields[2],
        timestamp: timestamp, nonce: fields[4], challengeId: fields[5]
    )
    return publicKey.isValidSignature(signature, for: Data(canonical.utf8))
}

@MainActor
final class ProofKeyTests: XCTestCase {
    private var credentials: InMemoryCredentialStore!
    private var keys: InMemoryProofKeyStore!
    private var factory: SoftwareKeyFactory!
    private var context: AccessContext = .unlocked
    private var revoked = 0

    override func setUp() async throws {
        RouteStub.reset()
        credentials = InMemoryCredentialStore()
        credentials.credential = StoredCredential(
            origin: try ServerOrigin.parse("https://aura.example"), token: proofToken, deviceId: "dev1",
            deviceName: "Synthetic iPhone", pairedAt: Date(timeIntervalSince1970: 1_797_000_000)
        )
        keys = InMemoryProofKeyStore()
        factory = SoftwareKeyFactory()
        context = .unlocked
        revoked = 0
    }

    private func session() -> ProofSession {
        let session = ProofSession(
            credentials: credentials, keys: keys, factory: factory,
            client: SecureServerClient(protocolClasses: [RouteStub.self]),
            accessContext: { [unowned self] in self.context }
        )
        session.onRevoked = { [unowned self] in self.revoked += 1 }
        return session
    }

    private func sessionReply() {
        RouteStub.on("GET /api/session", .init(status: 200, body: json(["device_id": "dev1"]), headers: [ProofFormat.epochHeader: epochA]))
    }

    private func enrolled() throws -> (unlock: P256.Signing.PrivateKey, presence: P256.Signing.PrivateKey) {
        let unlock = P256.Signing.PrivateKey()
        let presence = P256.Signing.PrivateKey()
        keys.keys = StoredProofKeys(
            unlockBlob: unlock.rawRepresentation, presenceBlob: presence.rawRepresentation,
            unlockKeyId: ProofFormat.keyId(publicKeyDER: unlock.publicKey.derRepresentation),
            presenceKeyId: ProofFormat.keyId(publicKeyDER: presence.publicKey.derRepresentation),
            deviceId: "dev1", enrolledAt: Date()
        )
        return (unlock, presence)
    }

    // MARK: Shared canonical-string vectors (Swift ⇄ Python, ADR-0014 §3)

    func testCanonicalStringsAndPythonSignaturesMatchTheSharedVectors() throws {
        let data = try Data(contentsOf: repositoryFile("tests/vectors/proof-v1.json"))
        let document = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let cases = try XCTUnwrap(document["cases"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(cases.count, 4)
        for (index, item) in cases.enumerated() {
            let fields = try XCTUnwrap(item["fields"] as? [String: Any])
            let body = try XCTUnwrap(item["body_utf8"] as? String)
            XCTAssertEqual(ProofFormat.sha256Hex(Data(body.utf8)), fields["body_hash"] as? String, "case \(index)")
            let canonical = ProofFormat.canonical(
                origin: try XCTUnwrap(fields["origin"] as? String), method: try XCTUnwrap(fields["method"] as? String),
                target: try XCTUnwrap(fields["target"] as? String), bodySHA256Hex: ProofFormat.sha256Hex(Data(body.utf8)),
                tokenId: try XCTUnwrap(fields["token_id"] as? String), epoch: try XCTUnwrap(fields["epoch"] as? String),
                timestamp: try XCTUnwrap(fields["timestamp"] as? Int), nonce: try XCTUnwrap(fields["nonce"] as? String),
                challengeId: try XCTUnwrap(fields["challenge_id"] as? String)
            )
            let lines = try XCTUnwrap(item["canonical_lines"] as? [String])
            XCTAssertEqual(canonical, lines.joined(separator: "\n"), "case \(index)")
            for signed in try XCTUnwrap(item["signatures"] as? [[String: Any]]) {
                let der = try XCTUnwrap(Data(base64Encoded: try XCTUnwrap(signed["public_key_spki_der_b64"] as? String)))
                XCTAssertEqual(ProofFormat.keyId(publicKeyDER: der), signed["key_id"] as? String, "case \(index)")
                let publicKey = try P256.Signing.PublicKey(derRepresentation: der)
                let signatureDER = try XCTUnwrap(ProofFormat.base64urlDecode(try XCTUnwrap(signed["signature_b64url"] as? String)))
                let signature = try P256.Signing.ECDSASignature(derRepresentation: signatureDER)
                XCTAssertTrue(publicKey.isValidSignature(signature, for: Data(canonical.utf8)), "case \(index)")
            }
            // Swift-produced signature over the same string, printed for the Python cross-check
            // (recorded into the vector file from the CI log; pytest then verifies it).
            let swiftKey = P256.Signing.PrivateKey()
            let swiftSignature = try SoftwareSigner(signing: swiftKey).sign(Data(canonical.utf8))
            XCTAssertTrue(swiftKey.publicKey.isValidSignature(
                try P256.Signing.ECDSASignature(derRepresentation: swiftSignature), for: Data(canonical.utf8)
            ))
            print("AURA_SWIFT_PROOF_VECTOR case=\(index) key=\(swiftKey.publicKey.derRepresentation.base64EncodedString()) sig=\(ProofFormat.base64url(swiftSignature))")
        }
    }

    func testBase64urlRoundTripAndNonceFormat() {
        let bytes = Data((0..<255).map { UInt8($0) })
        XCTAssertEqual(ProofFormat.base64urlDecode(ProofFormat.base64url(bytes)), bytes)
        XCTAssertFalse(ProofFormat.base64url(bytes).contains("="))
        let nonce = ProofFormat.randomNonce()
        XCTAssertEqual(nonce.count, 22)
        XCTAssertEqual(ProofFormat.base64urlDecode(nonce)?.count, 16)
        XCTAssertNotEqual(nonce, ProofFormat.randomNonce())
    }

    // MARK: Key policy and storage (ADR-0014 §1)

    func testKeyAccessControlPolicy() throws {
        XCTAssertEqual(ProofKeyPolicy.accessibility as String, kSecAttrAccessibleWhenUnlockedThisDeviceOnly as String)
        XCTAssertEqual(ProofKeyPolicy.flags(.unlock), [.privateKeyUsage])
        XCTAssertEqual(ProofKeyPolicy.flags(.presence), [.privateKeyUsage, .userPresence])
        XCTAssertNoThrow(try ProofKeyPolicy.accessControl(.unlock))
        XCTAssertNoThrow(try ProofKeyPolicy.accessControl(.presence))
        let first = ProofKeyPolicy.freshPresenceContext()
        let second = ProofKeyPolicy.freshPresenceContext()
        XCTAssertFalse(first === second)
        XCTAssertEqual(first.touchIDAuthenticationAllowableReuseDuration, 0)
    }

    func testProofKeyBlobsAreStoredThisDeviceOnlyWhileUnlocked() throws {
        let store = KeychainProofKeyStore(service: "io.github.dlroqa.aura.tests.proof-keys", account: UUID().uuidString)
        defer { try? store.delete() }
        let stored = StoredProofKeys(
            unlockBlob: Data([1, 2, 3]), presenceBlob: Data([4, 5]), unlockKeyId: String(repeating: "a", count: 32),
            presenceKeyId: String(repeating: "b", count: 32), deviceId: "dev1", enrolledAt: Date(timeIntervalSince1970: 1)
        )
        try store.save(stored)
        XCTAssertEqual(try store.load(), stored)
        XCTAssertEqual(try store.storedAccessibility(), kSecAttrAccessibleWhenUnlockedThisDeviceOnly as String)
        try store.delete()
        XCTAssertNil(try store.load())
    }

    // MARK: Enrollment (ADR-0014 §2)

    func testEnrollmentPostsBothKeysWithProofOfPossessionAndStoresThemOnSuccess() async throws {
        sessionReply()
        RouteStub.on("POST /api/device/keys", .init(status: 201, body: json(["unlock_key_id": "x"])))
        let state = try await session().enroll(code: "  abcd-efgh-2345  ")
        let stored = try XCTUnwrap(keys.keys)
        XCTAssertEqual(state, .enrolled(keyId: stored.unlockKeyId))
        XCTAssertEqual(stored.deviceId, "dev1")
        let post = try XCTUnwrap(RouteStub.requests.first { $0.request.httpMethod == "POST" })
        let payload = try XCTUnwrap(JSONSerialization.jsonObject(with: post.body) as? [String: String])
        XCTAssertEqual(payload["code"], "abcd-efgh-2345")
        let unlockDER = try XCTUnwrap(Data(base64Encoded: try XCTUnwrap(payload["unlock_key"])))
        XCTAssertEqual(ProofFormat.keyId(publicKeyDER: unlockDER), stored.unlockKeyId)
        XCTAssertNotEqual(payload["unlock_key"], payload["presence_key"])
        XCTAssertEqual(proofFields(post.request)?[1], stored.unlockKeyId)
        XCTAssertEqual(proofFields(post.request)?[2], epochA)
        XCTAssertTrue(verifyProof(post, publicKey: try P256.Signing.PublicKey(derRepresentation: unlockDER)))
        XCTAssertEqual(post.request.value(forHTTPHeaderField: "Authorization"), "Bearer \(proofToken)")
    }

    func testFailedEnrollmentStoresNothing() async throws {
        sessionReply()
        RouteStub.on("POST /api/device/keys", .init(status: 403, body: json(["error": ["code": "enrollment_invalid"]])))
        do {
            _ = try await session().enroll(code: "WRONG")
            XCTFail("expected a refusal")
        } catch let error as ProofError {
            XCTAssertEqual(error, .server(code: "enrollment_invalid", status: 403))
        }
        XCTAssertNil(keys.keys)
        XCTAssertEqual(session().enrollment, .notEnrolled)
    }

    func testEnrollmentRefusedWhileLockedOrWithoutSecureEnclave() async throws {
        context = .locked
        do { _ = try await session().enroll(code: "X"); XCTFail("expected locked") } catch let error as ProofError {
            XCTAssertEqual(error, .locked)
        }
        context = .unlocked
        factory.isAvailable = false
        do { _ = try await session().enroll(code: "X"); XCTFail("expected unavailable") } catch let error as ProofError {
            XCTAssertEqual(error, .secureEnclaveUnavailable)
        }
        XCTAssertTrue(RouteStub.requests.isEmpty)
    }

    // MARK: Signed requests (ADR-0014 §3, rev. 2.1)

    func testSensitiveRequestsCarryAVerifiableK_unlockProof() async throws {
        let (unlock, _) = try enrolled()
        sessionReply()
        RouteStub.on("GET /api/conversations", .init(status: 200, body: json(["conversations": []])))
        let response = try await session().sensitive(method: "GET", path: "/api/conversations")
        XCTAssertEqual(response.status, 200)
        let get = try XCTUnwrap(RouteStub.requests.last)
        let fields = try XCTUnwrap(proofFields(get.request))
        XCTAssertEqual(fields[0], "v1")
        XCTAssertEqual(fields[1], keys.keys?.unlockKeyId)
        XCTAssertEqual(fields[5], "")
        XCTAssertTrue(verifyProof(get, publicKey: unlock.publicKey))
        XCTAssertEqual(get.request.value(forHTTPHeaderField: "Aura-Access-Context"), "unlocked")
    }

    func testStaleProofIsRetriedOnceWithTheServersNewEpoch() async throws {
        let (unlock, _) = try enrolled()
        sessionReply()
        RouteStub.on("GET /api/conversations", .init(status: 403, body: json(["error": ["code": "proof_stale"]]), headers: [ProofFormat.epochHeader: epochB]))
        RouteStub.on("GET /api/conversations", .init(status: 200, body: json(["conversations": []])))
        let response = try await session().sensitive(method: "GET", path: "/api/conversations")
        XCTAssertEqual(response.status, 200)
        let gets = RouteStub.requests.filter { $0.request.url?.path == "/api/conversations" }
        XCTAssertEqual(gets.count, 2)
        XCTAssertEqual(proofFields(gets[0].request)?[2], epochA)
        XCTAssertEqual(proofFields(gets[1].request)?[2], epochB)
        XCTAssertNotEqual(proofFields(gets[0].request)?[4], proofFields(gets[1].request)?[4])  // new nonce
        XCTAssertTrue(verifyProof(gets[1], publicKey: unlock.publicKey))
    }

    func testPrivilegedRequestUsesK_presenceOverAFreshChallengeAndANewContextEachTime() async throws {
        let (_, presence) = try enrolled()
        sessionReply()
        RouteStub.on("GET /api/auth/challenge?op=delete_all", .init(status: 200, body: json(["challenge": "Y2hhbGxlbmdlLW9uZQ"])))
        RouteStub.on("GET /api/auth/challenge?op=delete_all", .init(status: 200, body: json(["challenge": "Y2hhbGxlbmdlLXR3bw"])))
        RouteStub.on("DELETE /api/conversations", .init(status: 200, body: json(["deleted": 0])))
        let s = session()
        for expected in ["Y2hhbGxlbmdlLW9uZQ", "Y2hhbGxlbmdlLXR3bw"] {
            let response = try await s.privileged(operation: "delete_all", method: "DELETE", path: "/api/conversations")
            XCTAssertEqual(response.status, 200)
            let delete = try XCTUnwrap(RouteStub.requests.last)
            XCTAssertEqual(delete.request.httpMethod, "DELETE")
            XCTAssertEqual(proofFields(delete.request)?[1], keys.keys?.presenceKeyId)
            XCTAssertEqual(proofFields(delete.request)?[5], expected)
            XCTAssertTrue(verifyProof(delete, publicKey: presence.publicKey))
        }
        XCTAssertEqual(factory.presenceContexts.count, 2)
        XCTAssertFalse(factory.presenceContexts[0] === factory.presenceContexts[1])
        XCTAssertTrue(factory.presenceContexts.allSatisfy { $0.touchIDAuthenticationAllowableReuseDuration == 0 })
        let challengeGet = try XCTUnwrap(RouteStub.requests.first { $0.request.url?.path == "/api/auth/challenge" })
        XCTAssertEqual(proofFields(challengeGet.request)?[1], keys.keys?.unlockKeyId)
    }

    func testCancelledPresencePromptSendsNothing() async throws {
        _ = try enrolled()
        factory.refusePresence = true
        sessionReply()
        RouteStub.on("GET /api/auth/challenge?op=delete_all", .init(status: 200, body: json(["challenge": "Y2hhbGxlbmdlLW9uZQ"])))
        do {
            _ = try await session().privileged(operation: "delete_all", method: "DELETE", path: "/api/conversations")
            XCTFail("expected cancellation")
        } catch let error as ProofError {
            XCTAssertEqual(error, .presenceCancelled)
        }
        XCTAssertFalse(RouteStub.requests.contains { $0.request.httpMethod == "DELETE" })
    }

    func testUnauthorizedDeletesCredentialAndKeys() async throws {
        _ = try enrolled()
        sessionReply()
        RouteStub.on("GET /api/conversations", .init(status: 401))
        do {
            _ = try await session().sensitive(method: "GET", path: "/api/conversations")
            XCTFail("expected unauthorized")
        } catch let error as SecureRequestError {
            XCTAssertEqual(error, .unauthorized)
        }
        XCTAssertNil(credentials.credential)
        XCTAssertNil(keys.keys)
        XCTAssertEqual(revoked, 1)
    }

    func testSignedRequestsRefusedWhileLockedOrUnenrolled() async throws {
        do { _ = try await session().sensitive(method: "GET", path: "/api/conversations"); XCTFail() } catch let error as ProofError {
            XCTAssertEqual(error, .notEnrolled)
        }
        _ = try enrolled()
        context = .locked
        do { _ = try await session().sensitive(method: "GET", path: "/api/conversations"); XCTFail() } catch let error as ProofError {
            XCTAssertEqual(error, .locked)
        }
        XCTAssertTrue(RouteStub.requests.isEmpty)
    }

    func testQueriesAreRestrictedToFixedCharacters() throws {
        let origin = try ServerOrigin.parse("https://aura.example")
        XCTAssertEqual(origin.url(forAPIPath: "/api/auth/challenge", query: "op=delete_all")?.absoluteString,
                       "https://aura.example/api/auth/challenge?op=delete_all")
        XCTAssertNil(origin.url(forAPIPath: "/api/auth/challenge", query: "op=../x"))
        XCTAssertNil(origin.url(forAPIPath: "/api/auth/challenge", query: "op=a%2Fb"))
        XCTAssertNil(origin.url(forAPIPath: "/api/../x", query: ""))
    }

    func testBridgePayloadsNeverContainTokenKeysOrProofs() throws {
        let (unlock, presence) = try enrolled()
        let state = PairingJSON.state(
            .paired(PairedServer(origin: "https://aura.example", deviceId: "dev1", deviceName: "Synthetic iPhone")),
            enrollment: session().enrollment
        )
        let text = String(decoding: try JSONSerialization.data(withJSONObject: state), as: UTF8.self)
        XCTAssertFalse(text.contains(proofToken))
        XCTAssertFalse(text.contains(unlock.rawRepresentation.base64EncodedString()))
        XCTAssertFalse(text.contains(presence.rawRepresentation.base64EncodedString()))
        XCTAssertFalse(text.contains("Aura-Proof"))
        XCTAssertEqual(state["keyId"] as? String, keys.keys?.unlockKeyId)
    }

    // MARK: Lease keeping, lock and resign cancellation (ADR-0014 §4)

    func testLeaseKeeperRenewsUntilTheAppResignsActive() async throws {
        let center = NotificationCenter()
        let keeper = LeaseKeeper(center: center)
        var renewals = 0
        let renewedTwice = expectation(description: "renewed twice")
        let stopped = expectation(description: "turn stopped")
        keeper.start(interval: .milliseconds(10), renew: {
            renewals += 1
            if renewals == 2 { renewedTwice.fulfill() }
            return true
        }, onStop: { stopped.fulfill() })
        await fulfillment(of: [renewedTwice], timeout: 10)
        center.post(name: UIApplication.willResignActiveNotification, object: nil)
        await fulfillment(of: [stopped], timeout: 10)
        XCTAssertEqual(keeper.stoppedReason, UIApplication.willResignActiveNotification.rawValue)
        let afterStop = renewals
        try await Task.sleep(for: .milliseconds(50))
        XCTAssertEqual(renewals, afterStop, "no renewal after the stop")
    }

    func testLeaseKeeperStopsTheTurnWhenProtectedDataBecomesUnavailable() async {
        let center = NotificationCenter()
        let keeper = LeaseKeeper(center: center)
        let stopped = expectation(description: "turn stopped")
        keeper.start(interval: .seconds(60), renew: { true }, onStop: { stopped.fulfill() })
        center.post(name: UIApplication.protectedDataWillBecomeUnavailableNotification, object: nil)
        await fulfillment(of: [stopped], timeout: 10)
        XCTAssertEqual(keeper.stoppedReason, UIApplication.protectedDataWillBecomeUnavailableNotification.rawValue)
    }

    /// KI-038 P1: a renewal that returns (refused) after the keeper was stopped — the turn completed —
    /// must not stop anything. Awaiting the loop task makes the check deterministic.
    func testARenewalReturningAfterTheKeeperStoppedIsIgnored() async throws {
        let keeper = LeaseKeeper(center: NotificationCenter())
        var pending: CheckedContinuation<Bool, Never>?
        let inFlight = expectation(description: "renewal in flight")
        var stops = 0
        keeper.start(interval: .milliseconds(10), renew: {
            await withCheckedContinuation { continuation in
                pending = continuation
                inFlight.fulfill()
            }
        }, onStop: { stops += 1 })
        await fulfillment(of: [inFlight], timeout: 10)
        let loop = try XCTUnwrap(keeper.task)
        keeper.stop(reason: nil)  // the turn completed while the renewal was in flight
        pending?.resume(returning: false)  // the renewal then fails (cancelled, or 404 for a released turn)
        await loop.value
        XCTAssertEqual(stops, 0, "a stale renewal stopped the turn")
        XCTAssertNil(keeper.stoppedReason)
    }

    func testLeaseKeeperStopsWhenARenewalIsRefused() async {
        let keeper = LeaseKeeper(center: NotificationCenter())
        let stopped = expectation(description: "turn stopped")
        keeper.start(interval: .milliseconds(10), renew: { false }, onStop: { stopped.fulfill() })
        await fulfillment(of: [stopped], timeout: 10)
        XCTAssertEqual(keeper.stoppedReason, "renewal refused")
    }
}
