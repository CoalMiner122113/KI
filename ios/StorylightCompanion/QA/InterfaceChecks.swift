import XCTest

// Only run against the Mac exporter's synthetic Lighthouse fixture on a disposable simulator.
@MainActor
final class InterfaceChecks: XCTestCase {
    let app = XCUIApplication()

    override func setUpWithError() throws {
        try XCTSkipUnless(ProcessInfo.processInfo.environment["SIMULATOR_DEVICE_NAME"]?.hasPrefix("Storylight-KI-") == true,
                          "Run QA/check-interface.zsh to use a disposable simulator.")
    }

    private func capture(_ name: String) {
        let attachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func tap(_ label: String, file: StaticString = #filePath, line: UInt = #line) {
        let button = app.buttons[label].firstMatch
        XCTAssertTrue(button.exists || button.waitForExistence(timeout: 4), label, file: file, line: line)
        button.tap()
    }

    private func expect(_ label: String, file: StaticString = #filePath, line: UInt = #line) {
        let text = app.staticTexts[label].firstMatch
        XCTAssertTrue(text.exists || text.waitForExistence(timeout: 4), label, file: file, line: line)
    }

    func testReading() throws {
        continueAfterFailure = false
        app.launch()
        if app.buttons["Import snapshot"].exists {
            print("Waiting for Lighthouse import")
            XCTAssertTrue(app.staticTexts["Import reading snapshot?"].waitForExistence(timeout: 25),
                              "Open the lighthouse fixture in the disposable simulator.")
            app.buttons.matching(identifier: "Import snapshot").allElementsBoundByIndex.first(where: { $0.isHittable })?.tap()
        }
        XCTAssertTrue(app.buttons["openBook"].firstMatch.waitForExistence(timeout: 5))
        try XCTSkipUnless(app.buttons["openBook"].firstMatch.label.hasPrefix("The Lighthouse, 2 chapters"))
        capture("Library")
        tap("openBook")
        let traveler = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'The Traveler'")).firstMatch
        XCTAssertTrue(traveler.waitForExistence(timeout: 4))
        XCTAssertEqual(traveler.value as? String, "Reference image available")
        let captain = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Captain Mara'")).firstMatch
        XCTAssertFalse(captain.exists)
        capture("World")
        let search = app.textFields.firstMatch
        search.tap()
        search.typeText("Mara")
        expect("No matching entries.")
        tap("Clear search")
        tap("Characters with reference images")
        XCTAssertTrue(app.buttons["Brass Blade, Blade"].exists)
        traveler.tap()
        expect("The Traveler")
        capture("Article")
        if app.buttons["Bookmark"].exists { tap("Bookmark") }
        app.swipeUp()
        tap("Read source · chapter 1")
        expect("Source passage")
        tap("Back to article")
        tap("Back to World")
        tap("Bookmarks only")
        XCTAssertFalse(app.buttons["Brass Blade, Blade"].exists)
        XCTAssertTrue(traveler.exists)
        tap("Bookmarks only")
        tap("Chapters")
        XCTAssertEqual(app.buttons["chapter-2"].label, "Chapter 2, Beyond spoiler limit")
        capture("Chapters")
        tap("chapter-1")
        expect("Chapter One")
        if app.buttons["Show image"].exists { tap("Show image") }
        if app.buttons["Show text"].exists { tap("Show text") }
        app.buttons["Full text"].tap()
        expect("A brass key.")
        capture("Reader")
        if app.buttons["Previous image"].isEnabled { tap("Previous image") }
        tap("Next image")
        expect("Image 2 of 2")
        tap("Hide text")
        XCTAssertFalse(app.buttons["Hide image"].isEnabled)
        tap("Show text")
        expect("Image 2 of 2")
        tap("Hide image")
        XCTAssertFalse(app.buttons["Hide text"].isEnabled)
        tap("Show image")
        tap("Summary")
        expect("A traveler finds a brass key.")
        tap("Next chapter")
        tap("Cancel")
        expect("Chapter One")
        tap("Next chapter")
        tap("Reveal chapter")
        expect("The Captain")
        expect("Summary unavailable")
        tap("World")
        XCTAssertTrue(captain.waitForExistence(timeout: 4))
        tap("Spoiler limit")
        tap("Chapter 1")
        XCTAssertTrue(traveler.waitForExistence(timeout: 4))
        tap("BackButton")
        XCTAssertFalse(app.buttons["readingPick"].label.contains("The Captain"))
        tap("readingPick")
        expect("Chapter One")
        expect("A traveler finds a brass key.")
        if app.buttons["Previous image"].isEnabled { tap("Previous image") }
        tap("The key")
        app.staticTexts["Scene description"].tap()
        expect("The traveler discovers the key.")
        tap("Suggest improvement")
        let editor = app.textViews.firstMatch.exists ? app.textViews.firstMatch : app.textFields.firstMatch
        XCTAssertTrue(editor.waitForExistence(timeout: 3))
        editor.tap()
        editor.typeText("Brighten the key.")
        tap("Save")
        expect("Saved on iPhone")
        tap("Done")
        app.terminate()
        app.launch()
        XCTAssertTrue(app.buttons["readingPick"].waitForExistence(timeout: 5))
        XCTAssertTrue(app.buttons["readingPick"].label.contains("Continue reading"))
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Feedback'")).firstMatch.tap()
        expect("Brighten the key.")
        XCTAssertTrue(app.buttons["Share feedback file"].exists)
        capture("Feedback")
    }

    func testLargeText() throws {
        continueAfterFailure = false
        app.launch()
        try XCTSkipUnless(app.buttons["readingPick"].waitForExistence(timeout: 5)
                          && app.buttons["readingPick"].label.contains("The Lighthouse"))
        capture("AccessibleLibrary")
        tap("readingPick")
        XCTAssertTrue(app.buttons["All chapters"].waitForExistence(timeout: 4))
        XCTAssertTrue(app.buttons["Next chapter"].isHittable)
        XCTAssertTrue(app.buttons["Hide image"].isHittable)
        capture("AccessibleReader")
        tap("Hide image")
        tap("Show image")
        tap("World")
        XCTAssertTrue(app.textFields.firstMatch.waitForExistence(timeout: 4))
        capture("AccessibleWorld")
        app.swipeUp()
        capture("AccessibleList")
        tap("BackButton")
        app.swipeUp()
        tap("Options for The Lighthouse")
        tap("Remove copy")
        tap("Remove copy")
        XCTAssertTrue(app.buttons["Import snapshot"].waitForExistence(timeout: 4))
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Feedback'")).firstMatch.tap()
        expect("Brighten the key.")
    }
}
