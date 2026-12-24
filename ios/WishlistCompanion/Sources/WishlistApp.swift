import SwiftUI
#if os(iOS)
import UIKit
#else
import AppKit
#endif

@MainActor
final class WishlistModel: ObservableObject {
    @Published private(set) var library = WishlistLibrary()
    @Published private(set) var isSyncing = false
    @Published private(set) var lastSync: Date?
    @Published private(set) var syncMessage: String?
    @Published var storageError: String?
    private var store: WishlistStore?
    private var needsAnotherSync = false

    func reload() {
        do {
            if store == nil { store = try WishlistStore.installed() }
            if let store { library = try store.library() }
        } catch {
            storageError = error.localizedDescription
        }
    }

    func add(link: String, title: String, description: String, to id: UUID) throws {
        try update { store in
            guard try store.save(url: link, title: title, description: description, listID: id) else {
                throw WishlistError.duplicateItem
            }
        }
    }

    func edit(_ item: WishlistLink, link: String, title: String, description: String) throws {
        try update { try $0.edit(item, url: link, title: title, description: description) }
    }

    func saveList(title: String, recipient: String, description: String, id: UUID?) throws -> UUID {
        try update { try $0.saveList(title: title, recipient: recipient, description: description, id: id) }
    }

    func setArchived(_ archived: Bool, id: UUID) {
        perform { try $0.setArchived(archived, id: id) }
    }

    func remove(_ item: WishlistLink) {
        perform { try $0.remove(item) }
    }

    func move(_ item: WishlistLink, to id: UUID) {
        perform { try $0.move(item, to: id) }
    }

    private func perform(_ operation: (WishlistStore) throws -> Void) {
        do { try update(operation) } catch { storageError = error.localizedDescription }
    }

    @discardableResult
    private func update<T>(_ operation: (WishlistStore) throws -> T) throws -> T {
        guard let store else { throw WishlistError.unavailableStorage }
        let result = try operation(store)
        reload()
        Task { await sync() }
        return result
    }

    func sync() async {
        reload()
        guard let store, WishlistCloud.canSync else {
            syncMessage = "iCloud requires a provisioned build."
            return
        }
        if isSyncing {
            needsAnotherSync = true
            return
        }
        isSyncing = true
        defer { isSyncing = false }
        repeat {
            needsAnotherSync = false
            do {
                try await WishlistSync.run(store: store, remote: WishlistCloud())
                lastSync = .now
                syncMessage = nil
            } catch is CancellationError {
                return
            } catch let error as WishlistError {
                syncMessage = error.localizedDescription
            } catch {
                syncMessage = "iCloud sync paused. Try again when connected."
            }
            reload()
        } while needsAnotherSync && !Task.isCancelled
    }
}

@main
struct WishlistApp: App {
    var body: some Scene {
        WindowGroup {
            WishlistScreen()
        }
        #if os(macOS)
        .defaultSize(width: 660, height: 580)
        #endif
    }
}

private let wishlistAccent = Color(red: 0.41, green: 0.24, blue: 0.52)

private struct WishlistScreen: View {
    @StateObject private var model = WishlistModel()
    @Environment(\.scenePhase) private var scenePhase
    @State private var path: [UUID] = []
    @State private var search = ""
    @State private var showArchived = false
    @State private var isCreating = false

    private var groups: [ListGroup] {
        let filtered = model.library.lists.filter { list in
            guard (list.archivedAt != nil) == showArchived else { return false }
            return search.isEmpty || list.destinationTitle.localizedStandardContains(search) ||
                list.description?.localizedStandardContains(search) == true
        }
        let grouped = Dictionary(grouping: filtered) { list in
            list.recipient?.folding(options: .caseInsensitive, locale: .current)
        }
        return grouped.map { key, lists in
            ListGroup(id: key, name: lists.first?.recipient ?? "Personal", lists: lists)
        }.sorted {
            if $0.id == nil { return $1.id != nil }
            if $1.id == nil { return false }
            return $0.name.localizedStandardCompare($1.name) == .orderedAscending
        }
    }

    var body: some View {
        NavigationStack(path: $path) {
            VStack(spacing: 0) {
                if groups.isEmpty {
                    if !search.isEmpty {
                        ContentUnavailableView.search(text: search)
                    } else if showArchived {
                        ContentUnavailableView("No archived wishlists", systemImage: "archivebox")
                    } else {
                        ContentUnavailableView {
                            Label("No active wishlists", systemImage: "gift")
                        } actions: {
                            Button("New Wishlist", systemImage: "plus") { isCreating = true }
                                .buttonStyle(.borderedProminent)
                        }
                    }
                } else {
                    List(groups) { group in
                        Section(group.name) {
                            ForEach(group.lists) { list in
                                NavigationLink(value: list.id) { listRow(list) }
                            }
                        }
                    }
                    #if os(iOS)
                    .listStyle(.insetGrouped)
                    .refreshable { await model.sync() }
                    #else
                    .listStyle(.inset)
                    #endif
                }
                Divider()
                syncFooter
            }
            .onAppear { model.reload() }
            .navigationTitle(showArchived ? "Archived Wishlists" : "Wishlists")
            .navigationDestination(for: UUID.self) { id in
                if model.library.list(id) != nil {
                    WishlistDetail(model: model, id: id)
                }
            }
            .searchable(text: $search, prompt: "Find a person or list")
            .toolbar {
                ToolbarItemGroup(placement: .primaryAction) {
                    Button(showArchived ? "Active Wishlists" : "Archived Wishlists",
                           systemImage: showArchived ? "tray" : "archivebox") { showArchived.toggle() }
                    Button("New Wishlist", systemImage: "plus") { isCreating = true }
                        .keyboardShortcut("n", modifiers: .command)
                }
            }
        }
        .tint(wishlistAccent)
        .sheet(isPresented: $isCreating) {
            EditWishlistSheet { title, person, description in
                let id = try model.saveList(title: title, recipient: person, description: description, id: nil)
                showArchived = false
                isCreating = false
                path.append(id)
            }
        }
        .alert("Wishlist", isPresented: Binding(
            get: { model.storageError != nil },
            set: { if !$0 { model.storageError = nil } }
        )) {
            Button("OK") { model.storageError = nil }
        } message: {
            Text(model.storageError ?? "")
        }
        .task(id: scenePhase) {
            guard scenePhase == .active else { return }
            while !Task.isCancelled {
                await model.sync()
                do { try await Task.sleep(for: .seconds(30)) } catch { break }
            }
        }
    }

    private func listRow(_ list: WishlistList) -> some View {
        HStack(spacing: 12) {
            Image(systemName: "gift")
                .foregroundStyle(wishlistAccent)
                .padding(9)
                .background(wishlistAccent.opacity(0.12), in: RoundedRectangle(cornerRadius: 10))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                Text(list.title).font(.body.weight(.semibold))
                if let description = list.description {
                    Text(description).font(.subheadline).foregroundStyle(.secondary).lineLimit(2)
                }
            }
            Spacer()
            Text(model.library.items(in: list.id).count, format: .number)
                .foregroundStyle(.secondary)
                .accessibilityLabel("\(model.library.items(in: list.id).count) saved items")
        }
        .padding(.vertical, 5)
    }

    private var syncFooter: some View {
        HStack {
            Group {
                if model.isSyncing {
                    Label("Syncing with iCloud…", systemImage: "arrow.triangle.2.circlepath")
                } else if let message = model.syncMessage {
                    Label(message, systemImage: "icloud.slash")
                } else if let date = model.lastSync {
                    Label {
                        Text("Synced \(date, style: .relative) ago")
                    } icon: {
                        Image(systemName: "checkmark.icloud")
                    }
                } else {
                    Label("iCloud sync", systemImage: "icloud")
                }
            }
            .font(.footnote)
            .foregroundStyle(.secondary)
            Spacer()
            Button("Sync Now", systemImage: "arrow.clockwise") { Task { await model.sync() } }
                .labelStyle(.iconOnly)
                .buttonStyle(.borderless)
                .disabled(model.isSyncing)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 10)
    }

}

private struct ListGroup: Identifiable {
    let id: String?
    let name: String
    let lists: [WishlistList]
}

private struct WishlistDetail: View {
    @ObservedObject var model: WishlistModel
    let id: UUID
    @State private var search = ""
    @State private var isAdding = false
    @State private var editingItem: WishlistLink?
    @State private var isEditing = false
    @State private var copied = false

    private var list: WishlistList { model.library.list(id) ?? .personal }
    private var items: [WishlistLink] { model.library.items(in: id) }
    private var archived: Bool { list.archivedAt != nil }
    private var export: String { WishlistLink.export(items, title: list.destinationTitle) }
    private var matches: [WishlistLink] {
        guard !search.isEmpty else { return items }
        return items.filter {
            $0.title.localizedStandardContains(search) ||
                $0.description?.localizedStandardContains(search) == true ||
                $0.url?.absoluteString.localizedStandardContains(search) == true
        }
    }

    var body: some View {
        Group {
            if items.isEmpty {
                ContentUnavailableView {
                    Label("No saved items", systemImage: "bookmark")
                } actions: {
                    if !archived {
                        Button("Add Item", systemImage: "plus") { isAdding = true }
                            .buttonStyle(.borderedProminent)
                    }
                }
            } else if matches.isEmpty {
                ContentUnavailableView.search(text: search)
            } else {
                List(matches) { item in
                    row(item)
                }
                #if os(iOS)
                .listStyle(.insetGrouped)
                #else
                .listStyle(.inset)
                #endif
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            if list.recipient != nil || list.description != nil || archived {
                VStack(alignment: .leading, spacing: 3) {
                    if archived { Label("Archived", systemImage: "archivebox").font(.caption) }
                    if let recipient = list.recipient { Label(recipient, systemImage: "person").font(.subheadline) }
                    if let description = list.description { Text(description).font(.subheadline) }
                }
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.horizontal, 20)
                .padding(.vertical, 8)
                .background(.background)
            }
        }
        .onAppear { model.reload() }
        .navigationTitle(list.title)
        .searchable(text: $search, prompt: "Find an item")
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                if !items.isEmpty {
                    Menu {
                        ShareLink(item: export) {
                            Label("Export Wishlist", systemImage: "square.and.arrow.up")
                        }
                        Button("Copy Wishlist", systemImage: "document.on.document") { copy(export) }
                    } label: {
                        Label("Share Wishlist", systemImage: "square.and.arrow.up")
                    }
                }
                Menu {
                    Button("Edit Wishlist", systemImage: "pencil") { isEditing = true }
                    Button(archived ? "Restore Wishlist" : "Archive Wishlist",
                           systemImage: archived ? "tray.and.arrow.up" : "archivebox") {
                        model.setArchived(!archived, id: list.id)
                    }
                } label: {
                    Label("Wishlist Options", systemImage: "ellipsis.circle")
                }
                if !archived { Button("Add Item", systemImage: "plus") { isAdding = true } }
            }
        }
        .sheet(isPresented: $isAdding) {
            ItemSheet { link, title, description in
                try model.add(link: link, title: title, description: description, to: list.id)
                isAdding = false
            }
        }
        .sheet(item: $editingItem) { item in
            ItemSheet(item: item) { link, title, description in
                try model.edit(item, link: link, title: title, description: description)
                editingItem = nil
            }
        }
        .sheet(isPresented: $isEditing) {
            EditWishlistSheet(list: list) { title, person, description in
                _ = try model.saveList(title: title, recipient: person, description: description, id: list.id)
                isEditing = false
            }
        }
        .alert("Wishlist copied", isPresented: $copied) { Button("OK", role: .cancel) {} }
    }

    private func row(_ item: WishlistLink) -> some View {
        Group {
            if let url = item.url {
                Link(destination: url) { itemLabel(item) }
                    .buttonStyle(.plain)
            } else {
                itemLabel(item)
            }
        }
        .contextMenu {
            ShareLink(item: WishlistLink.export([item], heading: false)) {
                Label("Share Item", systemImage: "square.and.arrow.up")
            }
            if !archived {
                Button("Edit Item", systemImage: "pencil") { editingItem = item }
                let destinations = model.library.activeLists.filter { $0.id != list.id }
                if !destinations.isEmpty {
                    Menu("Move to Wishlist", systemImage: "folder") {
                        ForEach(destinations) { destination in
                            Button(destination.destinationTitle) { model.move(item, to: destination.id) }
                        }
                    }
                }
                Button("Remove", systemImage: "trash", role: .destructive) { model.remove(item) }
            }
        }
        #if os(iOS)
        .swipeActions {
            if !archived {
                Button("Remove", systemImage: "trash", role: .destructive) { model.remove(item) }
                Button("Edit Item", systemImage: "pencil") { editingItem = item }
            }
        }
        #endif
    }

    private func itemLabel(_ item: WishlistLink) -> some View {
        HStack(spacing: 12) {
            Image(systemName: "bookmark.fill")
                .foregroundStyle(wishlistAccent)
                .padding(9)
                .background(wishlistAccent.opacity(0.12), in: RoundedRectangle(cornerRadius: 10))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 3) {
                Text(item.title).font(.body.weight(.semibold)).foregroundStyle(.primary)
                if let description = item.description {
                    Text(description).font(.subheadline).foregroundStyle(.secondary)
                }
                if let host = item.host {
                    Text(host).font(.subheadline).foregroundStyle(.secondary)
                }
            }
            Spacer()
            if item.url != nil {
                Image(systemName: "arrow.up.right")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.secondary)
                    .accessibilityHidden(true)
            }
        }
        .padding(.vertical, 5)
        .contentShape(Rectangle())
    }

    private func copy(_ text: String) {
        #if os(iOS)
        UIPasteboard.general.string = text
        #else
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
        #endif
        copied = true
    }
}

private struct EditWishlistSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var title: String
    @State private var person: String
    @State private var description: String
    @State private var error: String?
    let isEditing: Bool
    let save: (String, String, String) throws -> Void

    init(list: WishlistList? = nil, save: @escaping (String, String, String) throws -> Void) {
        _title = State(initialValue: list?.title ?? "")
        _person = State(initialValue: list?.recipient ?? "")
        _description = State(initialValue: list?.description ?? "")
        isEditing = list != nil
        self.save = save
    }

    var body: some View {
        NavigationStack {
            Form {
                TextField("List name", text: $title)
                    .accessibilityLabel("List name")
                TextField("Person (optional)", text: $person)
                    .accessibilityLabel("Person (optional)")
                TextField("Description (optional)", text: $description, axis: .vertical)
                    .accessibilityLabel("Description (optional)")
                if let error { Text(error).foregroundStyle(.red) }
            }
            .formStyle(.grouped)
            .navigationTitle(isEditing ? "Edit Wishlist" : "New Wishlist")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", role: .cancel) { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        do { try save(title, person, description) } catch { self.error = error.localizedDescription }
                    }
                    .disabled(title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
        }
        #if os(macOS)
        .frame(minWidth: 420, minHeight: 250)
        #endif
    }
}

private struct ItemSheet: View {
    @Environment(\.dismiss) private var dismiss
    @State private var link: String
    @State private var title: String
    @State private var description: String
    @State private var error: String?
    let isEditing: Bool
    let save: (String, String, String) throws -> Void

    init(item: WishlistLink? = nil, save: @escaping (String, String, String) throws -> Void) {
        _link = State(initialValue: item?.url?.absoluteString ?? "")
        _title = State(initialValue: item?.title ?? "")
        _description = State(initialValue: item?.description ?? "")
        isEditing = item != nil
        self.save = save
    }

    var body: some View {
        NavigationStack {
            Form {
                if let error { Text(error).foregroundStyle(.red) }
                TextField("Name", text: $title)
                    .accessibilityLabel("Name")
                TextField("Description (optional)", text: $description, axis: .vertical)
                    .accessibilityLabel("Description (optional)")
                TextField("Link (optional)", text: $link, prompt: Text("https://"))
                    .accessibilityLabel("Link (optional)")
                    #if os(iOS)
                    .keyboardType(.URL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    #endif
            }
            .formStyle(.grouped)
            .navigationTitle(isEditing ? "Edit Item" : "Add Item")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", role: .cancel) { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        do { try save(link, title, description) }
                        catch { self.error = error.localizedDescription }
                    }
                }
            }
        }
        #if os(macOS)
        .frame(minWidth: 420, minHeight: 250)
        #endif
    }
}
