import Foundation

enum WishlistError: LocalizedError {
    case invalidLink, unavailableStorage, cloudAccountUnavailable, differentCloudAccount, invalidChange
    case missingList, archivedList, missingTitle, missingItemName, duplicateItem, missingItem

    var errorDescription: String? {
        switch self {
        case .invalidLink: "Enter a valid http or https link."
        case .unavailableStorage: "Wishlist storage is unavailable. Check the app’s signing setup."
        case .cloudAccountUnavailable: "Sign in to iCloud to sync your wishlist."
        case .differentCloudAccount: "Sign in to the original iCloud account to resume sync."
        case .invalidChange: "A wishlist change could not be read."
        case .missingList: "That wishlist is no longer available."
        case .archivedList: "Restore this wishlist before changing its links."
        case .missingTitle: "Enter a wishlist name."
        case .missingItemName: "Enter an item name or add a link."
        case .duplicateItem: "This link is already in this wishlist."
        case .missingItem: "This item is no longer in the wishlist."
        }
    }
}

struct WishlistList: Codable, Equatable, Identifiable, Sendable {
    static let personalID = UUID(uuid: (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1))
    static let personal = Self(id: personalID, title: "My Wishlist", recipient: nil, description: nil,
                               createdAt: .distantPast, updatedAt: .distantPast, archivedAt: nil, revision: 0)

    let id: UUID
    var title: String
    var recipient: String?
    var description: String?
    let createdAt: Date
    var updatedAt: Date
    var archivedAt: Date?
    var revision: Int

    var destinationTitle: String {
        if let recipient { return "\(recipient) · \(title)" }
        return title
    }
}

struct WishlistLink: Codable, Equatable, Identifiable, Sendable {
    let id: UUID
    let title: String
    let url: URL?
    let description: String?
    private let itemID: UUID?
    let addedAt: Date
    private let listID: UUID?

    init(url: URL?, title: String = "", description: String = "", id: UUID = UUID(), addedAt: Date = .now,
         listID: UUID = WishlistList.personalID, itemID: UUID? = nil) {
        self.id = id
        let name = title.split(whereSeparator: \.isWhitespace).joined(separator: " ")
        self.title = name.isEmpty ? (url.map(Self.defaultTitle) ?? "") : String(name.prefix(240))
        let details = description.trimmingCharacters(in: .whitespacesAndNewlines)
        self.description = details.isEmpty ? nil : String(details.prefix(4_000))
        self.itemID = itemID
        self.url = url
        self.addedAt = addedAt
        self.listID = listID
    }

    var owningListID: UUID { listID ?? WishlistList.personalID }

    var stableID: UUID { itemID ?? id }
    var host: String? { url.flatMap { $0.host() ?? $0.absoluteString } }

    var duplicateKey: String {
        guard let url else { return stableID.uuidString }
        guard var parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else {
            return url.absoluteString
        }
        parts.scheme = parts.scheme?.lowercased()
        parts.host = parts.host?.lowercased()
        if (parts.scheme == "https" && parts.port == 443) || (parts.scheme == "http" && parts.port == 80) {
            parts.port = nil
        }
        if parts.path.isEmpty { parts.path = "/" }
        parts.fragment = nil
        return parts.string ?? url.absoluteString
    }

    static func parseURL(_ input: String) -> URL? {
        let value = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty, value.utf8.count <= 16_384,
              !value.contains(where: \.isWhitespace),
              let parts = URLComponents(string: value),
              let scheme = parts.scheme?.lowercased(), ["http", "https"].contains(scheme),
              let host = parts.host, !host.isEmpty, parts.user == nil, parts.password == nil else {
            return nil
        }
        return parts.url
    }

    static func fromSharedText(_ text: String) -> (url: URL, title: String)? {
        if let url = parseURL(text) { return (url, "") }
        guard let detector = try? NSDataDetector(types: NSTextCheckingResult.CheckingType.link.rawValue) else {
            return nil
        }
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        for match in detector.matches(in: text, range: range) {
            guard let matchedURL = match.url,
                  let url = parseURL(matchedURL.absoluteString),
                  let matchRange = Range(match.range, in: text),
                  text[matchRange].lowercased().hasPrefix("http") else { continue }
            let precedingText = text[..<matchRange.lowerBound]
            let title = precedingText.trimmingCharacters(in: .whitespacesAndNewlines)
                .split(whereSeparator: \.isNewline).first.map(String.init) ?? ""
            return (url, title)
        }
        return nil
    }

    private static func defaultTitle(for url: URL) -> String {
        let host = url.host() ?? url.absoluteString
        let cleanHost = host.hasPrefix("www.") ? String(host.dropFirst(4)) : host
        let productSlug = url.pathComponents.dropFirst().first ?? ""
        if productSlug.contains("-") {
            return String(productSlug.replacingOccurrences(of: "-", with: " ").prefix(240))
        }
        return String(cleanHost.prefix(240))
    }

    static func export(_ items: [Self], heading: Bool = true, title: String = "Wishlist") -> String {
        let body = items.map {
            [$0.title, $0.description, $0.url?.absoluteString].compactMap { $0 }.joined(separator: "\n")
        }.joined(separator: "\n\n")
        return heading ? title + "\n\n" + body : body
    }
}

struct WishlistChange: Codable, Equatable, Sendable {
    let id: UUID
    let addition: WishlistLink?
    let removedIDs: [UUID]
    let list: WishlistList?

    init(adding link: WishlistLink, removing ids: [UUID] = []) {
        id = link.id
        addition = link
        removedIDs = ids
        list = nil
    }

    init(removing ids: [UUID]) {
        id = UUID()
        addition = nil
        removedIDs = ids
        list = nil
    }

    init(updating list: WishlistList) {
        id = UUID()
        addition = nil
        removedIDs = []
        self.list = list
    }

    func validate() throws {
        if let list {
            guard addition == nil, removedIDs.isEmpty, list.revision > 0,
                  !list.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                throw WishlistError.invalidChange
            }
        } else if let addition {
            guard id == addition.id, !removedIDs.contains(id),
                  !addition.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  addition.url.map({ WishlistLink.parseURL($0.absoluteString) != nil }) ?? true else {
                throw WishlistError.invalidChange
            }
        } else if removedIDs.isEmpty {
            throw WishlistError.invalidChange
        }
    }
}

struct WishlistLibrary: Sendable {
    let lists: [WishlistList]
    private let links: [UUID: [WishlistLink]]

    init(changes: [WishlistChange] = []) {
        var latest: [UUID: WishlistChange] = [:]
        for change in changes {
            guard let list = change.list else { continue }
            if let existing = latest[list.id], let revision = existing.list?.revision {
                guard list.revision > revision ||
                        (list.revision == revision && change.id.uuidString > existing.id.uuidString) else {
                    continue
                }
            }
            latest[list.id] = change
        }
        var byID = latest.compactMapValues(\.list)
        if byID[WishlistList.personalID] == nil { byID[WishlistList.personalID] = .personal }
        lists = byID.values.sorted {
            let order = $0.destinationTitle.localizedStandardCompare($1.destinationTitle)
            return order == .orderedSame ? $0.id.uuidString < $1.id.uuidString : order == .orderedAscending
        }
        let removed = Set(changes.flatMap(\.removedIDs))
        let active = changes.compactMap(\.addition).filter { !removed.contains($0.id) }.sorted {
            if $0.addedAt != $1.addedAt { return $0.addedAt > $1.addedAt }
            return $0.id.uuidString > $1.id.uuidString
        }
        links = Dictionary(grouping: active, by: \.owningListID)
    }

    var activeLists: [WishlistList] { lists.filter { $0.archivedAt == nil } }

    func list(_ id: UUID) -> WishlistList? { lists.first { $0.id == id } }

    func items(in id: UUID) -> [WishlistLink] {
        var displayed: Set<String> = []
        var identities: Set<UUID> = []
        return links[id, default: []].filter {
            identities.insert($0.stableID).inserted && displayed.insert($0.duplicateKey).inserted
        }
    }

    func matches(_ item: WishlistLink, in id: UUID) -> [WishlistLink] {
        links[id, default: []].filter { $0.stableID == item.stableID || $0.duplicateKey == item.duplicateKey }
    }

    func activeList(_ id: UUID) throws -> WishlistList {
        guard let list = list(id) else { throw WishlistError.missingList }
        guard list.archivedAt == nil else { throw WishlistError.archivedList }
        return list
    }
}

struct WishlistStore: Sendable {
    static let group = "group.ki.wishlist.companion"
    let directory: URL

    static func installed() throws -> Self {
        let manager = FileManager.default
        #if os(iOS)
        guard let root = manager.containerURL(forSecurityApplicationGroupIdentifier: group) else {
            throw WishlistError.unavailableStorage
        }
        #else
        let root = try manager.url(for: .applicationSupportDirectory, in: .userDomainMask,
                                   appropriateFor: nil, create: true)
        #endif
        return try Self(directory: root.appending(path: "Wishlist-v1", directoryHint: .isDirectory))
    }

    init(directory: URL) throws {
        self.directory = directory
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
    }

    func changes() throws -> [WishlistChange] {
        try FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "wish" }
            .map { file in
                let change = try JSONDecoder().decode(WishlistChange.self, from: Data(contentsOf: file))
                try change.validate()
                guard file.deletingPathExtension().lastPathComponent == change.id.uuidString else {
                    throw WishlistError.invalidChange
                }
                return change
            }
    }

    func library() throws -> WishlistLibrary { try WishlistLibrary(changes: changes()) }

    func items(in id: UUID = WishlistList.personalID) throws -> [WishlistLink] {
        try library().items(in: id)
    }

    @discardableResult
    func saveList(title: String, recipient: String, description: String, id: UUID? = nil) throws -> UUID {
        let title = clean(title)
        guard !title.isEmpty else { throw WishlistError.missingTitle }
        let now = Date.now
        var list: WishlistList
        if let id {
            guard let existing = try library().list(id) else { throw WishlistError.missingList }
            list = existing
        } else {
            list = WishlistList(id: UUID(), title: title, recipient: nil, description: nil,
                                createdAt: now, updatedAt: now, archivedAt: nil, revision: 0)
        }
        list.title = String(title.prefix(120))
        let recipient = clean(recipient)
        list.recipient = recipient.isEmpty ? nil : String(recipient.prefix(120))
        let description = description.trimmingCharacters(in: .whitespacesAndNewlines)
        list.description = description.isEmpty ? nil : String(description.prefix(2_000))
        try writeList(list)
        return list.id
    }

    func setArchived(_ archived: Bool, id: UUID) throws {
        guard var list = try library().list(id) else { throw WishlistError.missingList }
        guard (list.archivedAt != nil) != archived else { return }
        list.archivedAt = archived ? .now : nil
        try writeList(list)
    }

    private func writeList(_ previous: WishlistList) throws {
        var list = previous
        list.revision += 1
        list.updatedAt = .now
        try append(WishlistChange(updating: list))
    }

    private func clean(_ text: String) -> String {
        text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    @discardableResult
    func save(url input: String, title: String, description: String = "",
              listID: UUID = WishlistList.personalID) throws -> Bool {
        let library = try library()
        _ = try library.activeList(listID)
        let item = try makeItem(url: input, title: title, description: description, listID: listID)
        guard library.matches(item, in: listID).isEmpty else { return false }
        try append(WishlistChange(adding: item))
        return true
    }

    func edit(_ item: WishlistLink, url: String, title: String, description: String) throws {
        let library = try library()
        let listID = item.owningListID
        _ = try library.activeList(listID)
        let previous = Set(library.matches(item, in: listID).map(\.id))
        guard !previous.isEmpty else { throw WishlistError.missingItem }
        let revised = try makeItem(url: url, title: title, description: description, listID: listID, replacing: item)
        guard library.matches(revised, in: listID).allSatisfy({ previous.contains($0.id) }) else {
            throw WishlistError.duplicateItem
        }
        try append(WishlistChange(adding: revised, removing: previous.sorted { $0.uuidString < $1.uuidString }))
    }

    private func makeItem(url input: String, title: String, description: String, listID: UUID,
                          replacing original: WishlistLink? = nil) throws -> WishlistLink {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        let url = WishlistLink.parseURL(text)
        guard text.isEmpty || url != nil else { throw WishlistError.invalidLink }
        let item = WishlistLink(url: url, title: title, description: description, addedAt: original?.addedAt ?? .now,
                                listID: listID, itemID: original?.stableID)
        guard !item.title.isEmpty else { throw WishlistError.missingItemName }
        return item
    }

    func remove(_ item: WishlistLink) throws {
        let library = try library()
        _ = try library.activeList(item.owningListID)
        let ids = library.matches(item, in: item.owningListID).map(\.id)
        if !ids.isEmpty { try append(WishlistChange(removing: ids)) }
    }

    func move(_ item: WishlistLink, to destination: UUID) throws {
        guard item.owningListID != destination else { return }
        let library = try library()
        _ = try library.activeList(item.owningListID)
        _ = try library.activeList(destination)
        let ids = library.matches(item, in: item.owningListID).map(\.id)
        guard !ids.isEmpty else { return }
        if library.matches(item, in: destination).isEmpty {
            let moved = WishlistLink(url: item.url, title: item.title, description: item.description ?? "",
                                     addedAt: item.addedAt, listID: destination, itemID: item.stableID)
            try append(WishlistChange(adding: moved, removing: ids))
        } else {
            try append(WishlistChange(removing: ids))
        }
    }

    func append(_ change: WishlistChange) throws {
        try change.validate()
        let file = directory.appending(path: change.id.uuidString + ".wish")
        if try createOnce(JSONEncoder().encode(change), at: file) { return }
        let existing = try JSONDecoder().decode(WishlistChange.self, from: Data(contentsOf: file))
        guard existing == change else { throw WishlistError.invalidChange }
    }

    func pair(with account: String) throws {
        let file = directory.appending(path: "icloud-account")
        let bytes = Data(account.utf8)
        if try createOnce(bytes, at: file) { return }
        guard try Data(contentsOf: file) == bytes else { throw WishlistError.differentCloudAccount }
    }

    private func createOnce(_ data: Data, at destination: URL) throws -> Bool {
        let staging = directory.appending(path: ".\(UUID().uuidString).tmp")
        defer { try? FileManager.default.removeItem(at: staging) }
        try data.write(to: staging, options: .withoutOverwriting)
        do {
            try FileManager.default.linkItem(at: staging, to: destination)
            return true
        } catch let error as CocoaError where error.code == .fileWriteFileExists {
            return false
        }
    }
}

protocol WishlistRemote: Sendable {
    func accountID() async throws -> String
    func changes() async throws -> [WishlistChange]
    func upload(_ changes: [WishlistChange]) async throws
}

enum WishlistSync {
    static func run(store: WishlistStore, remote: some WishlistRemote) async throws {
        let account = try await remote.accountID()
        try store.pair(with: account)

        let incoming = try await remote.changes()
        guard try await remote.accountID() == account else { throw WishlistError.differentCloudAccount }
        for change in incoming { try store.append(change) }

        let uploaded = Set(incoming.map(\.id))
        let pending = try store.changes().filter { !uploaded.contains($0.id) }
        if !pending.isEmpty {
            try Task.checkCancellation()
            try await remote.upload(pending)
        }
    }
}
