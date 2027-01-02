import Foundation

enum InventoryError: LocalizedError {
    case address, token, credentials, invalidCopy, denied, revoked, conflict, offline, storage
    case validation(String)

    var errorDescription: String? {
        switch self {
        case .address: return "Enter your Mac’s private HTTPS address ending in .ts.net, without a path."
        case .token: return "Paste the full Inventory token from your Mac."
        case .credentials: return "Couldn’t access Keychain. Unlock your phone and try again."
        case .invalidCopy: return "The Mac sent an unreadable inventory. Try refreshing."
        case .denied: return "You no longer have access to that inventory."
        case .revoked: return "This token is invalid or expired. Connect again with a new token from the Mac."
        case .conflict: return "Someone changed this item. Review the latest details before trying again."
        case .offline: return "Can’t reach your Mac. Check your private connection and try again."
        case .storage: return "Couldn’t save on this phone. Check available storage."
        case .validation(let reason): return reason
        }
    }
}

struct Snapshot: Codable {
    let format: Int
    let role: String
    let inventories: [Inventory]

    func validate() throws {
        guard format == 1, ["owner", "partner"].contains(role),
              Set(inventories.map(\.id)).count == inventories.count,
              inventories.allSatisfy({ !$0.id.isEmpty && !$0.name.isEmpty &&
                  Set($0.items.map(\.id)).count == $0.items.count && $0.items.allSatisfy(\.valid) })
        else { throw InventoryError.invalidCopy }
    }
}

struct Inventory: Codable, Identifiable {
    let id: String
    let name: String
    let items: [Item]

    func matching(_ filter: Filter, _ query: String) -> [Item] {
        let terms = query.split(whereSeparator: \.isWhitespace)
        return items.filter { item in
            let text = [item.name, item.unit, item.location, item.notes].joined(separator: " ")
            return filter.includes(item) && terms.allSatisfy { text.localizedStandardContains(String($0)) }
        }.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
    }
}

enum Filter: String, CaseIterable {
    case all = "All"
    case low = "Restock"
    case dates = "Dates"
    case check = "To check"

    func includes(_ item: Item) -> Bool {
        switch self {
        case .all: return true
        case .low: return item.flags.contains("low")
        case .dates: return item.flags.contains("soon") || item.flags.contains("expired")
        case .check: return item.flags.contains("check")
        }
    }
}

struct Item: Codable, Identifiable {
    let id: String
    let revision: Int
    let name: String
    let quantity: Decimal
    let unit: String
    let location: String
    let notes: String
    let minimum: Decimal?
    let expires: String?
    let confirmed: TimeInterval?
    let confirmed_by: String?
    let flags: [String]

    var valid: Bool {
        !id.isEmpty && !name.isEmpty && revision > 0 && (0...1_000_000_000).contains(quantity)
            && (minimum.map { (0...1_000_000_000).contains($0) } ?? true)
            && (expires.map { Day.date($0) != nil } ?? true)
            && (confirmed == nil) == (confirmed_by == nil)
    }

    var amount: String {
        [quantity.formatted(), unit].filter { !$0.isEmpty }.joined(separator: " ")
    }
}

enum Day {
    // Inventory dates are calendar days in the user's timezone, never UTC instants.
    private static var formatter: DateFormatter {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "en_US_POSIX")
        formatter.calendar = Calendar(identifier: .gregorian)
        formatter.dateFormat = "yyyy-MM-dd"
        return formatter
    }

    static func date(_ text: String) -> Date? {
        let f = formatter
        guard let day = f.date(from: text), f.string(from: day) == text else { return nil }
        return day
    }

    static func string(_ date: Date) -> String { formatter.string(from: date) }
}

struct Fields: Codable {
    var name: String
    var quantity: Decimal
    var unit: String
    var location: String
    var notes: String
    var minimum: Decimal?
    var expires: String?

    enum CodingKeys: String, CodingKey { case name, quantity, unit, location, notes, minimum, expires }

    func encode(to encoder: Encoder) throws {
        var fields = encoder.container(keyedBy: CodingKeys.self)
        try fields.encode(name, forKey: .name)
        try fields.encode(quantity, forKey: .quantity)
        try fields.encode(unit, forKey: .unit)
        try fields.encode(location, forKey: .location)
        try fields.encode(notes, forKey: .notes)
        try fields.encode(minimum, forKey: .minimum)
        try fields.encode(expires, forKey: .expires)
    }

    static func number(_ raw: String) throws -> Decimal {
        let value = raw.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: ",", with: ".")
        guard value.range(of: #"^(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)$"#, options: .regularExpression) != nil,
              let result = Decimal(string: value, locale: Locale(identifier: "en_US_POSIX")),
              (0...1_000_000_000).contains(result) else {
            throw InventoryError.validation("Use a number between 0 and 1 billion without grouping separators.")
        }
        return result
    }

    func validate() throws {
        guard !name.isEmpty else { throw InventoryError.validation("Enter an item name.") }
        for (value, limit, label) in [(name, 120, "name"), (unit, 32, "unit"),
                                      (location, 120, "location"), (notes, 2_000, "notes")] {
            guard value.unicodeScalars.count <= limit else {
                throw InventoryError.validation("Keep the \(label) to \(limit) characters or fewer.")
            }
        }
    }
}

struct Mutation: Codable {
    let request_id: UUID
    let inventory_id: String
    let action: String
    let item_id: String?
    let revision: Int?
    let item: Fields?

    init(inventory: String, previous: Item?, fields: Fields?) {
        request_id = UUID()
        inventory_id = inventory
        action = previous == nil ? "add" : fields == nil ? "confirm" : "edit"
        item_id = previous?.id
        revision = previous?.revision
        item = fields
    }

    func body() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        return try encoder.encode(self)
    }
}
