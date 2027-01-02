import Foundation
import ImageIO

@main
enum Checks {
    static let fixture = #"""
    {
      "format":1,"library":"136e504c-49e0-4ab8-a4c9-2345f08f4072","revision":"first",
      "defaults":{"regular":2,"mealPrep":6,"byMeal":{"Lunch":3}},
      "cookbooks":[{"id":"quick","name":"Fast suppers","color":"orange"}],
      "recipes":[{"id":"pasta","title":"Pasta al limón","photo":"","cookMinutes":25,
        "meal":"Lunch","mealPrep":false,"health":"Balanced","favorite":true,"notes":"",
        "baseServings":4,"defaultServings":null,"cookbookIds":["quick"],"tags":["Vegetarian"],
        "ingredients":[{"name":"Basil","amount":2,"unit":"cups"},{"name":"Salt","amount":null,"unit":""}],
        "steps":["Boil water.","Toss pasta with herbs."]}]
    }
    """#

    static func reject<T>(_ test: () throws -> T) {
        do { _ = try test(); fatalError("Accepted invalid fixture") } catch {}
    }

    static func main() async throws {
        let directory = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        let cache = LibraryCache(directory: directory)
        defer { try? cache.remove() }
        let library = try cache.replace(with: Data(fixture.utf8), expectedLibrary: nil)
        let saved = try LibraryCache(directory: directory).load()!
        let recipe = saved.recipes[0]
        precondition(saved.search("BASIL limon Fast vegetarian", cookbook: "quick", favorites: true).count == 1)
        precondition(saved.search("garlic").isEmpty && saved.search("", cookbook: "other").isEmpty)
        precondition(recipe.portions(saved.defaults) == 3)
        precondition(recipe.portions(ServingDefaults(regular: 2, mealPrep: 4, byMeal: [:])) == 2)
        let prep = fixture.replacingOccurrences(of: #""mealPrep":false"#, with: #""mealPrep":true"#)
        let custom = prep.replacingOccurrences(of: #""defaultServings":null"#, with: #""defaultServings":8"#)
        let prepRecipe = try Library.decode(Data(prep.utf8)).recipes[0]
        let customRecipe = try Library.decode(Data(custom.utf8)).recipes[0]
        precondition(prepRecipe.portions(saved.defaults) == 6 && customRecipe.portions(saved.defaults) == 8)
        precondition(recipe.ingredients[0].measurement(for: 3, base: recipe.baseServings) == "1½ cups")
        precondition(recipe.ingredients[0].measurement(for: 4, base: recipe.baseServings) == "2 cups")
        precondition(recipe.ingredients[1].measurement(for: 4, base: recipe.baseServings) == "")
        precondition(recipe.steps.count == 2)
        for invalid in ["{", fixture.replacingOccurrences(of: library.library, with: UUID().uuidString),
                        fixture.replacingOccurrences(of: #""format":1"#, with: #""format":2"#),
                        fixture.replacingOccurrences(of: #""baseServings":4"#, with: #""baseServings":0"#),
                        fixture.replacingOccurrences(of: #""photo":"""#, with: #""photo":"https://other.example/""#),
                        fixture.replacingOccurrences(of: #""pasta""#, with: #""../outside""#)] {
            reject { try cache.replace(with: Data(invalid.utf8), expectedLibrary: library.library) }
            let restored = try cache.load()
            precondition(restored?.revision == "first" && restored?.recipes.first?.id == recipe.id)
        }
        let update = Data(fixture.replacingOccurrences(of: "first", with: "second").utf8)
        reject {
            try cache.replace(with: update, expectedLibrary: library.library) { throw SavourError.credentials }
        }
        let previous = try cache.load()
        precondition(previous?.revision == "first")
        let changed = try cache.replace(with: update, expectedLibrary: library.library)
        precondition(changed.revision == "second")
        let valid = "https://mac.example.ts.net"
        let dummy = String(repeating: "a", count: 43)
        _ = try Connection(address: valid, token: dummy)
        reject { try Connection(address: valid, token: "bad") }
        for address in [valid + "/mcp", valid + "?token=bad", valid + ".example", "https://user@mac.ts.net",
                        "http://mac.example.ts.net", "http://localhost.invalid"] {
            reject { try Connection(address: address, token: dummy) }
        }
        print("Passed search, portions, offline restoration, failed refresh and connection checks.")
        let args = CommandLine.arguments.dropFirst()
        guard !args.isEmpty else { return }
        let bytes: Data
        let api: DeviceAPI?
        if args.first == "--service", args.count == 2, let url = args.last, let token = readLine() {
            let client = DeviceAPI(connection: try Connection(address: url, token: token))
            bytes = try await client.library()
            api = client
        } else if args.first == "-" {
            api = nil
            bytes = FileHandle.standardInput.readDataToEndOfFile()
        } else { fatalError("Use - for JSON or --service URL with a synthetic token on stdin.") }
        let incoming = try cache.replace(with: bytes, expectedLibrary: nil)
        let copy = try cache.load()!
        precondition(copy.library == incoming.library && copy.revision == incoming.revision && !copy.recipes.isEmpty)
        for item in copy.recipes {
            precondition(copy.search(item.title).contains { $0.id == item.id })
            _ = item.ingredients.map { $0.measurement(for: item.portions(copy.defaults), base: item.baseServings) }
        }
        print("Passed service snapshot and offline search for \(copy.recipes.count) recipes.")
        if let api, let item = copy.recipes.first(where: { !$0.photo.isEmpty }) {
            let data = try await api.photo(item)
            precondition(CGImageSourceCreateWithData(data as CFData, nil) != nil)
            print("Passed authenticated photo read.")
        }
    }
}
