import XCTest

/// M1 acceptance A-6 end to end in the simulator: pair with a local Aura server over HTTPS (CI-made CA
/// trusted by this simulator), enroll with a server-issued code in the native prompt, send a synthetic
/// message and see the streamed reply from the **fake provider**, send a second message once the first
/// reply completed (two consecutive turns; an end-to-end smoke test — the immediate-resend timing of
/// KI-038 P2 is proven by `ConversationStreamTests`), then find the conversation with both turns in
/// History.
///
/// Runs in its own workflow step, after the other UI tests and the launch screenshots, because it
/// leaves the app paired. Software P-256 keys replace the Secure Enclave in simulator builds only.
/// Not evidence of device networking, Tailscale, Secure Enclave, lock behaviour or Face ID.
final class ConversationEndToEndUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    private func screenshot(_ app: XCUIApplication, _ name: String) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func text(_ web: XCUIElement, containing fragment: String) -> XCUIElement {
        web.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", fragment)).firstMatch
    }

    private func scrollTo(_ element: XCUIElement, in web: XCUIElement) {
        var swipes = 0
        while !element.isHittable, swipes < 8 {
            web.swipeUp()
            swipes += 1
        }
    }

    func testSyntheticConversationStreamsEndToEnd() throws {
        let env = ProcessInfo.processInfo.environment
        guard let origin = env["AURA_E2E_ORIGIN"], let token = env["AURA_E2E_TOKEN"], let code = env["AURA_E2E_CODE"],
              !origin.isEmpty, !token.isEmpty, !code.isEmpty
        else {
            XCTFail("AURA_E2E_ORIGIN / AURA_E2E_TOKEN / AURA_E2E_CODE not set: the local server step did not run")
            return
        }
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.waitForExistence(timeout: 30), "Capacitor web view missing")
        XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 30))

        // Pair (token typed into the masked field, as the owner does; no screenshot of this screen).
        web.links["Settings"].tap()
        XCTAssertTrue(web.staticTexts["Security & pairing"].waitForExistence(timeout: 15))
        let address = web.textFields["Server address"]
        scrollTo(address, in: web)
        address.tap()
        address.typeText(origin)
        let tokenField = web.textFields["Pairing token"]
        tokenField.tap()
        tokenField.typeText(token)
        web.buttons["Pair"].tap()
        if !text(web, containing: "Paired with").waitForExistence(timeout: 30) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("pairing with the local server failed")
            return
        }

        // Enroll: native prompt, code typed into a secure field.
        let enroll = web.buttons["Enroll this iPhone"]
        scrollTo(enroll, in: web)
        XCTAssertTrue(enroll.waitForExistence(timeout: 15), "enrollment button missing")
        enroll.tap()
        let alert = app.alerts["Enroll this iPhone"]
        XCTAssertTrue(alert.waitForExistence(timeout: 15), "native enrollment prompt missing")
        let codeField = alert.secureTextFields.firstMatch
        XCTAssertTrue(codeField.waitForExistence(timeout: 5))
        codeField.typeText(code)
        alert.buttons["Enroll"].tap()
        if !text(web, containing: "Enrolled").waitForExistence(timeout: 30) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("enrollment did not complete")
            return
        }

        // Send a synthetic message and see the streamed reply.
        web.links["Talk"].tap()
        // How WKWebView exposes a <textarea> is not pinned down: try a text view, then the accessible label.
        var composer = web.textViews.firstMatch
        if !composer.waitForExistence(timeout: 30) {
            composer = web.descendants(matching: .any).matching(NSPredicate(format: "label == %@", "Message")).firstMatch
        }
        if !composer.waitForExistence(timeout: 10) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("chat composer missing (feature, pairing or enrollment)")
            return
        }
        composer.tap()
        composer.typeText("Synthetic check one")
        web.buttons["Send"].tap()
        let reply = text(web, containing: "This is a synthetic reply")
        if !reply.waitForExistence(timeout: 30) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("streamed reply did not appear")
            return
        }
        // Send comes back only when the WebView handled turn.completed (Stop is shown while busy).
        let send = web.buttons["Send"]
        if !send.waitForExistence(timeout: 30) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("first reply did not complete")
            return
        }
        screenshot(app, "ios-m1a-chat-streamed-reply")

        // Second turn, right after the first completed (KI-038 P2: must not be refused).
        composer.tap()
        composer.typeText("Synthetic check two")
        send.tap()
        let replies = web.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", "This is a synthetic reply"))
        let twoReplies = XCTNSPredicateExpectation(predicate: NSPredicate(format: "count >= 2"), object: replies)
        if XCTWaiter.wait(for: [twoReplies], timeout: 30) != .completed {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("second streamed reply did not appear")
            return
        }
        if !send.waitForExistence(timeout: 30) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("second reply did not complete")
            return
        }
        XCTAssertTrue(text(web, containing: "Synthetic check two").exists, "second message not shown")
        // Notices and per-message labels the WebView shows for anything but a completed reply
        // (conversation.ts errorText / statusLabel): none may be present after two turns.
        for refusal in ["still in progress", "Something went wrong", "Reply stopped", "Unlock to continue",
                        "connection was interrupted", "Reply failed", "Incomplete reply", "Stopped"] {
            XCTAssertFalse(text(web, containing: refusal).exists, "unexpected notice: \(refusal)")
        }
        screenshot(app, "ios-m1a-chat-two-turns")

        // The conversation is stored on the server with both turns and listed in History.
        web.links["History"].tap()
        let entry = text(web, containing: "Synthetic check one")
        XCTAssertTrue(entry.waitForExistence(timeout: 20), "History does not list it")
        XCTAssertTrue(text(web, containing: "4 messages").waitForExistence(timeout: 10), "History does not show both turns")
        screenshot(app, "ios-m1a-history")
        entry.tap()
        XCTAssertTrue(text(web, containing: "Synthetic check two").waitForExistence(timeout: 20),
                      "reopened conversation lacks the second message")
        print("AURA_E2E_CONVERSATION passed")
    }
}
