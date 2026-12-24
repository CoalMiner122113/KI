import Foundation
import Security
import CryptoKit

struct CreatorProject: Codable, Identifiable, Hashable {
    let id: String
    let title: String
}

struct CreatorSpec: Decodable, Identifiable, Hashable {
    let id: String
    let title: String
    let status: String
    let markdown: String?
}

struct CreatorLibrary: Decodable {
    let documents: [CreatorSpec]
    let groups: [CreatorSpecGroup]?

    var entries: [CreatorSpecGroup] {
        groups ?? documents.map { CreatorSpecGroup(id: $0.id, title: $0.title, kind: "project", versions: [$0]) }
    }
}

struct CreatorSpecGroup: Decodable, Identifiable {
    let id: String
    let title: String
    let kind: String
    let versions: [CreatorSpec]
}

struct Submission: Encodable, Equatable {
    let id: UUID
    let kind: String
    let revision: String?
    let text: String
}

struct CreatorConnection: Codable {
    private struct Failure: Decodable { let error: String }

    let address: URL
    let token: String

    private static let keychain: [String: Any] = [
        kSecClass as String: kSecClassGenericPassword,
        kSecAttrService as String: "local.ki.creator-companion",
        kSecAttrAccount as String: "creator-device-enrollment"
    ]

    init(address: String, token: String) throws {
        guard let parts = URLComponents(string: address.trimmingCharacters(in: .whitespacesAndNewlines)),
              parts.user == nil, parts.password == nil, parts.query == nil, parts.fragment == nil,
              parts.path.isEmpty || parts.path == "/",
              let host = parts.host?.lowercased(), let url = parts.url else {
            throw ConnectionIssue("Enter the Mac’s private HTTPS address from Creator’s iPhone setup.")
        }
        let privateHTTPS = parts.scheme == "https" && (parts.port == nil || parts.port == 443)
            && host.hasSuffix(".ts.net") && host.split(separator: ".").count >= 4
        #if DEBUG && targetEnvironment(simulator)
        let testLoopback = parts.scheme == "http" && ["localhost", "127.0.0.1"].contains(host)
        #else
        let testLoopback = false
        #endif
        guard privateHTTPS || testLoopback else {
            throw ConnectionIssue("Enter the Mac’s private Tailscale HTTPS address.")
        }
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        guard cleanToken.range(of: "^[A-Za-z0-9_-]{43}$", options: .regularExpression) != nil else {
            throw ConnectionIssue("Enter the device token from Creator’s iPhone setup.")
        }
        self.address = url
        self.token = cleanToken
    }

    static func load() throws -> Self? {
        var query = keychain
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data else {
            throw ConnectionIssue("Could not read the saved Creator enrollment.")
        }
        return try JSONDecoder().decode(Self.self, from: data)
    }

    func save() throws {
        let encoded = try JSONEncoder().encode(self)
        var status = SecItemUpdate(Self.keychain as CFDictionary,
                                   [kSecValueData as String: encoded] as CFDictionary)
        if status == errSecItemNotFound {
            var entry = Self.keychain
            entry[kSecValueData as String] = encoded
            entry[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            status = SecItemAdd(entry as CFDictionary, nil)
        }
        guard status == errSecSuccess else {
            throw ConnectionIssue("Could not save the enrollment in Keychain.")
        }
    }

    func projects() async throws -> [CreatorProject] {
        try await request("projects")
    }

    func library(_ project: CreatorProject) async throws -> CreatorLibrary {
        try await request("projects/\(project.id)")
    }

    func spec(_ spec: CreatorSpec, project: CreatorProject) async throws -> CreatorSpec {
        try await request("projects/\(project.id)/specs/\(spec.id)")
    }

    func submit(_ submission: Submission, project: CreatorProject) async throws {
        struct Receipt: Decodable { let id: UUID }
        let receipt: Receipt = try await request("projects/\(project.id)/feedback",
                                                 body: JSONEncoder().encode(submission))
        guard receipt.id == submission.id else {
            throw ConnectionIssue("Creator returned an unexpected receipt. Try sending again.")
        }
    }

    var enrollmentKey: String {
        SHA256.hash(data: Data((address.absoluteString + "/" + token).utf8))
            .map { String(format: "%02x", $0) }.joined()
    }

    var draftStoreKey: String {
        let endpoint = (address.host ?? "").lowercased() + ":" + String(address.port ?? 443)
        return SHA256.hash(data: Data(endpoint.utf8)).map { String(format: "%02x", $0) }.joined()
    }

    struct Access: Decodable { let author: Bool }

    func request<Result: Decodable>(_ path: String, body: Data? = nil) async throws -> Result {
        var request = URLRequest(url: address.appending(path: "ki-device/v1/creator/\(path)"), timeoutInterval: path == "changes/turn" ? 300 : 20)
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        if let body {
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = body
        }
        let (data, response) = try await Self.session.data(for: request)
        guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
            let failure = try? JSONDecoder().decode(Failure.self, from: data)
            throw ConnectionIssue(failure?.error ?? "Could not reach Creator. Check that Tailscale and KI are running.",
                                  status: (response as? HTTPURLResponse)?.statusCode)
        }
        return try JSONDecoder().decode(Result.self, from: data)
    }

    private static let session = URLSession(configuration: .ephemeral, delegate: NoRedirects(), delegateQueue: nil)
}

private final class NoRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping @Sendable (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

struct ConnectionIssue: LocalizedError {
    let errorDescription: String?
    let status: Int?
    init(_ message: String, status: Int? = nil) { errorDescription = message; self.status = status }
}
