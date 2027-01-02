import Foundation

enum SavourError: LocalizedError {
    case address, token, credentials, invalid, otherLibrary, unauthorized, offline

    var errorDescription: String? {
        switch self {
        case .address: "Enter your Mac’s private HTTPS address ending in .ts.net, without a path."
        case .token: "Enter the iPhone token from Savour on your Mac."
        case .credentials: "Unlock your iPhone, then try saving the connection again."
        case .invalid: "This recipe library is incomplete or uses an unsupported format."
        case .otherLibrary: "This is a different library. To switch, forget the saved library first."
        case .unauthorized: "Connect again with a new iPhone token from your Mac."
        case .offline: "Couldn’t reach Savour. Check your private connection and try again."
        }
    }
}

struct Cookbook: Decodable, Identifiable {
    let id, name, color: String
}

struct ServingDefaults: Decodable {
    let regular, mealPrep: Int
    let byMeal: [String: Int]
}

struct Ingredient: Decodable {
    let amount: Double?
    let unit, name: String

    func measurement(for servings: Int, base: Int) -> String {
        guard let amount else { return unit }
        let value = amount * Double(servings) / Double(base)
        let whole = Int(value)
        let fractions: [(Double, String)] = [
            (0.5, "½"), (1/3, "⅓"), (2/3, "⅔"), (0.25, "¼"), (0.75, "¾"),
            (0.2, "⅕"), (0.4, "⅖"), (0.6, "⅗"), (0.8, "⅘"), (0.125, "⅛"),
            (0.375, "⅜"), (0.625, "⅝"), (0.875, "⅞"), (1/6, "⅙"), (5/6, "⅚")
        ]
        let quantity: String
        if let (_, glyph) = fractions.first(where: { abs(value - Double(whole) - $0.0) < 0.00001 }) {
            quantity = (whole == 0 ? "" : String(whole)) + glyph
        } else {
            quantity = value.formatted(.number.precision(.fractionLength(0...(value < 0.01 ? 8 : 2))))
        }
        return unit.isEmpty ? quantity : quantity + " " + unit
    }
}

struct Recipe: Decodable, Identifiable {
    let id, title, photo, meal, health, notes: String
    let cookMinutes, baseServings: Int
    let defaultServings: Int?
    let favorite, mealPrep: Bool
    let ingredients: [Ingredient]
    let steps, tags, cookbookIds: [String]

    func portions(_ defaults: ServingDefaults) -> Int {
        defaultServings ?? (mealPrep ? defaults.mealPrep : defaults.byMeal[meal] ?? defaults.regular)
    }

    var duration: String {
        if cookMinutes < 60 { return "\(cookMinutes) min" }
        let minutes = cookMinutes % 60
        return "\(cookMinutes / 60) hr" + (minutes == 0 ? "" : " \(minutes) min")
    }
}

struct Library: Decodable {
    let format: Int
    let library, revision: String
    let defaults: ServingDefaults
    let cookbooks: [Cookbook]
    let recipes: [Recipe]

    static func decode(_ data: Data) throws -> Self {
        let portions = 1...999
        guard let value = try? JSONDecoder().decode(Self.self, from: data),
              value.format == 1, UUID(uuidString: value.library) != nil, !value.revision.isEmpty,
              portions.contains(value.defaults.regular), portions.contains(value.defaults.mealPrep),
              value.defaults.byMeal.values.allSatisfy(portions.contains),
              Set(value.recipes.map(\.id)).count == value.recipes.count,
              Set(value.cookbooks.map(\.id)).count == value.cookbooks.count else { throw SavourError.invalid }
        let books = Set(value.cookbooks.map(\.id))
        for recipe in value.recipes {
            guard recipe.id.range(of: #"^[a-zA-Z0-9_-]{1,80}$"#, options: .regularExpression) != nil,
                  recipe.photo.isEmpty || recipe.photo.range(
                    of: #"\A/(recipes/[a-z]+\.webp|api/photos/[0-9a-f-]{36})\z"#,
                    options: .regularExpression) != nil,
                  !recipe.title.isEmpty, (0...10080).contains(recipe.cookMinutes),
                  portions.contains(recipe.baseServings), portions.contains(recipe.portions(value.defaults)),
                  recipe.cookbookIds.allSatisfy(books.contains), recipe.steps.allSatisfy({ !$0.isEmpty }),
                  recipe.ingredients.allSatisfy({ item in
                      !item.name.isEmpty && (item.amount.map { $0 > 0 && $0 <= 1e7 } ?? true)
                  }) else { throw SavourError.invalid }
        }
        return value
    }

    func search(_ query: String, cookbook: String? = nil, favorites: Bool = false) -> [Recipe] {
        let terms = query.split(whereSeparator: \.isWhitespace)
        return recipes.filter { recipe in
            if favorites && !recipe.favorite { return false }
            if let cookbook, !recipe.cookbookIds.contains(cookbook) { return false }
            if terms.isEmpty { return true }
            var fields = [recipe.title, recipe.meal, recipe.health, recipe.mealPrep ? "meal prep" : ""]
            fields += recipe.tags
            fields += recipe.ingredients.map(\.name)
            fields += cookbooks.filter { recipe.cookbookIds.contains($0.id) }.map(\.name)
            let text = fields.joined(separator: " ")
            return terms.allSatisfy { text.localizedStandardContains(String($0)) }
        }
    }
}

struct LibraryCache {
    let directory: URL
    var file: URL { directory.appendingPathComponent("Library.json") }

    func load() throws -> Library? {
        guard FileManager.default.fileExists(atPath: file.path) else { return nil }
        return try Library.decode(Data(contentsOf: file))
    }

    // Validate first. A malformed response or failed write must leave the last good copy intact.
    func replace(with data: Data, expectedLibrary: String?, beforeWrite: () throws -> Void = {}) throws -> Library {
        let next = try Library.decode(data)
        if let expectedLibrary, expectedLibrary != next.library { throw SavourError.otherLibrary }
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        var folder = directory
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try folder.setResourceValues(values)
        try beforeWrite()
        try data.write(to: file, options: [.atomic, .completeFileProtection])
        return next
    }

    func remove() throws {
        if FileManager.default.fileExists(atPath: directory.path) {
            try FileManager.default.removeItem(at: directory)
        }
    }
}
