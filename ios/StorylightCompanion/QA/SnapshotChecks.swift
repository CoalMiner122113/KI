import Foundation

@main
struct SnapshotChecks {
    @MainActor
    static func main() throws {
        let fixture = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let original = try SnapshotArchive(url: fixture.appendingPathComponent("lighthouse.storylight-snapshot"))
        let refresh = try SnapshotArchive(url: fixture.appendingPathComponent("refresh.storylight-snapshot"))
        let second = try SnapshotArchive(url: fixture.appendingPathComponent("volume-two.storylight-snapshot"))
        let legacy = try SnapshotArchive(url: fixture.appendingPathComponent("legacy.storylight-snapshot"))

        let character = original.content.articles[0]
        let first = character.view(through: 0)!
        precondition(first.name == "The Traveler" && !first.matches("Mara"))
        precondition(first.images.count == 1 && first.images[0].scope == "book")
        precondition(first.facts[0].fact.evidence?.origin == "chapter")
        let revealed = character.view(through: 1)!
        precondition(revealed.name == "Captain Mara" && revealed.matches("Mara"))
        precondition(revealed.facts.isEmpty && revealed.changes.count == 2)
        precondition(original.content.chapters[0].scenes.count == 2)
        precondition(original.content.chapters[0].text == "A brass key.")
        precondition(original.content.chapters[0].scenes[0].description == "The traveler discovers the key.")
        let gear = original.content.articles.first { $0.kind == "weapon" }!
        precondition(gear.view(through: 0)?.images.isEmpty == true)
        let reference = gear.view(through: 1)?.images.first
        precondition(reference?.description == "A worn brass blade." && reference?.assetVersion == 1)
        precondition(original.content.chapters[0].textModes == [.fullText, .summary])
        precondition(original.content.chapters[1].textModes == [.fullText] && original.content.chapters[1].scenes.isEmpty)
        precondition(legacy.content.chapters[0].textModes == [.summary])
        let oldState = try JSONDecoder().decode(ReadingState.self, from: Data("""
        {"limit":0,"textHidden":true,"chapterID":"\(legacy.content.chapters[0].id)","paragraph":0,"bookmarks":["traveler"]}
        """.utf8))
        precondition(oldState.imageHidden == nil && oldState.textMode == nil && oldState.textHidden)
        precondition(oldState.lastReadAt == nil)
        precondition(oldState.position(.summary, for: legacy.content.chapters[0]) == 0)

        do {
            _ = try SnapshotArchive(url: fixture.appendingPathComponent("invalid.storylight-snapshot"))
            fatalError("Content with a bad digest was accepted")
        } catch SnapshotError.invalid {}

        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let library = Library(root: root)
        try library.install(second)
        let volume = library.books[0]
        let shared = volume.content.articles[0].view(through: 0)?.images[0]
        precondition(shared?.targetId == reference?.targetId && shared?.sourceRevision == reference?.sourceRevision)
        precondition(FileManager.default.fileExists(atPath: volume.folder.appendingPathComponent(shared!.file).path))
        try library.install(original)
        let book = library.books.first { $0.id == original.manifest.key }!
        precondition(oldState.resumeIndex(in: book) == 0)
        precondition(library.state(for: book).resumeIndex(in: book) == nil)
        library.update(volume) {
            $0.chapterID = volume.content.chapters[0].id
            $0.lastReadAt = Date(timeIntervalSince1970: 10)
        }
        library.update(book) {
            $0.limit = 1
            $0.chapterID = book.content.chapters[1].id
            $0.lastReadAt = Date(timeIntervalSince1970: 20)
        }
        precondition(library.readingPick?.id == book.id && library.state(for: book).resumeIndex(in: book) == 1)
        library.update(book) { $0.limit = 0 }
        let lowered = Library(root: root)
        precondition(lowered.state(for: book).resumeIndex(in: book) == nil && lowered.readingPick?.id == volume.id)
        var stale = lowered.state(for: book)
        stale.limit = Int.max
        precondition(stale.spoilerLimit(in: book) == 1)
        stale.chapterID = "missing"
        precondition(stale.resumeIndex(in: book) == nil)
        try library.suggest("Make the key easier to see.",
                            target: .image(book.content.chapters[0].scenes[0]), book: book)
        library.update(book) {
            $0.textHidden = true
            $0.sceneID = "lighthouse"
            $0.bookmarks = ["traveler"]
            $0.imageHidden = true
            $0.textMode = .summary
            $0.chapterID = book.content.chapters[0].id
            $0.savePosition(0, mode: .summary, chapterID: book.content.chapters[0].id)
            $0.savePosition(0, mode: .fullText, chapterID: book.content.chapters[0].id)
        }
        try library.install(original)
        precondition(library.books.first { $0.id == book.id }?.folder.path == book.folder.path)
        let staging = book.folder.deletingLastPathComponent().appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: staging, withIntermediateDirectories: false)
        let recovered = Library(root: root)
        precondition(recovered.books.first { $0.id == book.id }?.folder.resolvingSymlinksInPath().path ==
                     book.folder.resolvingSymlinksInPath().path)
        precondition(!FileManager.default.fileExists(atPath: staging.path))
        try recovered.install(refresh)
        let updated = recovered.books.first { $0.id == book.id }!
        precondition(updated.content.chapters.count == 1 && updated.folder.path != book.folder.path)
        precondition(recovered.readingPick?.id == updated.id && recovered.state(for: updated).resumeIndex(in: updated) == 0)
        precondition(recovered.state(for: updated).textHidden)
        precondition(recovered.state(for: updated).sceneID == "lighthouse")
        precondition(recovered.state(for: updated).bookmarks.contains("traveler"))
        precondition(recovered.state(for: updated).imageHidden == true && recovered.state(for: updated).textMode == .summary)
        precondition(recovered.state(for: updated).position(.summary, for: updated.content.chapters[0]) == 0)
        precondition(recovered.state(for: updated).position(.fullText, for: updated.content.chapters[0]) == 0)
        precondition(updated.content.articles.first { $0.kind == "weapon" }?.images.isEmpty == true)
        do {
            try recovered.install(original)
            fatalError("An older snapshot replaced the installed snapshot")
        } catch SnapshotError.older {}
        try recovered.remove(updated)
        let reopened = Library(root: root)
        precondition(reopened.books.map(\.id) == [volume.id] && reopened.feedback.count == 1)
        precondition(FileManager.default.fileExists(atPath: reopened.books[0].folder.appendingPathComponent(shared!.file).path))
        let export = try reopened.feedbackExport()
        defer { try? FileManager.default.removeItem(at: export.deletingLastPathComponent()) }
        precondition(FileManager.default.fileExists(atPath: export.path))
        print("Storylight exporter → Swift: references, independent volumes, spoiler limits, recap modes, legacy state, refresh and feedback passed.")
    }
}
