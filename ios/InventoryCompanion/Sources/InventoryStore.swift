import Foundation
import Security
import SwiftUI

struct Connection: Codable {
    let origin: URL
    let token: String
    let cacheID: UUID

    init(address: String, token input: String, cacheID: UUID = UUID()) throws {
        token = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard token.range(of: #"^[A-Za-z0-9_-]{43}$"#, options: .regularExpression) != nil else {
            throw InventoryError.token
        }
        let value = address.trimmingCharacters(in: .whitespacesAndNewlines)
        let pattern = #"^https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}ts\.net/?$"#
        var allowed = value.range(of: pattern, options: [.regularExpression, .caseInsensitive]) != nil
        #if (DEBUG && targetEnvironment(simulator)) || INVENTORY_QA
        allowed = allowed || value.range(of: #"^http://127\.0\.0\.1:[0-9]{1,5}/?$"#, options: .regularExpression) != nil
        #endif
        guard allowed, let url = URL(string: value), let host = url.host(), host.count <= 253 else {
            throw InventoryError.address
        }
        origin = url
        self.cacheID = cacheID
    }
}

struct Credentials {
    let load: () throws -> Connection?
    let save: (Connection?) throws -> Void

    private static let key: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "local.ki.inventory-companion",
        kSecAttrAccount as String: "mac"
    ]

    static let keychain = Credentials(load: {
        var query = key
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data,
              let saved = try? JSONDecoder().decode(Connection.self, from: data) else {
            throw InventoryError.credentials
        }
        return try Connection(address: saved.origin.absoluteString, token: saved.token, cacheID: saved.cacheID)
    }, save: { connection in
        guard let connection else {
            let status = SecItemDelete(key as CFDictionary)
            guard status == errSecSuccess || status == errSecItemNotFound else { throw InventoryError.credentials }
            return
        }
        let fields: [String: Any] = [
            kSecValueData as String: try JSONEncoder().encode(connection),
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        ]
        var status = SecItemUpdate(key as CFDictionary, fields as CFDictionary)
        if status == errSecItemNotFound {
            status = SecItemAdd(key.merging(fields) { _, new in new } as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw InventoryError.credentials }
    })
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

enum DeviceAPI {
    private static let session = URLSession(configuration: .ephemeral, delegate: NoRedirects(), delegateQueue: nil)

    static func fetch(_ endpoint: Connection, _ mutation: Mutation?) async throws -> Snapshot {
        let path = mutation == nil ? "snapshot" : "mutate"
        let url = endpoint.origin.appending(path: "inventory-device/v1/" + path)
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 15)
        request.setValue("Bearer " + endpoint.token, forHTTPHeaderField: "Authorization")
        if let mutation {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try mutation.body()
        }
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw InventoryError.offline }
        switch http.statusCode {
        case 200:
            guard http.mimeType == "application/json",
                  let snapshot = try? JSONDecoder().decode(Snapshot.self, from: data) else {
                throw InventoryError.invalidCopy
            }
            try snapshot.validate()
            return snapshot
        case 400:
            let detail = try? JSONDecoder().decode([String: String].self, from: data)
            throw InventoryError.validation(detail?["error"] ?? "Check your item details.")
        case 401: throw InventoryError.revoked
        case 403: throw InventoryError.denied
        case 409: throw InventoryError.conflict
        default: throw InventoryError.offline
        }
    }
}

struct SavedCopy: Codable {
    let snapshot: Snapshot
    let refreshed: Date
    // A lost response may hide a successful write. Only an explicit retry can send it again.
    var pending: Mutation?
}

struct Cache {
    let directory: URL

    private func file(_ id: UUID) -> URL { directory.appending(path: id.uuidString + ".json") }

    func read(_ id: UUID) throws -> SavedCopy? {
        guard FileManager.default.fileExists(atPath: file(id).path) else { return nil }
        let copy = try JSONDecoder().decode(SavedCopy.self, from: Data(contentsOf: file(id)))
        try copy.snapshot.validate()
        return copy
    }

    func write(_ copy: SavedCopy, _ id: UUID) throws {
        do {
            var folder = directory
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try folder.setResourceValues(values)
            try JSONEncoder().encode(copy).write(to: file(id), options: [.atomic, .completeFileProtection])
        } catch { throw InventoryError.storage }
    }

    func clear() throws {
        if FileManager.default.fileExists(atPath: directory.path) {
            try FileManager.default.removeItem(at: directory)
        }
    }
}

@MainActor
final class InventoryStore: ObservableObject {
    @Published private(set) var connection: Connection?
    @Published private(set) var copy: SavedCopy?
    @Published private(set) var busy = false
    @Published private(set) var message: String?
    @Published private var needsRefresh = false
    private let credentials: Credentials
    private let cache: Cache
    private let fetch: (Connection, Mutation?) async throws -> Snapshot

    init(credentials: Credentials = .keychain,
         cache: Cache = Cache(directory: .applicationSupportDirectory.appending(path: "Inventory")),
         fetch: @escaping (Connection, Mutation?) async throws -> Snapshot = DeviceAPI.fetch) {
        self.credentials = credentials
        self.cache = cache
        self.fetch = fetch
        do {
            connection = try credentials.load()
            if let connection { copy = try cache.read(connection.cacheID) }
        } catch InventoryError.credentials {
            message = InventoryError.credentials.localizedDescription
        } catch {
            message = "Couldn’t open your saved copy. Refresh or reconnect."
        }
    }

    var canSave: Bool { copy != nil && copy?.pending == nil && !busy && !needsRefresh }

    func connect(address: String, token: String) async {
        guard connection == nil, !busy else { return }
        busy = true
        defer { busy = false }
        do {
            let candidate = try Connection(address: address, token: token)
            let snapshot = try await fetch(candidate, nil)
            let next = SavedCopy(snapshot: snapshot, refreshed: Date())
            try cache.clear()
            try cache.write(next, candidate.cacheID)
            do { try credentials.save(candidate) }
            catch { try cache.clear(); throw error }
            connection = candidate
            copy = next
            needsRefresh = false
            message = nil
        } catch { report(error) }
    }

    func disconnect() {
        guard !busy else { return }
        purge()
    }

    private func purge(_ error: InventoryError? = nil) {
        copy = nil
        connection = nil
        message = error?.localizedDescription
        do { try cache.clear() }
        catch { message = "Couldn’t erase the saved copy. Check storage and reconnect." }
        do { try credentials.save(nil) }
        catch { message = InventoryError.credentials.localizedDescription }
    }

    private func report(_ error: Error) {
        message = ((error as? InventoryError) ?? .offline).localizedDescription
    }

    private func install(_ snapshot: Snapshot, retaining pending: Mutation? = nil) throws {
        guard let connection else { return }
        let visible = snapshot.inventories.contains { $0.id == pending?.inventory_id }
        let next = SavedCopy(snapshot: snapshot, refreshed: Date(), pending: visible ? pending : nil)
        do {
            try cache.write(next, connection.cacheID)
            copy = next
            message = nil
            needsRefresh = false
        } catch {
            // Never keep an older local snapshot after a loss of access.
            let ids = Set(snapshot.inventories.map(\.id))
            if copy?.snapshot.inventories.contains(where: { !ids.contains($0.id) }) == true { purge() }
            throw error
        }
    }

    func refresh() async {
        guard !busy, connection != nil else { return }
        busy = true
        defer { busy = false }
        await reload()
    }

    private func reload() async {
        guard let connection else { return }
        do {
            let snapshot = try await fetch(connection, nil)
            try install(snapshot, retaining: copy?.pending)
        } catch InventoryError.revoked { purge(.revoked) }
        catch InventoryError.denied { purge(.denied) }
        catch { report(error) }
    }

    private func record(_ pending: Mutation?) throws {
        guard let connection, var next = copy else { return }
        next.pending = pending
        try cache.write(next, connection.cacheID)
        copy = next
    }

    func dismissPending() {
        guard !busy else { return }
        do { try record(nil) }
        catch { report(error) }
    }

    func retry() async {
        guard let pending = copy?.pending, !busy else { return }
        await send(pending)
    }

    @discardableResult
    func submit(_ mutation: Mutation) async -> Bool {
        guard canSave else { return false }
        do { try record(mutation) }
        catch { report(error); return false }
        return await send(mutation)
    }

    // Keep the form open for correctable errors. Other outcomes are shown in the list.
    @discardableResult
    private func send(_ mutation: Mutation) async -> Bool {
        guard let connection else { return false }
        busy = true
        defer { busy = false }
        do {
            try install(try await fetch(connection, mutation))
        } catch InventoryError.revoked { purge(.revoked) }
        catch InventoryError.denied {
            // A partner may still have access to other inventories.
            copy = nil
            do { try cache.clear() } catch { purge(.denied); return true }
            await reload()
            if self.connection != nil { report(InventoryError.denied) }
        } catch InventoryError.conflict {
            needsRefresh = true
            dismissRejected()
            await reload()
            if self.connection != nil {
                message = message == nil ? InventoryError.conflict.localizedDescription :
                    "Someone changed this item. Refresh when your Mac is reachable before editing again."
            }
        } catch InventoryError.validation(let issue) {
            dismissRejected()
            message = issue
            return false
        } catch { report(error) }
        return true
    }

    private func dismissRejected() {
        do { try record(nil) } catch { report(error) }
    }
}
