import Foundation
import Security
import SwiftUI

struct Enrollment: Codable {
    let address: URL
    let token: String

    init(address rawAddress: String, token rawToken: String) throws {
        let token = rawToken.trimmingCharacters(in: .whitespacesAndNewlines)
        guard token.range(of: "^[A-Za-z0-9_-]{43}$", options: .regularExpression) != nil else {
            throw LearningError.invalidToken
        }
        guard let address = URL(string: rawAddress.trimmingCharacters(in: .whitespacesAndNewlines)),
              let host = address.host(), !host.isEmpty, address.user == nil, address.password == nil,
              address.query == nil, address.fragment == nil, address.path.isEmpty || address.path == "/" else {
            throw LearningError.invalidAddress
        }
        #if targetEnvironment(simulator)
        let isLoopback = ["localhost", "127.0.0.1"].contains(host) && address.scheme == "http"
        #else
        let isLoopback = false
        #endif
        guard address.scheme == "https" || isLoopback else { throw LearningError.invalidAddress }
        self.address = address
        self.token = token
    }

    private static let query: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "local.ki.learning-companion",
        kSecAttrAccount as String: "mac-enrollment",
    ]

    static func load() throws -> Self? {
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query.merging([kSecReturnData as String: true]) { _, other in other } as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data else { throw LearningError.credentials(status) }
        return try JSONDecoder().decode(Self.self, from: data)
    }

    func save() throws {
        let attributes: [String: Any] = [
            kSecValueData as String: try JSONEncoder().encode(self),
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
        ]
        var status = SecItemUpdate(Self.query as CFDictionary, attributes as CFDictionary)
        if status == errSecItemNotFound {
            status = SecItemAdd(Self.query.merging(attributes) { _, other in other } as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw LearningError.credentials(status) }
    }

    static func remove() throws {
        let status = SecItemDelete(query as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw LearningError.credentials(status) }
    }
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@MainActor
final class LearningStore: ObservableObject {
    private struct Cache: Codable {
        var library: String?
        var courses: [CourseSummary] = []
        var installed: [LearningModule] = []
        var history: [LearningModule] = []
        var journal = StudyJournal()
    }

    private struct SyncRequest: Encodable { let library: String; let after: Int; let events: [StudyEvent] }
    private struct ServerError: Decodable { let error: String }
    private struct IssueStatus: Decodable { let id: String; let phase: String; let finding: String? }
    private struct Issues: Decodable { let issues: [IssueStatus] }

    @Published private var cache = Cache()
    @Published private(set) var enrollment: Enrollment?
    @Published private(set) var enrollmentError: String?
    @Published private(set) var syncStatus = "Offline library"
    @Published private(set) var syncing = false
    @Published private(set) var downloading = false
    @Published private var issueStatuses: [String: IssueStatus] = [:]
    @Published var error: String?
    private var storageError: Error?
    private var enrolling = false
    private let file: URL
    private let session = URLSession(configuration: .ephemeral, delegate: NoRedirects(), delegateQueue: nil)

    init(directory: URL = .applicationSupportDirectory.appending(path: "KI Learning", directoryHint: .isDirectory)) {
        file = directory.appending(path: "Library.json")
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            var excluded = directory
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try excluded.setResourceValues(values)
            if FileManager.default.fileExists(atPath: file.path) {
                cache = try JSONDecoder().decode(Cache.self, from: Data(contentsOf: file))
            }
        } catch {
            storageError = error
            self.error = error.localizedDescription
        }
        do { enrollment = try Enrollment.load() }
        catch { enrollmentError = error.localizedDescription }
    }

    var courses: [CourseSummary] { cache.courses }
    var journal: StudyJournal { cache.journal }
    var pending: Int { journal.pending.count }
    var downloads: [LearningModule] { cache.installed }

    func installed(_ key: ModuleKey) -> LearningModule? { cache.installed.first { $0.key == key } }

    func package(_ key: ModuleKey, revision: Int) -> LearningModule? {
        if let item = installed(key), item.revision == revision { return item }
        return cache.history.first { $0.key == key && $0.revision == revision }
    }

    func summary(_ key: ModuleKey) -> ModuleSummary? {
        courses.first { $0.id == key.course }?.modules.first { $0.module == key.module }
    }

    func issueStatus(_ id: String) -> String {
        guard let issue = issueStatuses[id] else { return "Saved on iPhone for sync" }
        let label = switch issue.phase {
        case "corrected": "Corrected"
        case "reviewed": "Reviewed"
        case "superseded": "Superseded by a newer revision"
        case "blocked": "Review needs a retry on the Mac"
        default: "Mac review pending"
        }
        return [label, issue.finding].compactMap { $0 }.joined(separator: " · ")
    }

    func due(_ module: LearningModule, card: LearningModule.Card) -> Date { journal.due(module, card: card) }

    private func persist(_ next: Cache) throws {
        if let storageError { throw storageError }
        try JSONEncoder().encode(next).write(to: file, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
        cache = next
    }

    func enroll(address: String, token: String) async throws {
        guard !enrolling, !syncing, !downloading else { return }
        enrolling = true
        defer { enrolling = false }
        let candidate = try Enrollment(address: address, token: token)
        let catalog: CourseCatalog = try await request("catalog", enrollment: candidate)
        try updateCatalog(catalog)
        try candidate.save()
        enrollment = candidate
        enrollmentError = nil
        enrolling = false
        await sync()
    }

    func disconnect() throws {
        try Enrollment.remove()
        enrollment = nil
        syncStatus = "Offline library"
    }

    func record(_ module: LearningModule, _ kind: StudyEvent.Kind, item: String, value: StudyValue) throws {
        let event = StudyEvent(id: UUID().uuidString.lowercased().replacingOccurrences(of: "-", with: ""),
                               course: module.course, module: module.module, revision: module.revision,
                               time: Int64(Date().timeIntervalSince1970 * 1000), kind: kind, item: item, value: value)
        var next = cache
        next.journal.pending.append(event)
        try persist(next)
        if enrollment != nil { Task { await sync(refreshCatalog: false) } }
    }

    func remove(_ module: LearningModule) throws {
        var next = cache
        if next.journal.activity.contains(where: { $0.key == module.key && $0.revision == module.revision && $0.kind == .quiz }) {
            retain(module, in: &next)
        }
        next.installed.removeAll { $0.key == module.key }
        try persist(next)
    }

    func download(_ course: CourseSummary, modules: [ModuleSummary]) async {
        guard !downloading, let enrollment else { return }
        downloading = true
        defer { downloading = false }
        do {
            var staged: [LearningModule] = []
            for summary in modules {
                let key = ModuleKey(course: course.id, module: summary.module)
                if installed(key)?.revision == summary.revision { continue }
                staged.append(try await retrieve(key, revision: summary.revision, using: enrollment))
            }
            var next = cache
            for package in staged {
                if let old = next.installed.first(where: { $0.key == package.key }) {
                    retain(old, in: &next)
                }
                next.installed.removeAll { $0.key == package.key }
                next.installed.append(package)
            }
            try persist(next)
        } catch { report(error) }
    }

    func sync(refreshCatalog: Bool = true) async {
        guard !syncing, !enrolling, let enrollment, let library = cache.library else { return }
        syncing = true
        defer { syncing = false }
        do {
            var more: Bool
            repeat {
                let sent = Array(cache.journal.pending.prefix(50))
                let page: SyncPage = try await request("sync", enrollment: enrollment,
                    body: SyncRequest(library: library, after: cache.journal.cursor, events: sent))
                try Task.checkCancellation()
                guard page.library == library else { throw LearningError.differentLibrary }
                var next = cache
                next.journal.merge(page, sent: sent)
                try persist(next)
                more = page.more || !next.journal.pending.isEmpty
            } while more
            if refreshCatalog {
                let catalog: CourseCatalog = try await request("catalog", enrollment: enrollment)
                try updateCatalog(catalog)
                let issues: Issues = try await request("issues", enrollment: enrollment)
                issueStatuses = Dictionary(issues.issues.map { ($0.id, $0) }, uniquingKeysWith: { _, newer in newer })
            }
            syncStatus = "Synced with Mac"
        } catch where Task.isCancelled {
            return
        } catch {
            syncStatus = "Mac unavailable · \(pending) pending"
            if let failure = error as? LearningError { syncStatus = failure.localizedDescription + " · \(pending) pending" }
        }
    }

    func retrieveHistory(_ event: StudyEvent) async {
        guard package(event.key, revision: event.revision) == nil, let enrollment else { return }
        do {
            let module = try await retrieve(event.key, revision: event.revision, using: enrollment)
            var next = cache
            retain(module, in: &next)
            try persist(next)
        } catch {
            // Existing attempt metadata and any downloaded revisions are usable offline.
        }
    }

    func report(_ error: Error) { self.error = error.localizedDescription }

    private func updateCatalog(_ result: CourseCatalog) throws {
        guard result.format == 1 else { throw LearningError.invalidModule }
        guard cache.library == nil || cache.library == result.library else { throw LearningError.differentLibrary }
        var next = cache
        next.library = result.library
        next.courses = result.courses
        try persist(next)
    }

    private func retain(_ module: LearningModule, in next: inout Cache) {
        if !next.history.contains(where: { $0.key == module.key && $0.revision == module.revision }) {
            next.history.append(module)
        }
    }

    private func retrieve(_ key: ModuleKey, revision: Int, using enrollment: Enrollment) async throws -> LearningModule {
        let result: LearningModule = try await request("module/\(key.course)/\(key.module)/\(revision)", enrollment: enrollment)
        try result.validate(expected: key, revision: revision)
        return result
    }

    private func request<Result: Decodable>(_ path: String, enrollment: Enrollment,
                                             body: (some Encodable)?) async throws -> Result {
        var request = URLRequest(url: enrollment.address.appending(path: "learning-device/v1/\(path)"), timeoutInterval: 10)
        request.setValue("Bearer " + enrollment.token, forHTTPHeaderField: "Authorization")
        if let body {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(body)
        }
        let (bytes, response) = try await session.bytes(for: request)
        guard let response = response as? HTTPURLResponse else { throw LearningError.invalidModule }
        var data = Data()
        for try await byte in bytes {
            if data.count >= 2 * 1024 * 1024 { throw LearningError.invalidModule }
            data.append(byte)
        }
        guard response.statusCode == 200 else {
            let error = try? JSONDecoder().decode(ServerError.self, from: data)
            throw LearningError.network(error?.error ?? "The Mac rejected the request.")
        }
        return try JSONDecoder().decode(Result.self, from: data)
    }

    private func request<Result: Decodable>(_ path: String, enrollment: Enrollment) async throws -> Result {
        try await request(path, enrollment: enrollment, body: Optional<SyncRequest>.none)
    }
}
