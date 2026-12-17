import CryptoKit
import XCTest
@testable import App

// M1A native streaming bridge (ADR-0012 §4, ADR-0014 §4–§6, ADR-0016). M1 acceptance A-6 and A-11
// (native part). Streams come from `StreamStub` (synthetic URLProtocol responses, no network); proof
// keys are software P-256 stand-ins. Not evidence of device networking, Tailscale buffering or lock
// behaviour (M1-1, M1-6, M1-9 on the owner's iPhone).

/// Per-route replies delivered in chunks; a reply can redirect or stay open until `releaseAll()`.
final class StreamStub: URLProtocol {
    struct Reply {
        var status: Int = 200
        var chunks: [Data] = []
        var headers: [String: String] = [:]
        var redirectTo: String?
        var holdOpen = false
    }

    nonisolated(unsafe) static var replies: [String: [Reply]] = [:]
    nonisolated(unsafe) static var recorded: [(request: URLRequest, body: Data)] = []
    nonisolated(unsafe) static var open: [StreamStub] = []
    private static let lock = NSLock()

    static func reset() {
        lock.lock(); defer { lock.unlock() }
        replies = [:]
        recorded = []
        open = []
    }

    static func on(_ route: String, _ reply: Reply) {
        lock.lock(); defer { lock.unlock() }
        replies[route, default: []].append(reply)
    }

    static var requests: [(request: URLRequest, body: Data)] {
        lock.lock(); defer { lock.unlock() }
        return recorded
    }

    static func releaseAll() {
        lock.lock()
        let streams = open
        open = []
        lock.unlock()
        for stream in streams { stream.client?.urlProtocolDidFinishLoading(stream) }
    }

    /// Open (held) streams for one route, oldest first (KI-038: delayed close, late renewal replies).
    static func held(_ route: String) -> [StreamStub] {
        lock.lock(); defer { lock.unlock() }
        return open.filter { $0.route == route }
    }

    private var route = ""
    private var stopped = false

    /// Delivers more chunks on a held stream (no-op once URLSession stopped it).
    func push(_ chunks: [Data]) {
        Self.lock.lock()
        let live = !stopped
        Self.lock.unlock()
        guard live else { return }
        for chunk in chunks { client?.urlProtocol(self, didLoad: chunk) }
    }

    /// Ends one held stream now (no-op once URLSession stopped it).
    func finish() {
        Self.lock.lock()
        Self.open.removeAll { $0 === self }
        let live = !stopped
        Self.lock.unlock()
        if live { client?.urlProtocolDidFinishLoading(self) }
    }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let body = RouteStub.readBody(request)
        var route = "\(request.httpMethod ?? "GET") \(request.url?.path ?? "")"
        if let query = request.url?.query { route += "?\(query)" }
        Self.lock.lock()
        self.route = route
        Self.recorded.append((request, body))
        var reply = Reply(status: 404)
        if var queue = Self.replies[route], let first = queue.first {
            reply = first
            if queue.count > 1 { queue.removeFirst(); Self.replies[route] = queue }
        }
        if reply.holdOpen { Self.open.append(self) }
        Self.lock.unlock()
        var headers = reply.headers
        if let target = reply.redirectTo { headers["Location"] = target }
        let response = HTTPURLResponse(url: request.url!, statusCode: reply.redirectTo == nil ? reply.status : 302, httpVersion: "HTTP/1.1", headerFields: headers)!
        if let target = reply.redirectTo, let url = URL(string: target) {
            client?.urlProtocol(self, wasRedirectedTo: URLRequest(url: url), redirectResponse: response)
        }
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        for chunk in reply.chunks { client?.urlProtocol(self, didLoad: chunk) }
        if !reply.holdOpen { client?.urlProtocolDidFinishLoading(self) }
    }

    override func stopLoading() {
        Self.lock.lock()
        stopped = true
        Self.lock.unlock()
    }
}

private let streamToken = String(repeating: "S", count: 21) + "y-_" + String(repeating: "t", count: 19)
private let streamEpoch = "ZXBvY2gtc3RyZWFtLXRzdA"  // 16 bytes, base64url: 22 characters

private func sse(_ name: String, _ object: [String: Any]) -> Data {
    let json = String(decoding: try! JSONSerialization.data(withJSONObject: object, options: [.sortedKeys]), as: UTF8.self)
    return Data("event: \(name)\ndata: \(json)\n\n".utf8)
}

/// What the real server sends with a turn stream (`conversation_api.py`). Without a Content-Type,
/// URLSession may hold back the first bytes for MIME sniffing (iOS run 49588569606).
private let sseHeaders = ["Content-Type": "text/event-stream", "Cache-Control": "no-store"]

private func body(_ object: Any) -> Data { try! JSONSerialization.data(withJSONObject: object) }

@MainActor
final class RecordingConfirmer: ConfirmationPresenting {
    var asked: [String] = []
    var answer = true
    func confirm(name: String, description: String, arguments: String) async -> Bool {
        asked.append(arguments)
        return answer
    }
}

@MainActor
final class ConversationStreamTests: XCTestCase {
    private var credentials: InMemoryCredentialStore!
    private var keys: InMemoryProofKeyStore!
    private var events: [[String: Any]] = []
    private var confirmer: RecordingConfirmer!
    private var center: NotificationCenter!
    private var current: ConversationService?

    override func setUp() async throws {
        StreamStub.reset()
        events = []
        credentials = InMemoryCredentialStore()
        credentials.credential = StoredCredential(
            origin: try ServerOrigin.parse("https://aura.example"), token: streamToken, deviceId: "dev1",
            deviceName: "Synthetic iPhone", pairedAt: Date(timeIntervalSince1970: 1_797_000_000)
        )
        let unlock = P256.Signing.PrivateKey()
        let presence = P256.Signing.PrivateKey()
        keys = InMemoryProofKeyStore()
        keys.keys = StoredProofKeys(
            unlockBlob: unlock.rawRepresentation, presenceBlob: presence.rawRepresentation,
            unlockKeyId: ProofFormat.keyId(publicKeyDER: unlock.publicKey.derRepresentation),
            presenceKeyId: ProofFormat.keyId(publicKeyDER: presence.publicKey.derRepresentation),
            deviceId: "dev1", enrolledAt: Date()
        )
        confirmer = RecordingConfirmer()
        center = NotificationCenter()
        StreamStub.on("GET /api/session", .init(chunks: [body(["device_id": "dev1"])], headers: [ProofFormat.epochHeader: streamEpoch]))
    }

    override func tearDown() async throws {
        StreamStub.releaseAll()
    }

    private func service(tools: NativeToolRegistry = .production) -> ConversationService {
        let client = SecureServerClient(protocolClasses: [StreamStub.self])
        let proofs = ProofSession(
            credentials: credentials, keys: keys, factory: SoftwareKeyFactory(), client: client,
            accessContext: { .unlocked }
        )
        let service = ConversationService(
            proofs: proofs, streaming: client, tools: tools, confirmer: confirmer, leaseCenter: center
        )
        service.onEvent = { [unowned self] event in self.events.append(event) }
        // Kept for the whole test, as the app keeps `ConversationService.shared`: the stream reader holds
        // the service weakly, so an unretained service stops reading at once (iOS run 49596112326).
        current = service
        return service
    }

    private func types() -> [String] { events.compactMap { $0["type"] as? String } }

    private func waitFor(_ description: String, _ condition: @escaping @MainActor () -> Bool) async {
        // Polls a condition with a generous bound (not a product timing assertion; see KI-031).
        for _ in 0..<1000 {
            if condition() { return }
            try? await Task.sleep(for: .milliseconds(10))
        }
        XCTFail("timed out waiting for \(description)")
    }

    // MARK: SSE parser

    func testParserHandlesSplitChunksMultibyteUTF8CommentsAndCRLF() throws {
        let stream = Data("event: delta\r\ndata: {\"text\":\"ünïcode ✓ 🙂\"}\r\n\r\n: hb\n\nevent: turn.completed\ndata: {}\n\n".utf8)
        var parser = SSEParser()
        var parsed: [SSEEvent] = []
        for byte in stream {  // one byte at a time: every multi-byte character is split
            if let event = try parser.feed(byte) { parsed.append(event) }
        }
        XCTAssertEqual(parsed, [
            SSEEvent(name: "delta", data: "{\"text\":\"ünïcode ✓ 🙂\"}"),
            SSEEvent(name: ":", data: "hb"),
            SSEEvent(name: "turn.completed", data: "{}"),
        ])
        var chunked = SSEParser()
        let mid = stream.count / 2 + 1
        let first = try chunked.feed(stream.prefix(mid))
        let second = try chunked.feed(stream.suffix(from: mid))
        XCTAssertEqual(first + second, parsed)
    }

    func testParserJoinsDataLinesAndRefusesOversizedEvents() throws {
        var parser = SSEParser()
        XCTAssertEqual(try parser.feed(Data("data: a\ndata: b\n\n".utf8)), [SSEEvent(name: "message", data: "a\nb")])
        var big = SSEParser()
        XCTAssertThrowsError(try big.feed(Data(repeating: 0x61, count: SSEParser.maxEventBytes + 1)))
    }

    // MARK: Streaming (A-6)

    func testStreamedEventsReachTheWebViewAsDisplayDataOnly() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "lease_expires_in": 19.5, "renew_interval": 5.0]),
            Data(": hb\n\n".utf8),
            sse("delta", ["text": "Synthetic "]),
            sse("delta", ["text": "reply."]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 12]),
        ], headers: ["Content-Type": "text/event-stream"]))
        let s = service()
        try await s.send(conversationId: "c1", text: "synthetic hello")
        await waitFor("completion") { self.types().last == "turn.completed" }
        // KI-037 (iOS run 49682291573): `turn.completed` is emitted from inside the stream reader, and
        // the native streaming state is cleared only after the byte stream itself ends (`read` →
        // `finish`), so the two are separate asynchronous steps. Wait, within the same bound, for that
        // cleanup. The reader emits `stream.interrupted` before it clears the state and `stopStream`
        // emits nothing once it is cleared, so the exact sequence asserted next also shows that no
        // terminal or interruption event followed the completion.
        await waitFor("stream cleanup after completion") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "delta", "turn.completed"])
        XCTAssertEqual(events.compactMap { $0["text"] as? String }.joined(), "Synthetic reply.")
        let start = try XCTUnwrap(StreamStub.requests.first { $0.request.url?.path == "/api/conversations/c1/turns" })
        XCTAssertNotNil(start.request.value(forHTTPHeaderField: ProofFormat.header))
        XCTAssertEqual(try JSONSerialization.jsonObject(with: start.body) as? [String: String], ["text": "synthetic hello"])
        let everything = String(decoding: try JSONSerialization.data(withJSONObject: events), as: UTF8.self)
        XCTAssertFalse(everything.contains(streamToken))
        XCTAssertFalse(everything.contains("v1;"))  // no proof header material
        XCTAssertFalse(s.isStreaming("c1"))
    }

    func testRedirectIsRefusedOnTheStreamingTask() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(redirectTo: "https://elsewhere.example/steal"))
        do {
            try await service().send(conversationId: "c1", text: "x")
            XCTFail("expected the redirect to be refused")
        } catch let error as SecureRequestError {
            XCTAssertEqual(error, .redirectRefused(302))
        }
        XCTAssertFalse(StreamStub.requests.contains { $0.request.url?.host == "elsewhere.example" })
    }

    func testServerRefusalsAreReportedAndStaleProofsRetriedOnce() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(status: 403, chunks: [body(["error": ["code": "proof_stale"]])],
                                                                 headers: [ProofFormat.epochHeader: "ZXBvY2gtc3RyZWFtLW5ldw"]))
        StreamStub.on("POST /api/conversations/c1/turns", .init(status: 409, chunks: [body(["error": ["code": "turn_in_progress"]])]))
        do {
            try await service().send(conversationId: "c1", text: "x")
            XCTFail("expected 409")
        } catch let error as ConversationError {
            XCTAssertEqual(error, .server(code: "turn_in_progress", status: 409))
        }
        let starts = StreamStub.requests.filter { $0.request.url?.path == "/api/conversations/c1/turns" }
        XCTAssertEqual(starts.count, 2)
        XCTAssertEqual(starts[1].request.value(forHTTPHeaderField: ProofFormat.header)?.components(separatedBy: ";")[2],
                       "ZXBvY2gtc3RyZWFtLW5ldw")
    }

    func testStreamEndingWithoutTerminalEventIsInterrupted() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders))
        try await service().send(conversationId: "c1", text: "x")
        await waitFor("interruption") { self.types().last == "stream.interrupted" }
        XCTAssertEqual(types(), ["turn.started", "delta", "stream.interrupted"])
    }

    func testLeaseIsRenewedWhileStreamingAndLockStopsTheTurn() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/lease", .init(chunks: [body(["lease_expires_in": 19.0])]))
        let s = service()
        try await s.send(conversationId: "c1", text: "x")
        await waitFor("two renewals") {
            StreamStub.requests.filter { $0.request.url?.path == "/api/conversations/c1/turns/t1/lease" }.count >= 2
        }
        let renewal = try XCTUnwrap(StreamStub.requests.last { $0.request.url?.path.hasSuffix("/lease") == true })
        XCTAssertNotNil(renewal.request.value(forHTTPHeaderField: ProofFormat.header))
        center.post(name: UIApplication.protectedDataWillBecomeUnavailableNotification, object: nil)
        await waitFor("locked notice") { self.types().last == "locked" }
        XCTAssertFalse(s.isStreaming("c1"))
        let renewals = StreamStub.requests.filter { $0.request.url?.path.hasSuffix("/lease") == true }.count
        try await Task.sleep(for: .milliseconds(100))
        XCTAssertEqual(StreamStub.requests.filter { $0.request.url?.path.hasSuffix("/lease") == true }.count, renewals)
    }

    func testCancelPostsToTheServer() async throws {
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/cancel", .init(status: 202, chunks: [body(["cancelled": true])]))
        let s = service()
        try await s.send(conversationId: "c1", text: "x")
        await waitFor("turn started") { self.types().contains("turn.started") }
        await s.cancel("c1")
        XCTAssertTrue(StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t1/cancel" })
    }

    // MARK: KI-038 — stream-specific lifecycle after the terminal event (synthetic StreamStub streams)

    private let turnsRoute = "POST /api/conversations/c1/turns"

    private func starts() -> [(request: URLRequest, body: Data)] {
        StreamStub.requests.filter { $0.request.url?.path == "/api/conversations/c1/turns" }
    }

    /// P2 + delayed close: the WebView is ready to send as soon as `turn.completed` arrives
    /// (`conversation.ts`), so the native layer must be too, even while the network stream stays open.
    func testASecondMessageCanBeSentAsSoonAsTheFirstReplyCompletes() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "first"]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders, holdOpen: true))  // the server's close has not arrived yet
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("delta", ["text": "second"]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("first reply completed") { self.types().last == "turn.completed" }
        XCTAssertFalse(s.isStreaming("c1"), "native layer still busy after turn.completed (KI-038 P2)")
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().filter { $0 == "turn.completed" }.count == 2 }
        await waitFor("stream cleanup after the second reply") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed", "turn.started", "delta", "turn.completed"])
        XCTAssertEqual(events.compactMap { $0["text"] as? String }, ["first", "second"])
        let requests = starts()
        XCTAssertEqual(requests.count, 2)
        XCTAssertEqual(try requests.map { try JSONSerialization.jsonObject(with: $0.body) as? [String: String] },
                       [["text": "one"], ["text": "two"]])
        for request in requests { XCTAssertNotNil(request.request.value(forHTTPHeaderField: ProofFormat.header)) }
    }

    /// Genuine turn-in-progress protection stays, and reaches the WebView as `turn_in_progress`.
    func testASecondMessageWhileAReplyIsStreamingIsRefused() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("turn started") { self.types().contains("turn.started") }
        do {
            try await s.send(conversationId: "c1", text: "two")
            XCTFail("expected the second message to be refused while the reply streams")
        } catch let error as ConversationError {
            XCTAssertEqual(error, .streamAlreadyActive)
            XCTAssertEqual(AuraConversationPlugin.errorCode(error).1, "turn_in_progress")
        }
        XCTAssertTrue(s.isStreaming("c1"))
        XCTAssertEqual(starts().count, 1)
        XCTAssertEqual(types(), ["turn.started"])
    }

    /// P3: Stop after the reply completed sends nothing and does not mark the reply stopped.
    func testStopAfterTheReplyCompletedChangesNothing() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "done"]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/cancel", .init(status: 404, chunks: [body(["error": ["code": "not_found"]])]))
        let s = service()
        try await s.send(conversationId: "c1", text: "x")
        await waitFor("reply completed") { self.types().last == "turn.completed" }
        await s.cancel("c1")
        await s.cancel("c1")  // repeated: still nothing
        XCTAssertFalse(StreamStub.requests.contains { $0.request.url?.path.hasSuffix("/cancel") == true })
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed"])
        XCTAssertFalse(s.isStreaming("c1"))
    }

    /// P1 + P4: a lease renewal still in flight when the reply completes returns after the next turn
    /// started. It must neither show `locked` for the completed reply nor stop the newer turn.
    func testALateRenewalNeitherLocksTheCompletedReplyNorStopsTheNextTurn() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
        ], headers: sseHeaders, holdOpen: true))
        // The renewal is answered only when the test says so: 404, as for a turn the server released.
        StreamStub.on("POST /api/conversations/c1/turns/t1/lease", .init(status: 404, chunks: [body(["error": ["code": "not_found"]])],
                                                                        holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("renewal in flight") {
            StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t1/lease" }
        }
        let renewalLoop = try XCTUnwrap(s.leaseKeeper(for: "c1")?.task)
        let first = try XCTUnwrap(StreamStub.held(turnsRoute).first)
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])
        await waitFor("first reply completed") { self.types().last == "turn.completed" }
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second turn started") { self.types().filter { $0 == "turn.started" }.count == 2 }
        for renewal in StreamStub.held("POST /api/conversations/c1/turns/t1/lease") { renewal.finish() }
        await renewalLoop.value  // the earlier keeper has made its decision
        XCTAssertEqual(types(), ["turn.started", "turn.completed", "turn.started"])
        XCTAssertTrue(s.isStreaming("c1"), "a stale renewal stopped the newer turn (KI-038 P1/P4)")
        XCTAssertFalse(StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t2/cancel" })
    }

    /// Lock, then a new turn; the locked stream's late close must not touch the new turn (P4 guard).
    func testAfterALockANewTurnRunsAndTheOldStreamCannotEndIt() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("first turn started") { self.types().contains("turn.started") }
        center.post(name: UIApplication.protectedDataWillBecomeUnavailableNotification, object: nil)  // genuine lock
        await waitFor("locked notice") { self.types().last == "locked" }
        XCTAssertFalse(s.isStreaming("c1"))
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second turn started") { self.types().filter { $0 == "turn.started" }.count == 2 }
        let streams = StreamStub.held(turnsRoute)
        XCTAssertEqual(streams.count, 2)
        streams.first?.finish()  // the locked stream finally closes
        let second = try XCTUnwrap(streams.last)
        second.push([sse("delta", ["text": "still mine"]), sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "locked", "turn.started", "delta", "turn.completed"])
        XCTAssertEqual(events.compactMap { $0["text"] as? String }, ["still mine"])
    }

    /// Exactly one terminal outcome reaches the WebView, and cleanup happens once.
    func testOnlyTheFirstTerminalEventIsHandled() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "once"]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 6]),
            sse("turn.failed", ["error": ["code": "cancelled", "message": "late", "retryable": false]]),
        ], headers: sseHeaders))
        let s = service()
        try await s.send(conversationId: "c1", text: "x")
        await waitFor("reply completed") { self.types().contains("turn.completed") }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed"])
        await s.cancel("c1")  // cleanup already done: nothing more
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed"])
    }

    /// P2 after a failure: a reply that ended with `turn.failed` frees the conversation at once too.
    func testANewMessageCanFollowAFailedReplyAtOnce() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "partial"]),
            sse("turn.failed", ["error": ["code": "provider_unavailable", "message": "synthetic", "retryable": true]]),
        ], headers: sseHeaders, holdOpen: true))  // the server's close has not arrived yet
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("failed reply") { self.types().last == "turn.failed" }
        XCTAssertFalse(s.isStreaming("c1"), "native layer still busy after turn.failed (KI-038 P2)")
        try await s.send(conversationId: "c1", text: "retry")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.failed", "turn.started", "turn.completed"])
        XCTAssertEqual(starts().count, 2)
    }

    /// Cancel accepted by the server (202): the turn ends with the server's `turn.failed cancelled`,
    /// with no extra local notice, and the next message can be sent at once.
    func testANewTurnCanFollowAServerConfirmedCancel() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/cancel", .init(status: 202, chunks: [body(["cancelled": true])]))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("turn started") { self.types().contains("turn.started") }
        await s.cancel("c1")
        XCTAssertTrue(StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t1/cancel" })
        XCTAssertEqual(types(), ["turn.started"])  // 202: the server ends the turn; no local notice
        XCTAssertTrue(s.isStreaming("c1"))
        let first = try XCTUnwrap(StreamStub.held(turnsRoute).first)
        first.push([sse("turn.failed", ["error": ["code": "cancelled", "message": "", "retryable": false]])])
        await waitFor("server-confirmed cancel") { self.types().last == "turn.failed" }
        XCTAssertFalse(s.isStreaming("c1"), "native layer still busy after the cancelled turn ended (KI-038 P2)")
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "turn.failed", "turn.started", "turn.completed"])
    }

    /// Cancel the server could not confirm (here 409): the stream is closed locally with one
    /// `cancelled` notice, and a new turn then runs undisturbed by the old stream's late close (guard).
    func testAfterAnUnconfirmedCancelANewTurnRuns() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/cancel", .init(status: 409, chunks: [body(["error": ["code": "turn_in_progress"]])]))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("turn started") { self.types().contains("turn.started") }
        await s.cancel("c1")
        XCTAssertEqual(types(), ["turn.started", "cancelled"])
        XCTAssertFalse(s.isStreaming("c1"))
        try await s.send(conversationId: "c1", text: "two")
        StreamStub.held(turnsRoute).first?.finish()  // the cancelled stream's late close
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "cancelled", "turn.started", "turn.completed"])
    }

    /// A genuine renewal refusal still stops the turn and tells the WebView (ADR-0014 §4).
    func testARefusedRenewalStillStopsTheTurn() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on("POST /api/conversations/c1/turns/t1/lease", .init(status: 409, chunks: [body(["error": ["code": "lease_expired"]])]))
        let s = service()
        try await s.send(conversationId: "c1", text: "x")
        await waitFor("locked notice") { self.types().last == "locked" }
        XCTAssertFalse(s.isStreaming("c1"))
        XCTAssertEqual(types(), ["turn.started", "locked"])
    }

    // MARK: KI-043 — renewal answered `turn_ended` before the terminal event (PROPOSED contract)

    private let leasePath = "/api/conversations/c1/turns/t1/lease"
    private let leaseRoute = "POST /api/conversations/c1/turns/t1/lease"

    private func leaseCount() -> Int { StreamStub.requests.filter { $0.request.url?.path == leasePath }.count }

    private func heldLease(status: Int, code: String) -> StreamStub.Reply {
        .init(status: status, chunks: [body(["error": ["code": code]])], holdOpen: true)
    }

    /// Sends "one" (turn t1, held stream, renew_interval 0.02 s) and returns once the first renewal is
    /// held in flight and the WebView has seen exactly `prefix`. Register every turn reply BEFORE
    /// calling: `StreamStub` keeps a route's last reply, so a reply added later would never be reached.
    private func beginTurnWithHeldRenewal(
        _ s: ConversationService, prefix: [String]
    ) async throws -> (stream: StreamStub, renewalLoop: Task<Void, Never>) {
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("first renewal in flight") { self.leaseCount() == 1 }
        await waitFor("events before the renewal answer") { self.types() == prefix }
        let renewalLoop = try XCTUnwrap(s.leaseKeeper(for: "c1")?.task)
        let stream = try XCTUnwrap(StreamStub.held(turnsRoute).first)
        return (stream, renewalLoop)
    }

    /// Answers the held renewal(s) and waits until the keeper has acted on the answer: its loop ends
    /// on a refusal (today) and, under the proposed contract, also on `turn_ended` ("stop renewing").
    private func answerHeldRenewal(_ renewalLoop: Task<Void, Never>) async {
        for renewal in StreamStub.held(leaseRoute) { renewal.finish() }
        await renewalLoop.value
    }

    /// T1. The server released the turn (harness/turns.py `_release` before the terminal is queued)
    /// and answered the renewal `turn_ended`; `turn.completed` arrives afterwards and must still reach
    /// the WebView, with no `locked` notice, no further renewals, and the next message allowed.
    func testATurnEndedRenewalBeforeTheCompletionStillDeliversTheReply() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "complete reply"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("delta", ["text": "next"]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        StreamStub.on(leaseRoute, heldLease(status: 409, code: "turn_ended"))
        let s = service()
        let (first, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await answerHeldRenewal(renewalLoop)
        XCTAssertEqual(types(), ["turn.started", "delta"], "turn_ended was treated as a refusal (KI-043)")
        XCTAssertTrue(s.isStreaming("c1"), "turn_ended stopped the stream before its terminal event (KI-043)")
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])
        await waitFor("reply completed") { self.types().last == "turn.completed" }
        XCTAssertFalse(s.isStreaming("c1"))
        XCTAssertEqual(leaseCount(), 1, "renewals continued after turn_ended")
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().filter { $0 == "turn.completed" }.count == 2 }
        await waitFor("stream cleanup after the second reply") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed", "turn.started", "delta", "turn.completed"])
        XCTAssertEqual(events.compactMap { $0["text"] as? String }, ["complete reply", "next"])
        XCTAssertEqual(starts().count, 2)
        XCTAssertEqual(leaseCount(), 1)
    }

    /// T2. Same race after a server-confirmed cancel (202): the server's `turn.failed cancelled` must
    /// still reach the WebView (no `locked`, no local `cancelled`), and the next message is allowed.
    func testATurnEndedRenewalAfterAConfirmedCancelStillDeliversTheCancelledOutcome() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        StreamStub.on(leaseRoute, heldLease(status: 409, code: "turn_ended"))
        StreamStub.on("POST /api/conversations/c1/turns/t1/cancel", .init(status: 202, chunks: [body(["cancelled": true])]))
        let s = service()
        let (first, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await s.cancel("c1")
        XCTAssertTrue(StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t1/cancel" })
        XCTAssertEqual(types(), ["turn.started", "delta"])  // 202: the server ends the turn (existing behaviour)
        XCTAssertTrue(s.isStreaming("c1"))
        await answerHeldRenewal(renewalLoop)
        XCTAssertEqual(types(), ["turn.started", "delta"], "turn_ended after a confirmed cancel was treated as a refusal")
        XCTAssertTrue(s.isStreaming("c1"), "turn_ended stopped the stream before the server's cancelled outcome")
        first.push([sse("turn.failed", ["error": ["code": "cancelled", "message": "", "retryable": false]])])
        await waitFor("server-confirmed cancel") { self.types().last == "turn.failed" }
        XCTAssertFalse(s.isStreaming("c1"))
        XCTAssertEqual(leaseCount(), 1, "renewals continued after turn_ended")
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.failed", "turn.started", "turn.completed"])
        let failed = try XCTUnwrap(events.first { $0["type"] as? String == "turn.failed" }?["error"] as? [String: Any])
        XCTAssertEqual(failed["code"] as? String, "cancelled")
    }

    /// Guard for T3/T4: a held renewal answered `status`/`code` while the reply streams stops the
    /// turn with exactly one `locked` notice and ends the renewals.
    private func assertHeldRenewalAnswerStopsTheTurn(
        status: Int, code: String, file: StaticString = #filePath, line: UInt = #line
    ) async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(leaseRoute, heldLease(status: status, code: code))
        let s = service()
        let (_, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await answerHeldRenewal(renewalLoop)
        XCTAssertEqual(types(), ["turn.started", "delta", "locked"], "\(status) \(code) did not stop the turn", file: file, line: line)
        XCTAssertFalse(s.isStreaming("c1"), file: file, line: line)
        XCTAssertEqual(leaseCount(), 1, file: file, line: line)
    }

    /// T3. 404 not_found while streaming stays a refusal: without the unambiguous `turn_ended`
    /// contract, a 404 can mean an unknown, mismatched or other-device turn (conversation_api.py
    /// renew_lease). The stopped stream's late terminal never reaches the WebView; a new turn runs.
    func testANotFoundRenewalWhileStreamingStillStopsTheTurn() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        StreamStub.on(leaseRoute, heldLease(status: 404, code: "not_found"))
        let s = service()
        let (first, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await answerHeldRenewal(renewalLoop)
        XCTAssertEqual(types(), ["turn.started", "delta", "locked"])
        XCTAssertFalse(s.isStreaming("c1"))
        // The stopped reader never emits again (`owns` guard), whatever arrives on its stream.
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "locked", "turn.started", "turn.completed"])
        XCTAssertEqual(leaseCount(), 1)
    }

    /// T3b. The contract is status AND code: `turn_ended` under any status other than 409 is a refusal.
    func testATurnEndedCodeWithoutStatus409IsStillARefusal() async throws {
        try await assertHeldRenewalAnswerStopsTheTurn(status: 404, code: "turn_ended")
    }

    /// T4a. 401 (bad or revoked token, auth.py) stops the turn; the existing revocation path also
    /// deletes the stored credential (ProofSession.handleUnauthorized).
    func testAnUnauthorizedRenewalStopsTheTurn() async throws {
        try await assertHeldRenewalAnswerStopsTheTurn(status: 401, code: "unauthorized")
        XCTAssertNil(credentials.credential)
    }

    /// T4b. 403 locked (auth.py `_forbidden`, before the handler) stops the turn.
    func testALockedRenewalStopsTheTurn() async throws {
        try await assertHeldRenewalAnswerStopsTheTurn(status: 403, code: "locked")
    }

    /// T5. After a `turn_ended` answer, a lock (or resign-active) before the terminal event still
    /// stops the stream with exactly one `locked` notice: the observers must outlive the renewals.
    private func assertNotificationAfterTurnEndedStopsTheTurn(
        _ name: Notification.Name, file: StaticString = #filePath, line: UInt = #line
    ) async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        StreamStub.on(leaseRoute, heldLease(status: 409, code: "turn_ended"))
        let s = service()
        let (first, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await answerHeldRenewal(renewalLoop)
        center.post(name: name, object: nil)
        await waitFor("locked notice") { self.types().last == "locked" }
        XCTAssertEqual(types(), ["turn.started", "delta", "locked"], file: file, line: line)
        XCTAssertFalse(s.isStreaming("c1"), file: file, line: line)
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])  // never delivered
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "locked", "turn.started", "turn.completed"], file: file, line: line)
        XCTAssertEqual(leaseCount(), 1, file: file, line: line)
    }

    func testALockAfterATurnEndedRenewalStillStopsTheTurn() async throws {
        try await assertNotificationAfterTurnEndedStopsTheTurn(UIApplication.protectedDataWillBecomeUnavailableNotification)
    }

    func testResigningActiveAfterATurnEndedRenewalStillStopsTheTurn() async throws {
        try await assertNotificationAfterTurnEndedStopsTheTurn(UIApplication.willResignActiveNotification)
    }

    /// T6. After a `turn_ended` answer the stream closes without a terminal event: the WebView gets
    /// `stream.interrupted` (reload, offer a retry), not `locked`, and the conversation is free.
    func testAStreamEndingWithoutTerminalAfterATurnEndedRenewalIsInterrupted() async throws {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 0.02]),
            sse("delta", ["text": "partial"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(leaseRoute, heldLease(status: 409, code: "turn_ended"))
        let s = service()
        let (first, renewalLoop) = try await beginTurnWithHeldRenewal(s, prefix: ["turn.started", "delta"])
        await answerHeldRenewal(renewalLoop)
        XCTAssertEqual(types(), ["turn.started", "delta"], "turn_ended was treated as a refusal (KI-043)")
        first.finish()
        await waitFor("interruption") { self.types().last == "stream.interrupted" }
        XCTAssertEqual(types(), ["turn.started", "delta", "stream.interrupted"])
        XCTAssertFalse(s.isStreaming("c1"))
        XCTAssertEqual(leaseCount(), 1)
    }

    // MARK: R-2 item D — Stop after the server committed the turn's terminal outcome

    private let cancelRoute = "POST /api/conversations/c1/turns/t1/cancel"

    /// Sends "one" (turn t1, held stream after one delta) and taps Stop with the cancel route answering
    /// `status`/`code`; returns the held stream.
    private func stopAfterDelta(status: Int, code: String) async throws -> (ConversationService, StreamStub) {
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("delta", ["text": "complete reply"]),
        ], headers: sseHeaders, holdOpen: true))
        StreamStub.on(turnsRoute, .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t2", "renew_interval": 5.0]),
            sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5]),
        ], headers: sseHeaders))
        StreamStub.on(cancelRoute, .init(status: status, chunks: [body(["error": ["code": code]])]))
        let s = service()
        try await s.send(conversationId: "c1", text: "one")
        await waitFor("delta") { self.types() == ["turn.started", "delta"] }
        await s.cancel("c1")
        XCTAssertTrue(StreamStub.requests.contains { $0.request.url?.path == "/api/conversations/c1/turns/t1/cancel" })
        return (s, try XCTUnwrap(StreamStub.held(turnsRoute).first))
    }

    /// REGRESSION (item D): Stop answered 409 `turn_ended` (the server already committed the reply)
    /// keeps reading; the authoritative `turn.completed` reaches the WebView, no local `cancelled`.
    func testAStopAnsweredTurnEndedStillDeliversTheCompletedReply() async throws {
        let (s, first) = try await stopAfterDelta(status: 409, code: "turn_ended")
        XCTAssertEqual(types(), ["turn.started", "delta"], "turn_ended on Stop replaced the reply with a local cancelled")
        XCTAssertTrue(s.isStreaming("c1"))
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])
        await waitFor("reply completed") { self.types().last == "turn.completed" }
        XCTAssertFalse(s.isStreaming("c1"))
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().filter { $0 == "turn.completed" }.count == 2 }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "turn.completed", "turn.started", "turn.completed"])
    }

    /// REGRESSION (item D): after a `turn_ended` Stop, a stream that then ends without a terminal event
    /// is reported as interrupted (bounded by the stream's end), never as a local `cancelled`.
    func testAStopAnsweredTurnEndedThenAStreamWithoutTerminalIsInterrupted() async throws {
        let (s, first) = try await stopAfterDelta(status: 409, code: "turn_ended")
        first.finish()  // no terminal arrives: bounded by the stream's end
        await waitFor("interruption") { self.types().last == "stream.interrupted" }
        XCTAssertEqual(types(), ["turn.started", "delta", "stream.interrupted"])
        XCTAssertFalse(s.isStreaming("c1"))
    }

    /// GUARD (item D): any other Stop answer still closes the stream with one local `cancelled`, and the
    /// stopped stream's late terminal never reaches the WebView.
    private func assertStopAnswerClosesTheStream(
        status: Int, code: String, file: StaticString = #filePath, line: UInt = #line
    ) async throws {
        let (s, first) = try await stopAfterDelta(status: status, code: code)
        XCTAssertEqual(types(), ["turn.started", "delta", "cancelled"], file: file, line: line)
        XCTAssertFalse(s.isStreaming("c1"), file: file, line: line)
        first.push([sse("turn.completed", ["finish_reason": "stop", "latency_ms": 5])])  // never delivered
        try await s.send(conversationId: "c1", text: "two")
        await waitFor("second reply completed") { self.types().last == "turn.completed" }
        await waitFor("stream cleanup") { !s.isStreaming("c1") }
        XCTAssertEqual(types(), ["turn.started", "delta", "cancelled", "turn.started", "turn.completed"], file: file, line: line)
    }

    /// 404 is never treated as completion (unknown, foreign, evicted or security-stopped turn).
    func testAStopAnsweredNotFoundStillClosesTheStream() async throws {
        try await assertStopAnswerClosesTheStream(status: 404, code: "not_found")
    }

    /// The contract is status AND code: `turn_ended` under 404 is not an end.
    func testAStopAnsweredTurnEndedWithoutStatus409StillClosesTheStream() async throws {
        try await assertStopAnswerClosesTheStream(status: 404, code: "turn_ended")
    }

    func testAStopAnsweredLeaseExpiredStillClosesTheStream() async throws {
        try await assertStopAnswerClosesTheStream(status: 409, code: "lease_expired")
    }

    func testAStopAnsweredLockedStillClosesTheStream() async throws {
        try await assertStopAnswerClosesTheStream(status: 403, code: "locked")
    }

    /// Classification tables (KI-043 renewal, item D cancel): status AND code.
    func testRenewalAndStopAnswerClassification() {
        XCTAssertEqual(LeaseRenewal.classify(status: 200, errorCode: nil), .renewed)
        XCTAssertEqual(LeaseRenewal.classify(status: 409, errorCode: "turn_ended"), .turnEnded)
        for (status, code) in [(404, "turn_ended"), (409, "lease_expired"), (404, "not_found"), (401, "unauthorized"),
                               (403, "locked"), (409, nil), (500, "turn_ended")] as [(Int, String?)] {
            XCTAssertEqual(LeaseRenewal.classify(status: status, errorCode: code), .refused, "\(status) \(code ?? "nil")")
        }
        XCTAssertTrue(ConversationService.keepsReadingAfterCancel(status: 202, errorCode: nil))
        XCTAssertTrue(ConversationService.keepsReadingAfterCancel(status: 409, errorCode: "turn_ended"))
        for (status, code) in [(404, "not_found"), (404, "turn_ended"), (409, "turn_in_progress"), (409, nil),
                               (401, "unauthorized"), (nil, nil)] as [(Int?, String?)] {
            XCTAssertFalse(ConversationService.keepsReadingAfterCancel(status: status, errorCode: code))
        }
    }

    // MARK: Native tools and confirmations (A-11 native part)

    func testFakeNativeToolRoundTripAndUnknownToolRefusal() async throws {
        var ran: [[String: Any]] = []
        let registry = NativeToolRegistry(tools: [
            "fake_native_echo": NativeTool(
                name: "fake_native_echo",
                validate: { ($0["text"] as? String)?.isEmpty == false },
                run: { arguments in ran.append(arguments); return (true, "native: \(arguments["text"] as? String ?? "")") }
            ),
        ])
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("tool.request", ["call_id": "n1", "name": "fake_native_echo", "arguments": ["text": "synthetic"]]),
            sse("tool.request", ["call_id": "n2", "name": "not_on_this_device", "arguments": [String: String]()]),
            sse("tool.request", ["call_id": "n3", "name": "fake_native_echo", "arguments": ["text": ""]]),
        ], headers: sseHeaders, holdOpen: true))
        for call in ["n1", "n2", "n3"] {
            StreamStub.on("POST /api/conversations/c1/turns/t1/tool-results/\(call)", .init(chunks: [body(["accepted": true])]))
        }
        try await service(tools: registry).send(conversationId: "c1", text: "x")
        await waitFor("three tool results") {
            StreamStub.requests.filter { $0.request.url?.path.contains("/tool-results/") == true }.count == 3
        }
        func posted(_ call: String) throws -> [String: Any] {
            let request = try XCTUnwrap(StreamStub.requests.first { $0.request.url?.path.hasSuffix("/tool-results/\(call)") == true })
            XCTAssertNotNil(request.request.value(forHTTPHeaderField: ProofFormat.header))
            return try XCTUnwrap(JSONSerialization.jsonObject(with: request.body) as? [String: Any])
        }
        XCTAssertEqual(try posted("n1")["content"] as? String, "native: synthetic")
        XCTAssertEqual(try posted("n1")["ok"] as? Bool, true)
        XCTAssertEqual(try posted("n2")["ok"] as? Bool, false)  // unknown tool: refused by the device
        XCTAssertEqual(try posted("n3")["ok"] as? Bool, false)  // device re-validation failed
        XCTAssertEqual(ran.count, 1)
        XCTAssertFalse(String(decoding: try JSONSerialization.data(withJSONObject: events), as: UTF8.self).contains("synthetic\""))
    }

    func testConfirmationApprovesOnlyArgumentsWhoseHashTheDeviceReproduces() async throws {
        let arguments: [String: Any] = ["text": "change"]
        let good = try XCTUnwrap(CanonicalJSON.sha256Hex(arguments))
        StreamStub.on("POST /api/conversations/c1/turns", .init(chunks: [
            sse("turn.started", ["conversation_id": "c1", "turn_id": "t1", "renew_interval": 5.0]),
            sse("confirmation.required", ["call_id": "ok1", "name": "fake_state_change", "description": "Synthetic change",
                                          "arguments": arguments, "arguments_sha256": good, "presence_required": false]),
            sse("confirmation.required", ["call_id": "bad1", "name": "fake_state_change", "description": "Synthetic change",
                                          "arguments": arguments, "arguments_sha256": String(repeating: "0", count: 64),
                                          "presence_required": false]),
        ], headers: sseHeaders, holdOpen: true))
        for call in ["ok1", "bad1"] {
            StreamStub.on("POST /api/conversations/c1/turns/t1/tool-results/\(call)", .init(chunks: [body(["accepted": true])]))
        }
        try await service().send(conversationId: "c1", text: "x")
        await waitFor("two answers") {
            StreamStub.requests.filter { $0.request.url?.path.contains("/tool-results/") == true }.count == 2
        }
        func answer(_ call: String) throws -> [String: Any] {
            let request = try XCTUnwrap(StreamStub.requests.first { $0.request.url?.path.hasSuffix("/tool-results/\(call)") == true })
            return try XCTUnwrap(JSONSerialization.jsonObject(with: request.body) as? [String: Any])
        }
        XCTAssertEqual(try answer("ok1")["approved"] as? Bool, true)
        XCTAssertEqual(try answer("ok1")["arguments_sha256"] as? String, good)
        XCTAssertEqual(try answer("bad1")["approved"] as? Bool, false)
        XCTAssertEqual(confirmer.asked, ["{\"text\":\"change\"}"])  // the mismatching call was never shown
    }

    func testCanonicalArgumentsMatchTheSharedVector() throws {
        var url = URL(fileURLWithPath: #filePath)
        for _ in 0..<6 { url.deleteLastPathComponent() }
        let data = try Data(contentsOf: url.appendingPathComponent("tests/vectors/tool-arguments-v1.json"))
        let document = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        let cases = try XCTUnwrap(document["cases"] as? [[String: Any]])
        XCTAssertGreaterThanOrEqual(cases.count, 5)
        for item in cases {
            let arguments = try XCTUnwrap(item["arguments"])
            XCTAssertEqual(CanonicalJSON.string(arguments), item["canonical"] as? String)
            XCTAssertEqual(CanonicalJSON.sha256Hex(arguments), item["sha256"] as? String)
        }
        XCTAssertNil(CanonicalJSON.string(["float": 1.5]))  // not reproducible exactly: never approved
    }

    // MARK: Delete all needs K_presence over a challenge (M1-10 is the device evidence)

    func testDeleteAllUsesAPresenceProof() async throws {
        StreamStub.on("GET /api/auth/challenge?op=delete_all", .init(chunks: [body(["challenge": "Y2hhbGxlbmdlLWRlbGV0ZQ"])]))
        StreamStub.on("DELETE /api/conversations", .init(chunks: [body(["deleted": 3])]))
        let deleted = try await service().deleteAll()
        XCTAssertEqual(deleted, 3)
        let delete = try XCTUnwrap(StreamStub.requests.last)
        XCTAssertEqual(delete.request.value(forHTTPHeaderField: ProofFormat.header)?.components(separatedBy: ";")[1],
                       keys.keys?.presenceKeyId)
    }

    func testIdentifiersCannotChangeTheRequestPath() async {
        do {
            _ = try await service().open("../../api/session")
            XCTFail("expected refusal")
        } catch {
            XCTAssertEqual(error as? SecureRequestError, .invalidPath)
        }
        XCTAssertFalse(ConversationService.validId("a/b"))
        XCTAssertFalse(ConversationService.validId(""))
        XCTAssertTrue(ConversationService.validId("3f2a9c0e1d"))
    }
}
