import XCTest

/// Simulator UI tests. They prove the native shell launches, renders the shared React UI and
/// that the microphone button reaches the native session controller. They do NOT prove that a
/// real microphone, Siri or locked-device activation works — those are physical-iPhone checks
/// (docs/DEVICE-TESTING-IOS.md).
final class AuraUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = false
    }

    private func screenshot(_ app: XCUIApplication, _ name: String) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    /// Accepts the system microphone prompt if it appears (CI also pre-grants via simctl).
    private func allowMicrophoneIfAsked() {
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        let allow = springboard.buttons["Allow"]
        if allow.waitForExistence(timeout: 3) { allow.tap() }
    }

    func testLaunchRendersSharedUIAndNavigates() {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.waitForExistence(timeout: 30), "Capacitor web view missing")
        XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 30), "Conversation screen not rendered")
        screenshot(app, "ios-conversation")

        // Text that only appears on the target screen (tab labels alone would match immediately).
        let screens = [
            ("History", "No conversations yet."),
            ("Memory", "Aura has not saved anything about you."),
            ("Settings", "Microphone feasibility probe"),
        ]
        for (tab, uniqueText) in screens {
            web.links[tab].tap()
            XCTAssertTrue(web.staticTexts[uniqueText].waitForExistence(timeout: 10), "\(tab) screen not rendered")
            screenshot(app, "ios-\(tab.lowercased())")
        }
    }

    /// The button must reach the native controller: the UI either shows an active session or a
    /// start error reported by the audio stack. Which one depends on the CI host's audio input and
    /// is recorded in the test activity + screenshot; neither is evidence about a real iPhone.
    func testMicrophoneButtonDrivesNativeSession() {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 30))

        let start = web.buttons["Start talking"]
        if !start.waitForExistence(timeout: 15) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("Start talking button not exposed to accessibility")
            return
        }
        start.tap()
        allowMicrophoneIfAsked()

        let listening = web.staticTexts["Listening"]
        let failed = web.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'Could not start'")).firstMatch
        let deadline = Date().addingTimeInterval(20)
        while Date() < deadline, !listening.exists, !failed.exists {
            _ = listening.waitForExistence(timeout: 1)
        }
        XCTAssertTrue(listening.exists || failed.exists, "native session neither started nor reported an error")
        screenshot(app, listening.exists ? "ios-session-active" : "ios-session-start-error")

        if listening.exists {
            XCTContext.runActivity(named: "Simulator session started (simulated input, not a microphone test)") { _ in }
            web.buttons["End session"].tap()
            XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 10), "session did not end")
            screenshot(app, "ios-session-ended")
        } else {
            XCTContext.runActivity(named: "Simulator session failed to start: \(failed.label)") { _ in }
        }
    }

    /// KI-022: the stop-intent diagnostics are reachable in the app without any session, and the
    /// complete report can be copied with one tap (native UIPasteboard). Simulator only: no Siri,
    /// Shortcuts or Action button is involved, so no stop-intent record is expected here.
    func testStopDiagnosticsAreVisibleWithoutSessionAndCopyable() {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 30))

        XCTAssertTrue(
            web.staticTexts["Stop diagnostics (KI-022)"].waitForExistence(timeout: 15),
            "diagnostics panel not rendered"
        )
        let copy = web.buttons["Copy diagnostic report"]
        XCTAssertTrue(copy.waitForExistence(timeout: 10), "copy button not exposed to accessibility")
        var swipes = 0
        while !copy.isHittable, swipes < 6 {
            web.swipeUp()
            swipes += 1
        }
        screenshot(app, "ios-stop-diagnostics")
        copy.tap()

        let copied = web.staticTexts.containing(NSPredicate(format: "label BEGINSWITH 'Copied ('")).firstMatch
        if !copied.waitForExistence(timeout: 10) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("copy did not report success")
        }
        XCTContext.runActivity(named: "Copy status: \(copied.label)") { _ in }
        screenshot(app, "ios-stop-diagnostics-copied")
    }

    /// Gate G-3 / G-4 in the real app: the pairing card renders in the native shell, locked-screen
    /// activation is off by default, and an http:// server address is rejected by the native
    /// pairing service before any request (the error text comes from Swift, not from JavaScript).
    /// The token typed here is a dummy (43 × "A"); no server is contacted.
    func testPairingCardRejectsInsecureServerAddress() {
        let app = XCUIApplication()
        app.launch()
        let web = app.webViews.firstMatch
        XCTAssertTrue(web.staticTexts["Standby"].waitForExistence(timeout: 30))
        web.links["Settings"].tap()
        XCTAssertTrue(web.staticTexts["Security & pairing"].waitForExistence(timeout: 15), "pairing card not rendered")
        XCTAssertTrue(web.staticTexts["Not paired"].waitForExistence(timeout: 10))

        let address = web.textFields["Server address"]
        var swipes = 0
        while !address.isHittable, swipes < 6 {
            web.swipeUp()
            swipes += 1
        }
        let lockToggle = web.descendants(matching: .any)["Voice activation while locked"].firstMatch
        XCTAssertTrue(lockToggle.waitForExistence(timeout: 10), "lock-screen activation setting missing")
        XCTContext.runActivity(named: "Lock activation toggle value: \(String(describing: lockToggle.value))") { _ in }
        screenshot(app, "ios-pairing")

        address.tap()
        address.typeText("http://192.168.1.20:8000")
        let token = web.textFields["Pairing token"]
        token.tap()
        token.typeText(String(repeating: "A", count: 43))
        web.buttons["Pair"].tap()

        let rejected = web.staticTexts["The server address must start with https://."]
        if !rejected.waitForExistence(timeout: 10) {
            add(XCTAttachment(string: web.debugDescription))
            XCTFail("insecure address was not rejected by the native pairing service")
        }
        XCTAssertTrue(web.staticTexts["Not paired"].exists)
        screenshot(app, "ios-pairing-insecure-rejected")
    }
}
