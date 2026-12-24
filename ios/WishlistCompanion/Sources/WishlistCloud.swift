import CloudKit
import Foundation
#if os(macOS)
import Security
#endif

struct WishlistCloud: WishlistRemote {
    static let containerID = "iCloud.ki.wishlist.companion"
    static var canSync: Bool {
        #if WISHLIST_LOCAL_ONLY
        false
        #elseif os(macOS)
        guard let task = SecTaskCreateFromSelf(nil),
              let identifiers = SecTaskCopyValueForEntitlement(
                task, "com.apple.developer.icloud-container-identifiers" as CFString, nil
              ) as? [String] else { return false }
        return identifiers.contains(containerID)
        #else
        true
        #endif
    }

    private let container = CKContainer(identifier: containerID)
    private let zone = CKRecordZone.ID(zoneName: "Wishlist-v1")
    private let recordType = "WishlistChange"

    private var database: CKDatabase { container.privateCloudDatabase }

    func accountID() async throws -> String {
        guard try await container.accountStatus() == .available else {
            throw WishlistError.cloudAccountUnavailable
        }
        return try await container.userRecordID().recordName
    }

    func changes() async throws -> [WishlistChange] {
        do {
            return try await fetchZone()
        } catch let error as CKError where error.code == .zoneNotFound || error.code == .userDeletedZone {
            _ = try await database.save(CKRecordZone(zoneID: zone))
            return try await fetchZone()
        }
    }

    private func fetchZone() async throws -> [WishlistChange] {
        var token: CKServerChangeToken?
        var changes: [WishlistChange] = []
        repeat {
            try Task.checkCancellation()
            let page = try await database.recordZoneChanges(inZoneWith: zone, since: token,
                                                            desiredKeys: ["payload"], resultsLimit: 200)
            for result in page.modificationResultsByID.values {
                let record = try result.get().record
                guard record.recordType == recordType else { continue }
                changes.append(try decode(record))
            }
            if !page.moreComing { return changes }
            token = page.changeToken
        } while true
    }

    func upload(_ changes: [WishlistChange]) async throws {
        for start in stride(from: 0, to: changes.count, by: 50) {
            try Task.checkCancellation()
            let batch = changes[start..<min(start + 50, changes.count)]
            var expected: [CKRecord.ID: WishlistChange] = [:]
            let records = try batch.map { change in
                let id = CKRecord.ID(recordName: change.id.uuidString, zoneID: zone)
                let record = CKRecord(recordType: recordType, recordID: id)
                record["payload"] = try JSONEncoder().encode(change)
                expected[id] = change
                return record
            }
            let result = try await database.modifyRecords(saving: records, deleting: [],
                                                          savePolicy: .ifServerRecordUnchanged, atomically: false)
            for record in records {
                guard let outcome = result.saveResults[record.recordID] else { throw WishlistError.invalidChange }
                do {
                    _ = try outcome.get()
                } catch let error as CKError where error.code == .serverRecordChanged {
                    guard let server = error.serverRecord, try decode(server) == expected[record.recordID] else {
                        throw WishlistError.invalidChange
                    }
                }
            }
        }
    }

    private func decode(_ record: CKRecord) throws -> WishlistChange {
        guard let payload = record["payload"] as? Data else { throw WishlistError.invalidChange }
        let change = try JSONDecoder().decode(WishlistChange.self, from: payload)
        try change.validate()
        guard record.recordID.recordName == change.id.uuidString else { throw WishlistError.invalidChange }
        return change
    }
}
