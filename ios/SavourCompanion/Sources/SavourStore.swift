import CryptoKit
import Foundation
import Security
import SwiftUI

struct Connection: Codable {
    let address: URL
    let token: String

    init(address input: String, token raw: String) throws {
        token = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard token.range(of: #"^[A-Za-z0-9_-]{43}$"#, options: .regularExpression) != nil else {
            throw SavourError.token
        }
        guard let url = URL(string: input.trimmingCharacters(in: .whitespacesAndNewlines)),
              let host = url.host()?.lowercased(), url.user == nil, url.password == nil,
              url.query == nil, url.fragment == nil, url.path.isEmpty || url.path == "/" else {
            throw SavourError.address
        }
        let privateHost = #"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){2,}ts\.net$"#
        var allowed = url.scheme == "https" && url.port == nil && host.count <= 253
            && host.range(of: privateHost, options: .regularExpression) != nil
        #if (DEBUG && targetEnvironment(simulator)) || SAVOUR_QA
        allowed = allowed || (url.scheme == "http" && host == "127.0.0.1")
        #endif
        guard allowed else { throw SavourError.address }
        address = url
    }

    private static let key: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "local.ki.savour-companion",
        kSecAttrAccount as String: "mac-enrollment"
    ]

    static func load() throws -> Self? {
        var result: CFTypeRef?
        var query = key
        query[kSecReturnData as String] = true
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data else { throw SavourError.credentials }
        let saved = try JSONDecoder().decode(Self.self, from: data)
        return try Self(address: saved.address.absoluteString, token: saved.token)
    }

    func save() throws {
        let fields: [String: Any] = [
            kSecValueData as String: try JSONEncoder().encode(self),
            kSecAttrAccessible as String: kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        ]
        var status = SecItemUpdate(Self.key as CFDictionary, fields as CFDictionary)
        if status == errSecItemNotFound {
            status = SecItemAdd(Self.key.merging(fields) { _, new in new } as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw SavourError.credentials }
    }

    static func remove() throws {
        let status = SecItemDelete(key as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw SavourError.credentials }
    }
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct DeviceAPI {
    private static let session = URLSession(configuration: .ephemeral, delegate: NoRedirects(), delegateQueue: nil)
    let connection: Connection

    private func fetch(_ path: String, types: Set<String>, photo: String? = nil) async throws -> Data {
        let url = connection.address.appending(path: "savour-device/v1/" + path)
        var request = URLRequest(url: url, timeoutInterval: 15)
        request.setValue("Bearer " + connection.token, forHTTPHeaderField: "Authorization")
        if let photo { request.setValue(photo, forHTTPHeaderField: "X-Savour-Photo") }
        let (data, response) = try await Self.session.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw SavourError.offline }
        if [401, 403].contains(http.statusCode) { throw SavourError.unauthorized }
        guard http.statusCode == 200, types.contains(http.mimeType ?? "") else { throw SavourError.offline }
        return data
    }

    func library() async throws -> Data {
        try await fetch("library", types: ["application/json"])
    }

    func photo(_ recipe: Recipe) async throws -> Data {
        try await fetch("photos/" + recipe.id, types: ["image/webp", "image/jpeg"], photo: recipe.photo)
    }
}

@MainActor
final class SavourStore: ObservableObject {
    @Published private(set) var library: Library?
    @Published private(set) var connection: Connection?
    @Published private(set) var refreshing = false
    @Published private(set) var lastUpdate: Date?
    @Published private(set) var message: String?
    @Published private(set) var photos: Set<String> = []

    private let cache = LibraryCache(directory: .applicationSupportDirectory.appending(path: "Savour"))
    private var photoTask: Task<Void, Never>?

    init() {
        do {
            library = try cache.load()
            lastUpdate = try? cache.file.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate
            photos = Set((try? FileManager.default.contentsOfDirectory(atPath: photoFolder.path)) ?? [])
            if library != nil { connection = try Connection.load() }
        } catch {
            message = "Couldn’t open the saved connection or library. Try reconnecting."
        }
    }

    func refresh(using replacement: Connection? = nil) async {
        guard !refreshing, let endpoint = replacement ?? connection else { return }
        refreshing = true
        defer { refreshing = false }
        do {
            let api = DeviceAPI(connection: endpoint)
            let data = try await api.library()
            try Task.checkCancellation()
            let next = try cache.replace(with: data, expectedLibrary: library?.library) {
                try replacement?.save()
            }
            library = next
            lastUpdate = Date()
            connection = endpoint
            message = nil
            updatePhotos(for: next, api: api)
        } catch is CancellationError {
            return
        } catch {
            if let issue = error as? SavourError {
                message = issue.localizedDescription
            } else if error is URLError {
                message = SavourError.offline.localizedDescription
            } else {
                message = "Couldn’t save the library. Check available storage and try again."
            }
        }
    }

    func forget() {
        guard !refreshing else { return }
        photoTask?.cancel()
        do {
            try Connection.remove()
            connection = nil
            try cache.remove()
            library = nil
            lastUpdate = nil
            photos.removeAll()
            message = nil
        } catch {
            message = "Couldn’t remove the saved library and connection. Try again."
        }
    }

    private var photoFolder: URL { cache.directory.appending(path: "Photos") }

    // The Mac assigns an immutable path for each uploaded image. Never fetch a server-supplied URL.
    private func photoName(_ recipe: Recipe) -> String {
        SHA256.hash(data: Data(recipe.photo.utf8)).map { String(format: "%02x", $0) }.joined()
    }

    func imageURL(_ recipe: Recipe) -> URL? {
        guard !recipe.photo.isEmpty else { return nil }
        let name = photoName(recipe)
        return photos.contains(name) ? photoFolder.appending(path: name) : nil
    }

    private func updatePhotos(for library: Library, api: DeviceAPI) {
        photoTask?.cancel()
        let records = library.recipes.filter { !$0.photo.isEmpty }
        let names = Set(records.map(photoName))
        try? FileManager.default.createDirectory(at: photoFolder, withIntermediateDirectories: true)
        for obsolete in photos.subtracting(names) {
            try? FileManager.default.removeItem(at: photoFolder.appending(path: obsolete))
            photos.remove(obsolete)
        }
        photoTask = Task {
            for recipe in records {
                if Task.isCancelled { return }
                let name = photoName(recipe)
                if photos.contains(name) { continue }
                do {
                    let bytes = try await api.photo(recipe)
                    try Task.checkCancellation()
                    try bytes.write(to: photoFolder.appending(path: name), options: [.atomic, .completeFileProtection])
                    photos.insert(name)
                } catch {
                    if Task.isCancelled { return }
                    // Photos are optional. An unavailable image must never block reading the recipe.
                }
            }
        }
    }
}
