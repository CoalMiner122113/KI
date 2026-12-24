import CryptoKit
import Foundation

enum SnapshotError: LocalizedError {
    case invalid, size, version, older, conflict

    var errorDescription: String? {
        switch self {
        case .invalid: "The file is not a valid Storylight snapshot."
        case .size: "This snapshot exceeds the app’s size limit. Export fewer chapters on the Mac."
        case .version: "This snapshot needs a compatible version of Storylight Companion."
        case .older: "An updated snapshot for this book is already installed."
        case .conflict: "A different snapshot has this export sequence. Export the book again on the Mac."
        }
    }
}

struct Manifest: Codable {
    struct Collection: Codable {
        let id: String
        let title: String
        let order: Int
    }

    struct File: Codable {
        let type: String
        let bytes: Int
        let sha256: String
    }

    let format: Int
    let libraryId: String
    let bookId: String
    let snapshotId: String
    let sequence: Int
    let exportedAt: Date
    let sourceRevision: String
    let title: String
    let collection: Collection?
    let worldCoverage: Int
    let recapCoverage: Int
    let files: [String: File]

    var key: String { "\(libraryId)/\(bookId)" }
}

struct Snapshot: Codable {
    struct Artwork: Codable, Identifiable {
        let id: String
        let role: String
        let chapter: Int
        let title: String
        let file: String
        let sourceRevision: String
        let scope: String
        let targetId: String?
        let assetVersion: Int?
        let description: String?
    }

    struct Chapter: Codable, Identifiable {
        let id: String
        let title: String
        let recap: String?
        let text: String?
        let scenes: [Artwork]

        func blocks(for mode: ChapterTextMode) -> [String] {
            let content = mode == .fullText ? text : recap
            return (content ?? "").components(separatedBy: "\n\n").filter {
                !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            }
        }

        var textModes: [ChapterTextMode] {
            ChapterTextMode.allCases.filter { !blocks(for: $0).isEmpty }
        }
    }

    struct Evidence: Codable {
        let quote: String
        let origin: String
    }

    struct Fact: Codable {
        let key: String
        let category: String
        let subject: String
        let value: String
        let operation: String
        let evidence: Evidence?
    }

    struct Event: Codable {
        let chapter: Int
        let name: String
        let aliases: [String]
        let presence: String?
        let facts: [Fact]
    }

    struct Article: Codable, Identifiable {
        let id: String
        let kind: String
        let events: [Event]
        let images: [Artwork]

        func view(through limit: Int) -> VisibleArticle? {
            let visible = events.prefix { $0.chapter <= limit }
            guard let latest = visible.last else { return nil }
            var facts: [String: ArticleFact] = [:]
            var names = Set<String>()
            var appearances = Set<Int>()
            var changes: [ArticleFact] = []
            for event in visible {
                names.formUnion(event.aliases)
                names.insert(event.name)
                if event.presence == "present" { appearances.insert(event.chapter) }
                for fact in event.facts {
                    let item = ArticleFact(fact: fact, chapter: event.chapter)
                    if ["equipment", "owner"].contains(fact.category) || kind != "character" {
                        changes.append(item)
                    }
                    if fact.operation == "remove" {
                        facts.removeValue(forKey: fact.key)
                    } else {
                        facts[fact.key] = item
                    }
                }
            }
            names.remove(latest.name)
            return VisibleArticle(
                id: id, kind: kind, name: latest.name, aliases: names.sorted(),
                facts: facts.values.sorted { $0.id < $1.id }, appearances: appearances.sorted(),
                images: images.filter { $0.chapter <= limit }, changes: changes
            )
        }
    }

    struct ArticleFact: Identifiable {
        let fact: Fact
        let chapter: Int
        var id: String { fact.key }
    }

    struct VisibleArticle: Identifiable {
        let id: String
        let kind: String
        let name: String
        let aliases: [String]
        let facts: [ArticleFact]
        let appearances: [Int]
        let images: [Artwork]
        let changes: [ArticleFact]

        func matches(_ query: String) -> Bool {
            query.isEmpty || ([name] + aliases).contains { $0.localizedStandardContains(query) }
        }
    }

    let chapters: [Chapter]
    let articles: [Article]

    func validate(using manifest: Manifest) throws {
        guard !chapters.isEmpty, chapters.count <= 2000,
              (0...chapters.count).contains(manifest.worldCoverage),
              manifest.recapCoverage == chapters.filter({ $0.recap != nil }).count,
              Set(chapters.map(\.id)).count == chapters.count,
              Set(articles.map(\.id)).count == articles.count else { throw SnapshotError.invalid }

        func check(_ image: Artwork, role: String) throws {
            guard image.role == role, chapters.indices.contains(image.chapter),
                  let asset = manifest.files[image.file], asset.type.hasPrefix("image/") else {
                throw SnapshotError.invalid
            }
        }

        for (index, chapter) in chapters.enumerated() {
            guard Set(chapter.scenes.map(\.id)).count == chapter.scenes.count else { throw SnapshotError.invalid }
            for image in chapter.scenes {
                try check(image, role: "scene")
                guard image.chapter == index else { throw SnapshotError.invalid }
            }
        }

        for article in articles {
            guard !article.events.isEmpty, ["character", "weapon", "armor"].contains(article.kind) else {
                throw SnapshotError.invalid
            }
            var previous = 0
            for event in article.events {
                guard event.chapter >= previous, event.chapter < manifest.worldCoverage else {
                    throw SnapshotError.invalid
                }
                previous = event.chapter
            }
            for image in article.images { try check(image, role: "reference") }
        }
    }
}

struct SnapshotArchive {
    static let maximumBytes = 256 * 1024 * 1024
    static let maximumEntry = 24 * 1024 * 1024
    private let data: Data
    private let ranges: [String: Range<Int>]
    let manifest: Manifest
    let content: Snapshot

    init(url: URL) throws {
        let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
        guard size <= Self.maximumBytes else { throw SnapshotError.size }
        let bytes = try Data(contentsOf: url, options: .mappedIfSafe)
        guard bytes.count <= Self.maximumBytes else { throw SnapshotError.size }
        let entries = try StoredZIP(bytes).entries()
        guard let manifestRange = entries["manifest.json"], let contentRange = entries["content.json"] else {
            throw SnapshotError.invalid
        }
        let decoder = Self.decoder()
        let header = try decoder.decode(Manifest.self, from: bytes.subdata(in: manifestRange))
        guard header.format == 1 else { throw SnapshotError.version }
        let identifiers = [header.libraryId, header.bookId, header.snapshotId]
        guard identifiers.allSatisfy({ Self.matches($0, #"[a-z0-9][a-z0-9-]{0,100}"#) }),
              header.sequence > 0, !header.title.isEmpty, entries.count == header.files.count + 1 else {
            throw SnapshotError.invalid
        }
        for (name, descriptor) in header.files {
            guard let range = entries[name], name != "manifest.json",
                  descriptor.bytes == range.count, Self.mediaType(name) == descriptor.type,
                  Self.digest(bytes.subdata(in: range)) == descriptor.sha256 else { throw SnapshotError.invalid }
        }
        let body = try decoder.decode(Snapshot.self, from: bytes.subdata(in: contentRange))
        try body.validate(using: header)
        data = bytes
        ranges = entries
        manifest = header
        content = body
    }

    func write(to directory: URL) throws {
        for (name, range) in ranges {
            let target = directory.appendingPathComponent(name)
            try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
            try data.subdata(in: range).write(to: target)
        }
    }

    static func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { value in
            let original = try value.singleValueContainer().decode(String.self)
            if let date = try? Date.ISO8601FormatStyle(includingFractionalSeconds: true).parse(original) { return date }
            return try Date.ISO8601FormatStyle().parse(original)
        }
        return decoder
    }

    private static func matches(_ value: String, _ pattern: String) -> Bool {
        value.range(of: "^" + pattern + "$", options: .regularExpression) == value.startIndex..<value.endIndex
    }

    private static func mediaType(_ name: String) -> String? {
        if name == "content.json" { return "application/json" }
        guard matches(name, #"images/[a-f0-9]{64}\.(png|jpg|webp)"#) else { return nil }
        if name.hasSuffix(".png") { return "image/png" }
        if name.hasSuffix(".jpg") { return "image/jpeg" }
        return "image/webp"
    }

    private static func digest(_ bytes: Data) -> String {
        SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
    }
}

// Format v1 uses stored entries. Parse the ZIP directory, then verify that each
// entry matches its local header and that the archive contains only those entries.
private struct StoredZIP {
    let bytes: Data

    init(_ bytes: Data) { self.bytes = bytes }

    private func number(_ offset: Int, _ length: Int) -> Int {
        (0..<length).reduce(0) { $0 | (Int(bytes[offset + $1]) << (8 * $1)) }
    }

    func entries() throws -> [String: Range<Int>] {
        guard bytes.count >= 22 else { throw SnapshotError.invalid }
        let footer = bytes.count - 22
        guard number(footer, 4) == 0x06054b50, number(footer + 4, 4) == 0, number(footer + 20, 2) == 0 else {
            throw SnapshotError.invalid
        }
        let count = number(footer + 10, 2)
        let directory = number(footer + 16, 4)
        guard (2...4096).contains(count), number(footer + 8, 2) == count, directory <= footer,
              directory + number(footer + 12, 4) == footer else { throw SnapshotError.invalid }

        var result: [String: Range<Int>] = [:]
        var local = 0
        var cursor = directory
        for _ in 0..<count {
            guard cursor + 46 <= footer, number(cursor, 4) == 0x02014b50,
                  number(cursor + 8, 4) == 0, number(cursor + 34, 2) == 0,
                  number(cursor + 42, 4) == local else { throw SnapshotError.invalid }
            let mode = (number(cursor + 38, 4) >> 16) & 0xf000
            let length = number(cursor + 24, 4)
            let nameCount = number(cursor + 28, 2)
            let nameStart = cursor + 46
            let nameEnd = nameStart + nameCount
            let next = nameEnd + number(cursor + 30, 2) + number(cursor + 32, 2)
            guard next <= footer, (1...128).contains(nameCount), mode == 0 || mode == 0x8000,
                  length == number(cursor + 20, 4), local + 30 <= directory,
                  number(local, 4) == 0x04034b50, number(local + 6, 4) == 0,
                  number(local + 14, 4) == number(cursor + 16, 4),
                  number(local + 18, 4) == length, number(local + 22, 4) == length,
                  number(local + 26, 2) == nameCount else { throw SnapshotError.invalid }
            guard (1...SnapshotArchive.maximumEntry).contains(length) else { throw SnapshotError.size }
            let localName = local + 30
            let start = localName + nameCount + number(local + 28, 2)
            let end = start + length
            guard end <= directory, bytes[localName..<(localName + nameCount)] == bytes[nameStart..<nameEnd],
                  let name = String(data: bytes.subdata(in: nameStart..<nameEnd), encoding: .ascii),
                  result[name] == nil else { throw SnapshotError.invalid }
            result[name] = start..<end
            local = end
            cursor = next
        }
        guard cursor == footer, local == directory else { throw SnapshotError.invalid }
        return result
    }
}
