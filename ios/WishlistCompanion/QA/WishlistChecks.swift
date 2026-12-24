import Foundation

private enum CheckFailure: Error {
    case failed(String)
    case offline
}

private func check(_ result: Bool, _ message: String) throws {
    guard result else { throw CheckFailure.failed(message) }
}

private struct LegacyChange: Encodable {
    struct Link: Encodable {
        let id: UUID
        let title: String
        let url: URL
        let addedAt: Date
    }

    let id: UUID
    let addition: Link
    let removedIDs: [UUID] = []
}

private actor TestCloud: WishlistRemote {
    private var records: [UUID: WishlistChange] = [:]
    private var account = "synthetic-account"
    private var acceptsUploads = true

    func accountID() -> String { account }
    func changes() -> [WishlistChange] { Array(records.values) }

    func upload(_ changes: [WishlistChange]) throws {
        if !acceptsUploads {
            if let first = changes.first { records[first.id] = first }
            throw CheckFailure.offline
        }
        for change in changes {
            if let existing = records[change.id], existing != change {
                throw WishlistError.invalidChange
            }
            records[change.id] = change
        }
    }

    func setUploads(_ allowed: Bool) { acceptsUploads = allowed }
    func changeAccount() { account = "different-synthetic-account" }
}

@main
struct WishlistChecks {
    static func main() async throws {
        let temporary = FileManager.default.temporaryDirectory.appending(path: UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: temporary) }
        let phone = try WishlistStore(directory: temporary.appending(path: "phone"))
        let extensionStore = try WishlistStore(directory: phone.directory)
        let mac = try WishlistStore(directory: temporary.appending(path: "mac"))
        let cloud = TestCloud()

        for invalid in ["", "javascript:alert(1)", "file:///tmp/test", "https:///x", "https://a:b@example.test",
                        "https://example.test/a b", "example.test"] {
            try check(WishlistLink.parseURL(invalid) == nil, "Accepted invalid link: \(invalid)")
        }
        let shared = try unwrap(WishlistLink.fromSharedText(
            "Desk lamp\nTake a look: https://example.com/item?color=gold&size=2. Thanks!"
        ))
        try check(shared.title == "Desk lamp", "Product title was lost")
        try check(shared.url.absoluteString == "https://example.com/item?color=gold&size=2", "Shared URL was altered")
        let shortened = try unwrap(WishlistLink.fromSharedText("https://a.co/d/ABCxyz"))
        try check(shortened.url.absoluteString == "https://a.co/d/ABCxyz", "Shortened Amazon URL was altered")

        try extensionStore.save(url: shared.url.absoluteString, title: shared.title)
        let duplicate = try phone.save(url: "HTTPS://EXAMPLE.COM:443/item?color=gold&size=2#section", title: "Same")
        try check(!duplicate, "Equivalent URL was duplicated")
        let offlinePhone = try WishlistStore(directory: phone.directory)
        let snapshot = try offlinePhone.items()
        try check(snapshot.count == 1, "Shared entry did not survive reopening")
        try check(WishlistLink.export(snapshot) == "Wishlist\n\nDesk lamp\nhttps://example.com/item?color=gold&size=2",
                  "Notes export lost the title or link")
        try check(WishlistLink.export(snapshot, heading: false) ==
                  "Desk lamp\nhttps://example.com/item?color=gold&size=2", "Single share had the wrong content")

        try await withThrowingTaskGroup(of: Void.self) { group in
            for index in 0..<12 {
                let writer = index.isMultiple(of: 2) ? phone : extensionStore
                group.addTask {
                    try writer.save(url: "https://example.com/item?id=\(index)", title: "Item \(index)")
                    _ = try writer.items()
                }
            }
            try await group.waitForAll()
        }
        try check(try phone.items().count == 13, "Concurrent app and extension writes lost distinct links")
        try mac.save(url: shared.url.absoluteString, title: "Same product, independently captured")
        try mac.save(url: "https://example.com/from-mac", title: "From Mac")

        await cloud.setUploads(false)
        do {
            try await WishlistSync.run(store: phone, remote: cloud)
            throw CheckFailure.failed("Interrupted sync appeared successful")
        } catch CheckFailure.offline {
            try check(try phone.items().count == 13, "Interrupted sync lost a local change")
        }
        await cloud.setUploads(true)
        try await WishlistSync.run(store: mac, remote: cloud)
        try await WishlistSync.run(store: phone, remote: cloud)
        try await WishlistSync.run(store: mac, remote: cloud)
        try check(try phone.items() == mac.items(), "Devices did not converge after retry")
        try check(try phone.items().count == 14, "Independently captured duplicates did not collapse")
        try check(await cloud.changes().count == 15, "Retry did not preserve exactly one record per change")

        let product = try unwrap(phone.items().first { $0.url == shared.url })
        try phone.remove(product)
        try await WishlistSync.run(store: mac, remote: cloud)
        try check(try mac.items().contains { $0.url == shared.url }, "An offline edit leaked before sync")
        try await WishlistSync.run(store: phone, remote: cloud)
        try await WishlistSync.run(store: mac, remote: cloud)
        try check(try mac.items().count == 13, "Removal did not catch all observed duplicates")
        try check(try mac.items() == phone.items(), "Removal did not converge")

        let fresh = try WishlistStore(directory: temporary.appending(path: "fresh"))
        for change in await cloud.changes().filter({ $0.addition == nil }) { try fresh.append(change) }
        for change in await cloud.changes().filter({ $0.addition != nil }) { try fresh.append(change) }
        try check(try fresh.items() == mac.items(), "Out-of-order changes restored removed items")
        try check(try mac.save(url: shared.url.absoluteString, title: "Saved again"), "Could not save a removed link again")
        try await WishlistSync.run(store: mac, remote: cloud)
        try await WishlistSync.run(store: phone, remote: cloud)
        try check(try phone.items().first?.title == "Saved again", "Re-added item did not sync")

        await cloud.changeAccount()
        do {
            try await WishlistSync.run(store: phone, remote: cloud)
            throw CheckFailure.failed("Different iCloud account received local changes")
        } catch WishlistError.differentCloudAccount {
            try check(try phone.items().count == 14, "Account mismatch affected local items")
        }
        try await multipleLists(in: temporary)
        try await itemDetails(in: temporary)
        print("Wishlist checks passed: capture, validation, export, concurrent persistence, sync retry, removals, account pairing, legacy migration, list metadata, scoped duplicates and moves.")
    }

    static func itemDetails(in temporary: URL) async throws {
        let phone = try WishlistStore(directory: temporary.appending(path: "details-phone"))
        let mac = try WishlistStore(directory: temporary.appending(path: "details-mac"))
        let cloud = TestCloud()
        let listID = try phone.saveList(title: "Gifts", recipient: "", description: "")
        do {
            try phone.save(url: "", title: "")
            throw CheckFailure.failed("Saved an empty item")
        } catch WishlistError.missingItemName {}
        do {
            try phone.save(url: "invalid", title: "Lamp")
            throw CheckFailure.failed("Accepted an invalid supplied link")
        } catch WishlistError.invalidLink {}
        try phone.save(url: "", title: "Reading lamp", description: "Brass shade")
        let item = try unwrap(phone.items().first)
        try check(item.url == nil && item.description == "Brass shade", "Name-only item lost details")
        try phone.edit(item, url: "", title: "Desk lamp", description: "Brass shade\nWarm light")
        let edited = try unwrap(phone.items().first)
        try check(edited.stableID == item.stableID && edited.title == "Desk lamp", "Edit replaced the item identity")
        try phone.move(edited, to: listID)
        try await WishlistSync.run(store: phone, remote: cloud)
        try await WishlistSync.run(store: mac, remote: cloud)
        let items = try mac.items(in: listID)
        try check(WishlistLink.export(items, heading: false) == "Desk lamp\nBrass shade\nWarm light",
                  "Name or description was lost during export, move, or sync")
        try check(try mac.items().isEmpty, "Edit or move restored an older item")
    }

    static func multipleLists(in temporary: URL) async throws {
        let phone = try WishlistStore(directory: temporary.appending(path: "multi-phone"))
        let mac = try WishlistStore(directory: temporary.appending(path: "multi-mac"))
        let cloud = TestCloud()
        let url = URL(string: "https://example.com/legacy")!
        let legacyLink = LegacyChange.Link(id: UUID(), title: "Original", url: url, addedAt: .now)
        let legacy = LegacyChange(id: legacyLink.id, addition: legacyLink)
        try JSONEncoder().encode(legacy).write(to: phone.directory.appending(path: legacy.id.uuidString + ".wish"))
        let original = try unwrap(phone.items().first)
        try check(original.owningListID == WishlistList.personalID, "Original link did not map to My Wishlist")
        try check(try phone.library().list(WishlistList.personalID)?.title == "My Wishlist", "Default list was missing")

        let birthday = try phone.saveList(title: "Birthday", recipient: "Alex", description: "October")
        let books = try phone.saveList(title: "Books", recipient: "Alex", description: "")
        let skiing = try phone.saveList(title: "Skiing", recipient: "Sam", description: "")
        try check(try phone.library().activeLists.count == 4, "Could not add multiple lists")
        try check(try phone.library().list(birthday)?.description == "October", "List description did not persist")
        for id in [birthday, books] {
            try check(try phone.save(url: url.absoluteString, title: "One in each list", listID: id),
                      "A URL already saved to a different list was rejected")
            try check(try !phone.save(url: url.absoluteString, title: "Duplicate", listID: id),
                      "Duplicate within a list was accepted")
        }
        try phone.move(original, to: skiing)
        try check(try phone.items().isEmpty && phone.items(in: skiing).map(\.title) == ["Original"],
                  "Moving the original link did not preserve its title and remove the source")
        try check(try phone.items(in: books).count == 1, "Moving a link changed another list")
        let birthdayItem = try unwrap(phone.items(in: birthday).first)
        try phone.move(birthdayItem, to: books)
        try check(try phone.items(in: birthday).isEmpty && phone.items(in: books).count == 1,
                  "Move to a list with the same URL did not collapse the duplicate")
        try phone.save(url: "https://example.com/birthday", title: "Birthday gift", listID: birthday)

        try phone.setArchived(true, id: birthday)
        try check(try !phone.library().activeLists.contains { $0.id == birthday },
                  "Archived list was shown as a destination")
        do {
            try phone.save(url: url.absoluteString, title: "Archived", listID: birthday)
            throw CheckFailure.failed("Share could save into an archived list")
        } catch WishlistError.archivedList {}
        try check(try phone.items(in: birthday).count == 1, "Archiving discarded list contents")
        try phone.setArchived(false, id: birthday)
        _ = try phone.saveList(title: "New title", recipient: "Sam", description: "", id: birthday)
        let reloaded = try WishlistStore(directory: phone.directory).library()
        let renamed = try unwrap(reloaded.list(birthday))
        try check(renamed.destinationTitle == "Sam · New title", "Rename and reassignment did not persist")
        let copy = WishlistLink.export(reloaded.items(in: birthday), title: renamed.destinationTitle)
        try check(copy == "Sam · New title\n\nBirthday gift\nhttps://example.com/birthday", "Export leaked another list")

        try await WishlistSync.run(store: phone, remote: cloud)
        try await WishlistSync.run(store: mac, remote: cloud)
        try check(try phone.library().lists == mac.library().lists, "List metadata did not sync")
        try check(try mac.items(in: skiing).map(\.title) == ["Original"] && mac.items().isEmpty,
                  "A replica did not apply the move as one change")

        _ = try phone.saveList(title: "Phone edit", recipient: "Sam", description: "", id: birthday)
        _ = try mac.saveList(title: "Mac edit", recipient: "Sam", description: "", id: birthday)
        try await WishlistSync.run(store: mac, remote: cloud)
        try await WishlistSync.run(store: phone, remote: cloud)
        try await WishlistSync.run(store: mac, remote: cloud)
        let replay = WishlistLibrary(changes: await cloud.changes().reversed())
        try check(try phone.library().lists == mac.library().lists && phone.library().lists == replay.lists,
                  "Concurrent list revisions did not converge on replay")
        try check(replay.items(in: skiing).map(\.title) == ["Original"] && replay.items(in: WishlistList.personalID).isEmpty,
                  "Out-of-order move replay duplicated or lost the original link")
    }

    static func unwrap<T>(_ value: T?) throws -> T {
        guard let value else { throw CheckFailure.failed("Missing fixture value") }
        return value
    }
}
