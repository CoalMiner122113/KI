import Foundation
import SwiftUI

enum ChapterTextMode: String, Codable, CaseIterable {
    case fullText, summary

    var title: String { self == .fullText ? "Full text" : "Summary" }
}

struct ReadingState: Codable {
    var limit: Int = 0
    var textHidden = false
    var chapterID: String?
    var lastReadAt: Date?
    var sceneID: String?
    var paragraph: Int?
    var bookmarks: Set<String> = []
    var imageHidden: Bool?
    var textMode: ChapterTextMode?
    var chapterPositions: [String: ChapterPositions]?

    struct ChapterPositions: Codable {
        var fullText: Int?
        var summary: Int?
    }

    func spoilerLimit(in book: InstalledBook) -> Int {
        max(0, min(limit, book.content.chapters.count - 1))
    }

    func resumeIndex(in book: InstalledBook) -> Int? {
        guard let chapterID, let index = book.content.chapters.firstIndex(where: { $0.id == chapterID }),
              index <= spoilerLimit(in: book) else { return nil }
        return index
    }

    func position(_ mode: ChapterTextMode, for chapter: Snapshot.Chapter) -> Int? {
        let saved = chapterPositions?[chapter.id]
        let legacyMode = chapter.textModes.first
        let legacy = chapterID == chapter.id && mode == legacyMode ? paragraph : nil
        let position = (mode == .summary ? saved?.summary : saved?.fullText) ?? legacy
        guard let position, chapter.blocks(for: mode).indices.contains(position) else { return nil }
        return position
    }

    mutating func savePosition(_ position: Int?, mode: ChapterTextMode, chapterID: String) {
        var positions = chapterPositions ?? [:]
        var chapter = positions[chapterID] ?? ChapterPositions()
        if mode == .summary { chapter.summary = position } else { chapter.fullText = position }
        positions[chapterID] = chapter
        chapterPositions = positions
        if mode == .fullText, self.chapterID == chapterID { paragraph = position }
    }
}

struct InstalledBook: Identifiable {
    let manifest: Manifest
    let content: Snapshot
    let folder: URL

    var id: String { manifest.key }
}

struct FeedbackTarget: Codable, Identifiable {
    let kind: String
    let targetId: String
    let title: String
    var articleId: String? = nil
    var chapter: Int? = nil
    var scope: String? = nil
    var sourceRevision: String? = nil
    var original: String? = nil
    var excerpt: String? = nil
    var assetVersion: Int? = nil
    var id: String { kind + "/" + targetId }

    static func image(_ image: Snapshot.Artwork, articleId: String? = nil) -> Self {
        .init(kind: image.role, targetId: image.targetId ?? image.id, title: image.title,
              articleId: articleId, chapter: image.chapter, scope: image.scope,
              sourceRevision: image.sourceRevision, assetVersion: image.assetVersion)
    }
}

struct Feedback: Codable, Identifiable {
    let id: UUID
    let libraryId: String
    let bookId: String
    let bookTitle: String
    let snapshotId: String
    let snapshotRevision: String
    let target: FeedbackTarget
    let change: String
    let createdAt: Date
}

@MainActor
final class Library: ObservableObject {
    @Published private(set) var books: [InstalledBook] = []
    @Published private(set) var reading: [String: ReadingState] = [:]
    @Published private(set) var feedback: [Feedback] = []
    private let root: URL
    private let files = FileManager.default
    private var feedbackLoadError: Error?

    init(root: URL = URL.applicationSupportDirectory.appendingPathComponent("Storylight", isDirectory: true)) {
        self.root = root
        do {
            try prepareRoot()
            if files.fileExists(atPath: feedbackFile.path) {
                do { feedback = try JSONDecoder().decode([Feedback].self, from: Data(contentsOf: feedbackFile)) }
                catch { feedbackLoadError = error }
            }
            for library in try folders(root) {
                for folder in try folders(library) {
                    do {
                        if let book = try load(folder) {
                            books.append(book)
                            reading[book.id] = readState(folder)
                            clearStaging(folder, keeping: book.folder)
                        } else {
                            clearStaging(folder, keeping: nil)
                        }
                    } catch {
                        // A damaged or unavailable local copy can be replaced by reimporting it.
                        continue
                    }
                }
            }
        } catch {
            // Installation retries root setup and reports any storage error.
        }
    }

    func state(for book: InstalledBook) -> ReadingState { reading[book.id] ?? ReadingState() }

    // Prefer a visible saved place. Older installations have chapter IDs but no timestamps.
    var readingPick: InstalledBook? {
        books.max { a, b in
            let left = state(for: a), right = state(for: b)
            let leftSaved = left.resumeIndex(in: a) != nil
            let rightSaved = right.resumeIndex(in: b) != nil
            if leftSaved != rightSaved { return rightSaved }
            if leftSaved && left.lastReadAt != right.lastReadAt {
                return (left.lastReadAt ?? .distantPast) < (right.lastReadAt ?? .distantPast)
            }
            return a.manifest.exportedAt < b.manifest.exportedAt
        }
    }

    func update(_ book: InstalledBook, _ change: (inout ReadingState) -> Void) {
        var state = state(for: book)
        change(&state)
        reading[book.id] = state
        let target = book.folder.deletingLastPathComponent().appendingPathComponent("reading.json")
        do {
            try JSONEncoder().encode(state).write(to: target, options: .atomic)
        } catch {
            persistenceError = error.localizedDescription
        }
    }

    @Published var persistenceError: String?

    private var feedbackFile: URL { root.appendingPathComponent("feedback.json") }

    func suggest(_ change: String, target: FeedbackTarget, book: InstalledBook) throws {
        if let feedbackLoadError { throw feedbackLoadError }
        let manifest = book.manifest
        let item = Feedback(id: UUID(), libraryId: manifest.libraryId, bookId: manifest.bookId,
                            bookTitle: manifest.title, snapshotId: manifest.snapshotId,
                            snapshotRevision: manifest.sourceRevision, target: target, change: change, createdAt: .now)
        let next = feedback + [item]
        try JSONEncoder().encode(next).write(to: feedbackFile, options: .atomic)
        feedback = next
    }

    func feedbackExport() throws -> URL {
        struct Envelope: Encodable {
            let format = 1
            let suggestions: [Feedback]
        }
        let destination = files.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try files.createDirectory(at: destination, withIntermediateDirectories: true)
        let file = destination.appendingPathComponent("Storylight Feedback.json")
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(Envelope(suggestions: feedback)).write(to: file, options: .atomic)
        return file
    }

    func install(_ archive: SnapshotArchive) throws {
        try prepareRoot()
        let manifest = archive.manifest
        let folder = root.appendingPathComponent(manifest.key, isDirectory: true)
        let before = try? load(folder)
        if let old = before?.manifest {
            if old.sequence > manifest.sequence { throw SnapshotError.older }
            if old.sequence == manifest.sequence {
                guard old.snapshotId == manifest.snapshotId, old.sourceRevision == manifest.sourceRevision,
                      old.files.mapValues(\.sha256) == manifest.files.mapValues(\.sha256) else {
                    throw SnapshotError.conflict
                }
                return
            }
        }
        try files.createDirectory(at: folder, withIntermediateDirectories: true)
        let token = UUID().uuidString
        let target = folder.appendingPathComponent(token, isDirectory: true)
        do {
            try archive.write(to: target)
            try Data(token.utf8).write(to: folder.appendingPathComponent("active"), options: .atomic)
        } catch {
            try? files.removeItem(at: target)
            throw error
        }
        let installed = InstalledBook(manifest: manifest, content: archive.content, folder: target)
        books.removeAll { $0.id == installed.id }
        books.append(installed)
        reading[installed.id] = readState(folder)
        clearStaging(folder, keeping: target)
    }

    func remove(_ book: InstalledBook) throws {
        try files.removeItem(at: book.folder.deletingLastPathComponent())
        books.removeAll { $0.id == book.id }
        reading.removeValue(forKey: book.id)
    }

    private func prepareRoot() throws {
        try files.createDirectory(at: root, withIntermediateDirectories: true,
                                  attributes: [.protectionKey: FileProtectionType.completeUntilFirstUserAuthentication])
        var storage = root
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try storage.setResourceValues(values)
    }

    private func folders(_ directory: URL) throws -> [URL] {
        try files.contentsOfDirectory(at: directory, includingPropertiesForKeys: [.isDirectoryKey],
                                      options: [.skipsHiddenFiles]).filter {
            (try? $0.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true
        }
    }

    private func load(_ folder: URL) throws -> InstalledBook? {
        guard files.fileExists(atPath: folder.appendingPathComponent("active").path) else { return nil }
        let token = try String(contentsOf: folder.appendingPathComponent("active"), encoding: .utf8)
        guard UUID(uuidString: token) != nil else { throw SnapshotError.invalid }
        let snapshot = folder.appendingPathComponent(token, isDirectory: true)
        let decoder = SnapshotArchive.decoder()
        let manifest = try decoder.decode(Manifest.self, from: Data(contentsOf: snapshot.appendingPathComponent("manifest.json")))
        let content = try decoder.decode(Snapshot.self, from: Data(contentsOf: snapshot.appendingPathComponent("content.json")))
        return InstalledBook(manifest: manifest, content: content, folder: snapshot)
    }

    private func readState(_ folder: URL) -> ReadingState {
        let target = folder.appendingPathComponent("reading.json")
        return (try? JSONDecoder().decode(ReadingState.self, from: Data(contentsOf: target))) ?? ReadingState()
    }

    private func clearStaging(_ folder: URL, keeping active: URL?) {
        for other in (try? folders(folder)) ?? []
        where other.lastPathComponent != active?.lastPathComponent && UUID(uuidString: other.lastPathComponent) != nil {
            try? files.removeItem(at: other)
        }
    }
}
