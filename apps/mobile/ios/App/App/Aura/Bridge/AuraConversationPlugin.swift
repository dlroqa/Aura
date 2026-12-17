import Capacitor
import CryptoKit
import Foundation
import UIKit

// M1A native streaming and conversation bridge (ADR-0012 §4, ADR-0014 §4–§6, ADR-0016).
//
// The native layer makes every conversation request (signed with K_unlock, or K_presence for
// delete-all), reads the SSE stream with `URLSession.bytes(for:delegate:)` on the bound origin with the
// redirect-refusing delegate on the task, parses it natively and forwards **display data only** to the
// WebView via `notifyListeners`. The token, proofs, keys and raw HTTP never reach the WebView, and the
// WebView cannot approve a tool confirmation. JS name `AuraConversation`; TypeScript side:
// apps/web/src/lib/conversation.ts.

// MARK: - SSE parsing

struct SSEEvent: Equatable {
    /// Event name, or ":" for a comment line (heartbeat).
    let name: String
    let data: String
}

enum SSEParserError: Error, Equatable {
    case eventTooLarge
}

/// Incremental parser for `text/event-stream` (ADR-0012 §2: `event:` + one-line JSON `data:`, comment
/// heartbeats). Bytes are buffered until a blank line ends the event, and only complete events are
/// decoded, so multi-byte UTF-8 sequences split across network chunks are never broken.
struct SSEParser {
    static let maxEventBytes = 1 << 20
    private var buffer: [UInt8] = []

    mutating func feed(_ byte: UInt8) throws -> SSEEvent? {
        if byte == 0x0D { return nil }  // CRLF → LF
        if byte == 0x0A, buffer.last == 0x0A {
            buffer.removeLast()
            let block = String(decoding: buffer, as: UTF8.self)
            buffer.removeAll(keepingCapacity: true)
            return Self.parse(block)
        }
        buffer.append(byte)
        if buffer.count > Self.maxEventBytes { throw SSEParserError.eventTooLarge }
        return nil
    }

    mutating func feed(_ bytes: some Sequence<UInt8>) throws -> [SSEEvent] {
        var events: [SSEEvent] = []
        for byte in bytes {
            if let event = try feed(byte) { events.append(event) }
        }
        return events
    }

    static func parse(_ block: String) -> SSEEvent? {
        var name = ""
        var data: [String] = []
        var comment: String?
        for line in block.split(separator: "\n", omittingEmptySubsequences: false) {
            if line.hasPrefix(":") {
                comment = String(line.dropFirst()).trimmingCharacters(in: .whitespaces)
            } else if line.hasPrefix("event:") {
                name = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
            } else if line.hasPrefix("data:") {
                var value = line.dropFirst(5)
                if value.first == " " { value = value.dropFirst() }
                data.append(String(value))
            }
        }
        if name.isEmpty, data.isEmpty {
            return comment.map { SSEEvent(name: ":", data: $0) }
        }
        return SSEEvent(name: name.isEmpty ? "message" : name, data: data.joined(separator: "\n"))
    }
}

// MARK: - Native tools (ADR-0016 §0, §6): the device re-validates and re-authorises its own tools

struct NativeTool {
    let name: String
    /// Re-validation of the server-validated arguments on the device.
    let validate: ([String: Any]) -> Bool
    let run: ([String: Any]) async -> (ok: Bool, content: String)
}

struct NativeToolRegistry {
    var tools: [String: NativeTool] = [:]
    /// M1A ships no native tool in production (owner decision O-7 is for M1B).
    static let production = NativeToolRegistry()
}

/// Canonical JSON for confirmation hashes, matching the server's `json.dumps(sort_keys=True,
/// separators=(",", ":"), ensure_ascii=False)` for strings, integers, booleans and nested objects.
/// Anything this function cannot reproduce exactly (for example floating-point numbers) returns nil, and
/// the confirmation is then declined: the device never approves arguments it could not verify.
enum CanonicalJSON {
    static func string(_ value: Any) -> String? {
        switch value {
        case let text as String:
            return quote(text)
        case let number as NSNumber:
            if CFGetTypeID(number) == CFBooleanGetTypeID() { return number.boolValue ? "true" : "false" }
            let type = String(cString: number.objCType)
            guard ["c", "s", "i", "l", "q", "C", "S", "I", "L", "Q"].contains(type) else { return nil }
            return number.stringValue
        case let object as [String: Any]:
            var parts: [String] = []
            for key in object.keys.sorted(by: { Array($0.unicodeScalars.map(\.value)).lexicographicallyPrecedes(Array($1.unicodeScalars.map(\.value))) }) {
                guard let item = string(object[key]!) else { return nil }
                parts.append(quote(key) + ":" + item)
            }
            return "{" + parts.joined(separator: ",") + "}"
        case let list as [Any]:
            var parts: [String] = []
            for item in list {
                guard let text = string(item) else { return nil }
                parts.append(text)
            }
            return "[" + parts.joined(separator: ",") + "]"
        case is NSNull:
            return "null"
        default:
            return nil
        }
    }

    static func quote(_ text: String) -> String {
        var out = "\""
        for scalar in text.unicodeScalars {
            switch scalar {
            case "\"": out += "\\\""
            case "\\": out += "\\\\"
            case "\n": out += "\\n"
            case "\r": out += "\\r"
            case "\t": out += "\\t"
            case "\u{08}": out += "\\b"
            case "\u{0C}": out += "\\f"
            default:
                if scalar.value < 0x20 {
                    out += String(format: "\\u%04x", scalar.value)
                } else {
                    out.unicodeScalars.append(scalar)
                }
            }
        }
        return out + "\""
    }

    static func sha256Hex(_ value: Any) -> String? {
        string(value).map { ProofFormat.sha256Hex(Data($0.utf8)) }
    }
}

/// Asks the person to approve a consequential tool call (native UI; ADR-0014 §6).
@MainActor
protocol ConfirmationPresenting: AnyObject {
    func confirm(name: String, description: String, arguments: String) async -> Bool
}

@MainActor
final class AlertConfirmationPresenter: ConfirmationPresenting {
    private let presenter: () -> UIViewController?

    init(presenter: @escaping () -> UIViewController?) {
        self.presenter = presenter
    }

    func confirm(name: String, description: String, arguments: String) async -> Bool {
        guard let controller = presenter() else { return false }
        return await withCheckedContinuation { continuation in
            let alert = UIAlertController(
                title: "Allow this action?", message: "\(description)\n\n\(arguments)", preferredStyle: .alert
            )
            alert.addAction(UIAlertAction(title: "Decline", style: .cancel) { _ in continuation.resume(returning: false) })
            alert.addAction(UIAlertAction(title: "Allow", style: .default) { _ in continuation.resume(returning: true) })
            controller.present(alert, animated: true)
        }
    }
}

// MARK: - Conversation service

enum ConversationError: Error, Equatable {
    case server(code: String, status: Int)
    case invalidResponse
    case streamAlreadyActive

    var message: String {
        switch self {
        case .server(let code, _):
            switch code {
            case "turn_in_progress": "A reply is still in progress."
            case "invalid_request": "The message could not be sent."
            case "rate_limited": "Too many messages; try again shortly."
            case "not_found": "That conversation no longer exists."
            case "storage_full": "Storage is full. Delete conversations to continue."
            case "enrollment_required": "This iPhone needs to be enrolled first."
            default: "The server refused the request."
            }
        case .invalidResponse: "Unexpected response from the server."
        case .streamAlreadyActive: "A reply is still in progress."
        }
    }
}

@MainActor
final class ConversationService {
    static let shared = ConversationService(
        proofs: ProofSession.shared, streaming: SecureServerClient(timeout: 60),
        confirmer: AlertConfirmationPresenter(presenter: {
            UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow?.rootViewController }.first
        })
    )

    /// One turn stream. `stream` identifies this instance: every asynchronous step (reader, lease
    /// callback, cancel, tool results) acts only while its stream is still the conversation's current
    /// one, so an earlier stream can never end, stop or modify a newer turn (KI-038).
    private struct Active {
        let stream: UUID
        var task: Task<Void, Never>
        var turnId: String?
        var keeper: LeaseKeeper
    }

    private let proofs: ProofSession
    private let streaming: SecureServerClient
    private let tools: NativeToolRegistry
    private let confirmer: ConfirmationPresenting?
    private let leaseCenter: NotificationCenter
    private var active: [String: Active] = [:]
    /// Display events for the WebView (never credentials, proofs or raw HTTP).
    var onEvent: (([String: Any]) -> Void)?

    init(
        proofs: ProofSession, streaming: SecureServerClient, tools: NativeToolRegistry = .production,
        confirmer: ConfirmationPresenting?, leaseCenter: NotificationCenter = .default
    ) {
        self.proofs = proofs
        self.streaming = streaming
        self.tools = tools
        self.confirmer = confirmer
        self.leaseCenter = leaseCenter
    }

    func isStreaming(_ conversationId: String) -> Bool { active[conversationId] != nil }

    /// Test seam (read-only, KI-038): the lease keeper of the conversation's current stream.
    func leaseKeeper(for conversationId: String) -> LeaseKeeper? { active[conversationId]?.keeper }

    // MARK: Requests

    private func json(_ response: SignedResponse, expect: Int) throws -> [String: Any] {
        guard response.status == expect else {
            throw ConversationError.server(code: response.errorCode ?? "unknown", status: response.status)
        }
        guard let object = try? JSONSerialization.jsonObject(with: response.data) as? [String: Any] else {
            throw ConversationError.invalidResponse
        }
        return object
    }

    static func validId(_ id: String) -> Bool {
        !id.isEmpty && id.count <= 64 && id.unicodeScalars.allSatisfy { CharacterSet.alphanumerics.contains($0) || $0 == "-" || $0 == "_" }
    }

    func list() async throws -> [String: Any] {
        try json(try await proofs.sensitive(method: "GET", path: "/api/conversations"), expect: 200)
    }

    func open(_ id: String) async throws -> [String: Any] {
        guard Self.validId(id) else { throw SecureRequestError.invalidPath }
        return try json(try await proofs.sensitive(method: "GET", path: "/api/conversations/\(id)"), expect: 200)
    }

    func create() async throws -> [String: Any] {
        try json(try await proofs.sensitive(method: "POST", path: "/api/conversations", body: Data("{}".utf8)), expect: 201)
    }

    func delete(_ id: String) async throws {
        guard Self.validId(id) else { throw SecureRequestError.invalidPath }
        let response = try await proofs.sensitive(method: "DELETE", path: "/api/conversations/\(id)")
        guard response.status == 204 else {
            throw ConversationError.server(code: response.errorCode ?? "unknown", status: response.status)
        }
    }

    /// Delete all: `admin`, K_presence over a `delete_all` challenge — Face ID or passcode each time.
    func deleteAll() async throws -> Int {
        let object = try json(
            try await proofs.privileged(operation: "delete_all", method: "DELETE", path: "/api/conversations"),
            expect: 200
        )
        return object["deleted"] as? Int ?? 0
    }

    func cancel(_ conversationId: String) async {
        // Nothing streams (for example the reply already completed): nothing to stop, nothing to report.
        guard let entry = active[conversationId] else { return }
        let stream = entry.stream
        guard let turnId = entry.turnId, Self.validId(conversationId), Self.validId(turnId) else {
            stopStream(conversationId, stream: stream, notice: "cancelled")
            return
        }
        // The server persists `cancelled` and ends the stream with turn.failed; if this request cannot
        // be made (for example the phone just locked), closing the stream cancels the turn as well.
        // Only this turn's stream is closed: a newer turn started meanwhile is left alone.
        let response = try? await proofs.sensitive(
            method: "POST", path: "/api/conversations/\(conversationId)/turns/\(turnId)/cancel", body: Data("{}".utf8)
        )
        if Self.keepsReadingAfterCancel(status: response?.status, errorCode: response?.errorCode) { return }
        stopStream(conversationId, stream: stream, notice: "cancelled")
    }

    /// 202: the server stops the turn and ends the stream with its outcome. R-2 item D: 409 **and**
    /// `turn_ended`: the turn already ended (or its outcome is committed), so the authoritative terminal
    /// event follows on the stream and must not be replaced by a local "cancelled". Every other answer
    /// (404, 401, 403, transport failure) closes the stream: never treat an arbitrary 404 as completion.
    nonisolated static func keepsReadingAfterCancel(status: Int?, errorCode: String?) -> Bool {
        status == 202 || (status == 409 && errorCode == "turn_ended")
    }

    // MARK: Streaming

    /// Starts a turn and returns once the server accepted it (HTTP 200, stream open). Events follow
    /// through `onEvent`.
    func send(conversationId: String, text: String) async throws {
        guard Self.validId(conversationId) else { throw SecureRequestError.invalidPath }
        guard active[conversationId] == nil else { throw ConversationError.streamAlreadyActive }
        let path = "/api/conversations/\(conversationId)/turns"
        let body = try JSONSerialization.data(withJSONObject: ["text": text])
        for attempt in 1...2 {
            let request = try await proofs.signedStreamRequest(method: "POST", path: path, body: body)
            let bytes: URLSession.AsyncBytes
            let response: URLResponse
            do {
                // The redirect-refusing delegate is passed for this task too (ADR-0012 §4).
                (bytes, response) = try await streaming.session.bytes(for: request, delegate: RedirectRefusingDelegate())
            } catch let error as URLError {
                throw SecureRequestError.transportFailure(error)
            }
            guard let http = response as? HTTPURLResponse else { throw SecureRequestError.invalidResponse }
            if (300..<400).contains(http.statusCode) {
                throw SecureRequestError.redirectRefused(http.statusCode)
            }
            if http.statusCode != 200 {
                var data = Data()
                for try await byte in bytes {
                    data.append(byte)
                    if data.count > 65_536 { break }
                }
                let failed = SignedResponse(status: http.statusCode, data: data, http: http)
                try proofs.observe(failed)
                if http.statusCode == 403, failed.errorCode == "proof_stale", attempt == 1 { continue }
                throw ConversationError.server(code: failed.errorCode ?? "unknown", status: http.statusCode)
            }
            try proofs.observe(SignedResponse(status: 200, data: Data(), http: http))
            let keeper = LeaseKeeper(center: leaseCenter)
            let stream = UUID()
            let task = Task { @MainActor [weak self] () -> Void in
                guard let self else { return }
                await self.read(bytes, conversationId: conversationId, stream: stream)
            }
            // Set before the reader task can run (same MainActor job), so the reader always finds it.
            active[conversationId] = Active(stream: stream, task: task, turnId: nil, keeper: keeper)
            return
        }
    }

    private func owns(_ conversationId: String, _ stream: UUID) -> Bool { active[conversationId]?.stream == stream }

    private func read(_ bytes: URLSession.AsyncBytes, conversationId: String, stream: UUID) async {
        var parser = SSEParser()
        var terminal = false
        do {
            for try await byte in bytes {
                guard let event = try parser.feed(byte) else { continue }
                // An earlier stream (locked, cancelled or already finished) never acts on a newer turn.
                guard owns(conversationId, stream) else { return }
                if handle(event, conversationId: conversationId, stream: stream) {
                    // Exactly one terminal outcome (KI-038): the turn ends here, in the same MainActor job
                    // that delivered `turn.completed`/`turn.failed` to the WebView, so native state and
                    // the WebView agree that the next message can be sent. The server has already stored
                    // and released the turn; it closes the stream right after this event, and anything
                    // after it on this stream is not read.
                    terminal = true
                    break
                }
            }
        } catch is CancellationError {
            return
        } catch {
            if Task.isCancelled { return }
        }
        guard owns(conversationId, stream) else { return }
        #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
        if !terminal { DiagnosticLeaseLog.shared.record("stream closed without a terminal event") }
        #endif
        if !terminal, !Task.isCancelled {
            // client-detected `stream_interrupted` (M1.md §11): reload the conversation, offer a retry.
            emit(conversationId, ["type": "stream.interrupted"])
        }
        finish(conversationId, stream: stream)
    }

    /// Handles one event of `stream` (the conversation's current stream); returns true for the
    /// terminal event.
    @discardableResult
    private func handle(_ event: SSEEvent, conversationId: String, stream: UUID) -> Bool {
        if event.name == ":" { return false }  // heartbeat
        guard let object = (try? JSONSerialization.jsonObject(with: Data(event.data.utf8))) as? [String: Any] else {
            return false
        }
        switch event.name {
        case "turn.started":
            let turnId = object["turn_id"] as? String ?? ""
            active[conversationId]?.turnId = turnId
            let interval = (object["renew_interval"] as? Double).map { Duration.milliseconds(Int($0 * 1000)) } ?? .seconds(5)
            #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
            // DIAGNOSTIC BUILD ONLY (M1-9): renew as a non-cooperating client (AuraDiagnosticBuild.swift).
            let prepared = try? proofs.diagnosticPrepareRenewal()
            let renew: @MainActor () async -> Bool = { [weak self] in
                guard let self, let prepared else { return false }
                return await self.diagnosticRenew(prepared, conversationId: conversationId, turnId: turnId)
            }
            #endif
            // Bound to this stream: a stale keeper can never stop a newer turn (KI-038).
            let onStop: @MainActor () -> Void = { [weak self] in
                self?.stopStream(conversationId, stream: stream, notice: "locked")
            }
            #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
            active[conversationId]?.keeper.start(interval: interval, renew: renew, onStop: onStop)
            #else
            // KI-043: three-way renewal; `turn_ended` stops renewing without stopping the stream.
            let renewal: @MainActor () async -> LeaseRenewal = { [weak self] in
                await self?.renew(conversationId: conversationId, turnId: turnId) ?? .refused
            }
            active[conversationId]?.keeper.start(interval: interval, renewal: renewal, onStop: onStop)
            #endif
            #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
            DiagnosticLeaseLog.shared.record(prepared == nil ? "renewal key NOT loaded" : "renewal key loaded (unlocked)")
            #endif
            emit(conversationId, ["type": "turn.started", "turnId": turnId])
        case "delta":
            emit(conversationId, ["type": "delta", "text": object["text"] as? String ?? ""])
        case "tool.request":
            let callId = object["call_id"] as? String ?? ""
            let name = object["name"] as? String ?? ""
            let arguments = object["arguments"] as? [String: Any] ?? [:]
            emit(conversationId, ["type": "tool.request", "name": name])
            Task { @MainActor [weak self] in
                await self?.runNativeTool(
                    conversationId: conversationId, stream: stream, callId: callId, name: name, arguments: arguments
                )
            }
        case "tool.started", "tool.result":
            emit(conversationId, [
                "type": event.name, "name": object["name"] as? String ?? "", "status": object["status"] as? String ?? "",
            ])
        case "confirmation.required":
            emit(conversationId, ["type": "confirmation.required", "name": object["name"] as? String ?? ""])
            Task { @MainActor [weak self] in await self?.confirm(conversationId: conversationId, stream: stream, object: object) }
        case "turn.completed":
            #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
            DiagnosticLeaseLog.shared.record("turn.completed received")
            #endif
            emit(conversationId, ["type": "turn.completed", "finishReason": object["finish_reason"] as? String ?? ""])
            active[conversationId]?.keeper.stop(reason: nil)
            return true
        case "turn.failed":
            let error = object["error"] as? [String: Any] ?? [:]
            #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
            DiagnosticLeaseLog.shared.record("turn.failed received: \(error["code"] as? String ?? "unknown")")
            #endif
            emit(conversationId, [
                "type": "turn.failed",
                "error": [
                    "code": error["code"] as? String ?? "unknown",
                    "message": error["message"] as? String ?? "",
                    "retryable": error["retryable"] as? Bool ?? false,
                ],
            ])
            active[conversationId]?.keeper.stop(reason: nil)
            return true
        default:
            break
        }
        return false
    }

    private func renew(conversationId: String, turnId: String) async -> LeaseRenewal {
        guard Self.validId(conversationId), Self.validId(turnId) else { return .refused }
        guard let response = try? await proofs.sensitive(
            method: "POST", path: "/api/conversations/\(conversationId)/turns/\(turnId)/lease", body: Data("{}".utf8)
        ) else { return .refused }
        return LeaseRenewal.classify(status: response.status, errorCode: response.errorCode)
    }

    #if AURA_DIAGNOSTIC_NO_LOCK_CANCEL
    private func diagnosticRenew(_ prepared: DiagnosticRenewal, conversationId: String, turnId: String) async -> Bool {
        guard Self.validId(conversationId), Self.validId(turnId) else { return false }
        let device = AccessContext.current().rawValue
        let outcome = await proofs.diagnosticRenew(
            prepared, path: "/api/conversations/\(conversationId)/turns/\(turnId)/lease"
        )
        DiagnosticLeaseLog.shared.record("renewal [device \(device)]: \(outcome.summary)")
        return outcome.accepted
    }
    #endif

    /// Lock, resign-active, refused renewal or cancel: stop reading at once (the connection closes, so
    /// the server cancels the turn) and tell the WebView to hide pending text. Acts only on `stream`
    /// while it is still current; once that turn ended, or a newer one replaced it, nothing happens.
    private func stopStream(_ conversationId: String, stream: UUID, notice: String) {
        guard let entry = active[conversationId], entry.stream == stream else { return }
        active[conversationId] = nil
        entry.keeper.stop(reason: nil)
        entry.task.cancel()
        emit(conversationId, ["type": notice])
    }

    /// Normal end of `stream` (terminal event or end of stream). Idempotent; never touches a newer turn.
    private func finish(_ conversationId: String, stream: UUID) {
        guard let entry = active[conversationId], entry.stream == stream else { return }
        active[conversationId] = nil
        entry.keeper.stop(reason: nil)
    }

    private func emit(_ conversationId: String, _ payload: [String: Any]) {
        var event = payload
        event["conversationId"] = conversationId
        onEvent?(event)
    }

    // MARK: Tools and confirmations

    /// Tool results go to the turn of `stream` only, while it is current (a result for an ended turn is
    /// dropped; the server would refuse it anyway).
    private func post(_ conversationId: String, stream: UUID, callId: String, body: [String: Any]) async {
        guard let entry = active[conversationId], entry.stream == stream, let turnId = entry.turnId,
              Self.validId(conversationId), Self.validId(turnId),
              Self.validId(callId), let data = try? JSONSerialization.data(withJSONObject: body) else { return }
        _ = try? await proofs.sensitive(
            method: "POST", path: "/api/conversations/\(conversationId)/turns/\(turnId)/tool-results/\(callId)",
            body: data
        )
    }

    private func runNativeTool(conversationId: String, stream: UUID, callId: String, name: String, arguments: [String: Any]) async {
        guard let tool = tools.tools[name], tool.validate(arguments) else {
            await post(conversationId, stream: stream, callId: callId,
                       body: ["kind": "result", "ok": false, "content": "refused by the device"])
            return
        }
        let result = await tool.run(arguments)
        await post(conversationId, stream: stream, callId: callId,
                   body: ["kind": "result", "ok": result.ok, "content": result.content])
    }

    private func confirm(conversationId: String, stream: UUID, object: [String: Any]) async {
        let callId = object["call_id"] as? String ?? ""
        let arguments: Any = object["arguments"] ?? [String: Any]()
        let expected = object["arguments_sha256"] as? String ?? ""
        // The device recomputes the hash of the arguments it shows; a mismatch, an argument it cannot
        // reproduce exactly, or a tool that needs K_presence (none in M1A) is declined.
        let shown = CanonicalJSON.string(arguments)
        var approved = false
        if let shown, CanonicalJSON.sha256Hex(arguments) == expected, (object["presence_required"] as? Bool) != true,
           let confirmer {
            approved = await confirmer.confirm(
                name: object["name"] as? String ?? "", description: object["description"] as? String ?? "", arguments: shown
            )
        }
        await post(conversationId, stream: stream, callId: callId,
                   body: ["kind": "confirmation", "approved": approved, "arguments_sha256": expected])
    }
}

// MARK: - Capacitor bridge

@objc(AuraConversationPlugin)
final class AuraConversationPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "AuraConversationPlugin"
    let jsName = "AuraConversation"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "list", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "open", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "create", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "send", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "cancel", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "deleteConversation", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "deleteAll", returnType: CAPPluginReturnPromise),
    ]

    override func load() {
        Task { @MainActor in
            ConversationService.shared.onEvent = { [weak self] event in
                self?.notifyListeners("turnEvent", data: event)
            }
            ProofSession.shared.onRevoked = { [weak self] in
                self?.notifyListeners("revoked", data: [:])
            }
        }
    }

    static func errorCode(_ error: Error) -> (String, String) {
        switch error {
        case let error as ConversationError:
            if case .server(let code, _) = error { return (error.message, code) }
            // Same code as the server's refusal, so the WebView shows "A reply is still in progress."
            if case .streamAlreadyActive = error { return (error.message, "turn_in_progress") }
            return (error.message, "invalid_response")
        case let error as ProofError:
            switch error {
            case .server(let code, _): return (error.message, code)
            case .locked: return (error.message, "locked")
            case .notEnrolled: return (error.message, "enrollment_required")
            case .presenceCancelled: return (error.message, "presence_cancelled")
            default: return (error.message, "security_error")
            }
        case let error as SecureRequestError:
            switch error {
            case .unauthorized: return (error.message, "unauthorized")
            case .notPaired: return (error.message, "not_paired")
            case .deniedByPolicy: return (error.message, "locked")
            case .transport: return (error.message, "network")
            default: return (error.message, "request_failed")
            }
        default:
            return ("The request failed.", "request_failed")
        }
    }

    private func run(_ call: CAPPluginCall, _ body: @escaping @MainActor () async throws -> [String: Any]) {
        Task { @MainActor in
            do {
                call.resolve(try await body())
            } catch {
                let (message, code) = Self.errorCode(error)
                call.reject(message, code)
            }
        }
    }

    @objc func list(_ call: CAPPluginCall) {
        run(call) { try await ConversationService.shared.list() }
    }

    @objc func open(_ call: CAPPluginCall) {
        let id = call.getString("id") ?? ""
        run(call) { try await ConversationService.shared.open(id) }
    }

    @objc func create(_ call: CAPPluginCall) {
        run(call) { try await ConversationService.shared.create() }
    }

    @objc func send(_ call: CAPPluginCall) {
        let id = call.getString("conversationId") ?? ""
        let text = call.getString("text") ?? ""
        run(call) {
            try await ConversationService.shared.send(conversationId: id, text: text)
            return ["accepted": true]
        }
    }

    @objc func cancel(_ call: CAPPluginCall) {
        let id = call.getString("conversationId") ?? ""
        run(call) {
            await ConversationService.shared.cancel(id)
            return ["cancelled": true]
        }
    }

    @objc func deleteConversation(_ call: CAPPluginCall) {
        let id = call.getString("id") ?? ""
        run(call) {
            try await ConversationService.shared.delete(id)
            return ["deleted": true]
        }
    }

    @objc func deleteAll(_ call: CAPPluginCall) {
        run(call) { ["deleted": try await ConversationService.shared.deleteAll()] }
    }
}
