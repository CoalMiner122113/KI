import Foundation

@main
@MainActor
enum Checks {
    static let fixture = #"""
    {"format":1,"role":"partner","inventories":[{"id":"p","name":"Pantry","items":[
      {"id":"j","name":"Jalapeños","revision":2,"quantity":0.5,"unit":"kg","notes":"Fresh",
       "location":"Fridge","minimum":1,"expires":"2028-02-29","confirmed":null,"confirmed_by":null,
       "flags":["low","check","soon"]},
      {"id":"r","name":"Rice","revision":1,"quantity":2,"unit":"bags","notes":"",
       "location":"Shelf","minimum":null,"expires":null,"confirmed":1798891200,"confirmed_by":"owner","flags":[]}
    ]}]}
    """#
    static let token = String(repeating: "q", count: 43)
    static let host = "https://mac.example.ts.net"

    static func reject<T>(_ call: () throws -> T) {
        do { _ = try call(); fatalError("Invalid fixture accepted") } catch {}
    }

    static func main() async throws {
        let data = Data(fixture.utf8)
        let snapshot = try JSONDecoder().decode(Snapshot.self, from: data)
        try snapshot.validate()
        let pantry = snapshot.inventories[0]
        let item = pantry.items[0]
        precondition(pantry.matching(.low, "fresh JALAPENOS fridge").first?.id == item.id)
        precondition(pantry.matching(.all, "bags").count == 1)
        precondition(pantry.matching(.dates, "").count == 1)
        precondition(pantry.matching(.check, "Shelf").isEmpty)
        precondition(Day.date("2028-02-29") != nil && Day.date("2027-02-29") == nil)
        let decimal = try Fields.number("0,5")
        precondition(decimal == item.quantity)
        for raw in ["", "-1", "1.2.3", "1000000001", "NaN"] { reject { try Fields.number(raw) } }
        reject { try Connection(address: host, token: "bad") }
        for url in [host + "/api", host + "?token=q", host + ".invalid", "https://user@mac.example.ts.net", "https://mac.ts.net",
                    "https://mac.example.ts.net:8080", "http://mac.example.ts.net", "http://localhost.invalid"] {
            reject { try Connection(address: url, token: token) }
        }
        for invalid in [fixture.replacingOccurrences(of: #""format":1"#, with: #""format":2"#),
                        fixture.replacingOccurrences(of: #""id":"r""#, with: #""id":"j""#),
                        fixture.replacingOccurrences(of: "2028-02-29", with: "2027-02-29")] {
            reject { try JSONDecoder().decode(Snapshot.self, from: Data(invalid.utf8)).validate() }
        }
        var fields = Fields(name: "Fixture oats " + UUID().uuidString, quantity: decimal, unit: "kg",
                            location: "Shelf", notes: "QA", minimum: nil, expires: nil)
        var invalid = fields
        invalid.name = String(repeating: "a", count: 121)
        reject { try invalid.validate() }
        let add = Mutation(inventory: pantry.id, previous: nil, fields: fields)
        let addBody = try JSONSerialization.jsonObject(with: add.body()) as! [String: Any]
        let added = addBody["item"] as! [String: Any]
        precondition(addBody["revision"] == nil && added["minimum"] is NSNull && added["expires"] is NSNull)
        let confirm = Mutation(inventory: pantry.id, previous: item, fields: nil)
        let body = try JSONSerialization.jsonObject(with: confirm.body()) as! [String: Any]
        precondition(body["item"] == nil && body["revision"] as? Int == item.revision)
        print("Passed format, validation, search, filter, calendar and request shape checks.")

        let cache = Cache(directory: FileManager.default.temporaryDirectory.appending(path: UUID().uuidString))
        defer { try? cache.clear() }
        var enrollment: Connection?
        let credentials = Credentials(load: { enrollment }, save: { enrollment = $0 })
        var responses: [Result<Snapshot, InventoryError>] = [.success(snapshot), .failure(.offline), .failure(.offline)]
        var requests: [Data] = []
        func newStore() -> InventoryStore {
            InventoryStore(credentials: credentials, cache: cache) { _, change in
                if let change { requests.append(try change.body()) }
                return try responses.removeFirst().get()
            }
        }
        let first = newStore()
        await first.connect(address: host, token: token)
        let time = first.copy!.refreshed
        await first.refresh()
        precondition(first.copy?.refreshed == time && first.message != nil)
        await first.submit(add)
        let restored = newStore()
        precondition(restored.copy?.pending?.request_id == add.request_id && !restored.canSave)
        precondition(restored.copy?.snapshot.inventories[0].items.count == 2)
        let files = try FileManager.default.contentsOfDirectory(at: cache.directory, includingPropertiesForKeys: nil)
        for file in files {
            let content = try String(contentsOf: file, encoding: .utf8)
            precondition(!content.contains(token))
        }
        responses = [.success(snapshot), .success(snapshot), .failure(.conflict), .success(snapshot)]
        await restored.refresh()
        precondition(requests.count == 1 && restored.copy?.pending != nil)
        await restored.retry()
        precondition(requests[0] == requests[1] && restored.canSave)
        await restored.submit(confirm)
        precondition(restored.canSave && restored.message == InventoryError.conflict.localizedDescription)
        responses = [.failure(.conflict), .failure(.offline), .success(snapshot), .failure(.validation("Invalid item"))]
        await restored.submit(confirm)
        precondition(!restored.canSave && restored.copy?.pending == nil)
        await restored.refresh()
        precondition(restored.canSave)
        let closeEditor = await restored.submit(add)
        precondition(!closeEditor && restored.canSave && restored.message == "Invalid item")
        let empty = Snapshot(format: 1, role: "partner", inventories: [])
        responses = [.failure(.denied), .success(empty)]
        await restored.submit(confirm)
        precondition(newStore().copy?.snapshot.inventories.isEmpty == true)
        responses = [.success(snapshot), .failure(.revoked)]
        await restored.refresh()
        await restored.refresh()
        precondition(enrollment == nil && restored.copy == nil && !FileManager.default.fileExists(atPath: cache.directory.path))
        responses = [.success(snapshot)]
        await restored.connect(address: host, token: token)
        restored.disconnect()
        precondition(enrollment == nil && !FileManager.default.fileExists(atPath: cache.directory.path))
        print("Passed offline restoration, explicit retry after relaunch, conflict refresh, scope loss, revocation and disconnect.")

        let env = ProcessInfo.processInfo.environment
        guard env["INVENTORY_QA_ORIGIN"] != nil || env["INVENTORY_QA_TOKEN"] != nil else { return }
        let connection = try Connection(address: env["INVENTORY_QA_ORIGIN"] ?? "", token: env["INVENTORY_QA_TOKEN"] ?? "")
        guard connection.origin.host() == "127.0.0.1" else { fatalError("Use an isolated loopback listener.") }
        let before = try await DeviceAPI.fetch(connection, nil)
        guard before.role == "partner", let list = before.inventories.first else {
            fatalError("Provide a synthetic partner with a shared inventory.")
        }
        let addition = Mutation(inventory: list.id, previous: nil, fields: fields)
        _ = try await DeviceAPI.fetch(connection, addition)
        let after = try await DeviceAPI.fetch(connection, addition)
        let matches = after.inventories.first { $0.id == list.id }!.items.filter { $0.name == fields.name }
        precondition(matches.count == 1 && matches[0].quantity == fields.quantity)
        fields.quantity = 3
        fields.expires = "2028-02-29"
        let changed = try await DeviceAPI.fetch(connection, Mutation(inventory: list.id, previous: matches[0], fields: fields))
        let updated = changed.inventories.first { $0.id == list.id }!.items.first { $0.id == matches[0].id }!
        precondition(updated.revision > matches[0].revision && updated.quantity == 3 && updated.confirmed == nil)
        do {
            _ = try await DeviceAPI.fetch(connection, Mutation(inventory: list.id, previous: matches[0], fields: nil))
            fatalError("A stale confirmation succeeded")
        } catch InventoryError.conflict {}
        let checked = try await DeviceAPI.fetch(connection, Mutation(inventory: list.id, previous: updated, fields: nil))
        let result = checked.inventories.first { $0.id == list.id }!.items.first { $0.id == updated.id }!
        precondition(result.confirmed_by == "partner" && result.confirmed != nil && result.revision > updated.revision)
        print("Passed partner GET, add, retry, edit, stale revision rejection and confirmation against the isolated KI listener.")
    }
}
