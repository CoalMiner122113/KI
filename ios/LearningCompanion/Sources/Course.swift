import Foundation

enum LearningError: LocalizedError {
    case invalidModule, invalidAddress, invalidToken, differentLibrary, credentials(OSStatus), network(String)

    var errorDescription: String? {
        switch self {
        case .invalidModule: "The Mac sent an unsupported or incomplete learning package."
        case .invalidAddress: "Enter the private HTTPS address of your KI Mac."
        case .invalidToken: "Enter the enrollment token from KI Learning on your Mac."
        case .differentLibrary: "This Mac has a different learning library from the one saved on this phone."
        case .credentials(let code): "The device could not save or load enrollment (\(code))."
        case .network(let message): message
        }
    }
}

struct CourseCatalog: Codable {
    let format: Int
    let library: String
    let courses: [CourseSummary]
}

struct CourseSummary: Codable, Identifiable {
    let id: String
    let title: String
    let modules: [ModuleSummary]
}

struct ModuleSummary: Codable, Identifiable {
    let module: Int
    let revision: Int
    let title: String
    let objective: String
    let minutes: Int
    let correction: String?
    let warning: String?
    let quiz: [String]
    var id: Int { module }
}

struct ModuleKey: Codable, Hashable {
    let course: String
    let module: Int
}

struct LearningModule: Codable {
    struct Section: Codable { let title: String; let text: String }
    struct Source: Codable { let title: String; let url: URL; let note: String }
    struct Card: Codable, Identifiable { let id: String; let front: String; let back: String }
    struct Question: Codable, Identifiable {
        let id: String
        let prompt: String
        let choices: [String]
        let correct: Int
        let explanation: String
        let section: Int
    }
    struct Visual: Codable {
        enum Kind: String, Codable { case steps, compare, match }
        struct Entry: Codable { let label: String; let detail: String; let value: Double? }
        let kind: Kind
        let title: String
        let intro: String
        let entries: [Entry]
    }

    let format: Int
    let course: String
    let module: Int
    let revision: Int
    let title: String
    let objective: String
    let prerequisite: String
    let minutes: Int
    let sections: [Section]
    let sources: [Source]
    let visual: Visual?
    let cards: [Card]
    let quiz: [Question]
    let correction: String?
    let review: [String]?

    var key: ModuleKey { ModuleKey(course: course, module: module) }

    func validate(expected: ModuleKey, revision expectedRevision: Int) throws {
        guard format == 1, key == expected, revision == expectedRevision, revision > 0,
              (0...7).contains(module), (10...15).contains(minutes),
              (2...6).contains(sections.count), (2...8).contains(cards.count),
              (2...8).contains(quiz.count), Set(cards.map(\.id)).count == cards.count,
              Set(quiz.map(\.id)).count == quiz.count, sources.allSatisfy({ $0.url.scheme == "https" }),
              quiz.allSatisfy({ (2...5).contains($0.choices.count) && $0.choices.indices.contains($0.correct)
                  && sections.indices.contains($0.section) }) else { throw LearningError.invalidModule }
        if let visual {
            guard (2...6).contains(visual.entries.count),
                  Set(visual.entries.map(\.label)).count == visual.entries.count,
                  visual.kind != .match || Set(visual.entries.map(\.detail)).count == visual.entries.count,
                  visual.kind != .compare || visual.entries.allSatisfy({
                      (0...1_000_000_000_000).contains($0.value ?? -1)
                  }) else { throw LearningError.invalidModule }
        }
    }
}

enum StudyPage: String, CaseIterable, Identifiable {
    case lesson, visual, quiz, cards, history
    var id: String { rawValue }

    var title: String {
        switch self {
        case .lesson: "Lesson"
        case .visual: "Exercise"
        case .quiz: "Quiz"
        case .cards: "Flashcards"
        case .history: "History"
        }
    }
}

enum StudyValue: Codable {
    case number(Int)
    case text(String)

    init(from decoder: Decoder) throws {
        let value = try decoder.singleValueContainer()
        if let number = try? value.decode(Int.self) { self = .number(number) }
        else { self = .text(try value.decode(String.self)) }
    }

    func encode(to encoder: Encoder) throws {
        var value = encoder.singleValueContainer()
        switch self {
        case .number(let number): try value.encode(number)
        case .text(let text): try value.encode(text)
        }
    }

    var number: Int? {
        if case .number(let number) = self { return number }
        return nil
    }
}

struct StudyEvent: Codable, Identifiable {
    enum Kind: String, Codable { case resume, card, quiz, issue }

    let id: String
    let course: String
    let module: Int
    let revision: Int
    let time: Int64
    let kind: Kind
    let item: String
    let value: StudyValue

    var key: ModuleKey { ModuleKey(course: course, module: module) }
    var date: Date { Date(timeIntervalSince1970: Double(time) / 1000) }

    static func ordered(_ a: Self, _ b: Self) -> Bool {
        a.time == b.time ? a.id < b.id : a.time < b.time
    }
}

struct StudyJournal: Codable {
    var cursor = 0
    var events: [StudyEvent] = []
    var pending: [StudyEvent] = []

    var activity: [StudyEvent] {
        var merged = Dictionary(events.map { ($0.id, $0) }, uniquingKeysWith: { _, newer in newer })
        for event in pending { merged[event.id] = event }
        return merged.values.sorted(by: StudyEvent.ordered)
    }

    mutating func merge(_ page: SyncPage, sent: [StudyEvent]) {
        let known = Dictionary(events.map { ($0.id, $0) }, uniquingKeysWith: { _, newer in newer })
        var merged = known
        for event in sent where merged[event.id] == nil { merged[event.id] = event }
        for event in page.events { merged[event.id] = event }
        events = Array(merged.values)
        let acknowledged = Set(sent.map(\.id))
        pending.removeAll { acknowledged.contains($0.id) }
        cursor = page.cursor
    }

    func due(_ module: LearningModule, card: LearningModule.Card) -> Date {
        let intervals: [TimeInterval] = [1, 2, 4, 7]
        guard let event = activity.last(where: {
            $0.key == module.key && $0.kind == .card && $0.item == card.id
        }), let rating = event.value.number, intervals.indices.contains(rating) else { return .distantPast }
        return event.date.addingTimeInterval(intervals[rating] * 86400)
    }
}

struct SyncPage: Codable {
    let library: String
    let cursor: Int
    let more: Bool
    let events: [StudyEvent]
}
