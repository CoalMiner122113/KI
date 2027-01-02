import SwiftUI

@main
struct InventoryApp: App {
    @StateObject private var store = InventoryStore()
    @Environment(\.scenePhase) private var phase
    @Environment(\.colorScheme) private var scheme

    var body: some Scene {
        WindowGroup {
            NavigationStack {
                if store.connection == nil {
                    ConnectView(store: store)
                } else {
                    InventoryList(store: store)
                }
            }
            .tint(scheme == .dark ? .mint : Color(red: 0.02, green: 0.39, blue: 0.36))
            .task { await store.refresh() }
            .onChange(of: phase) { _, next in
                if next == .active { Task { await store.refresh() } }
            }
        }
    }
}

struct ConnectView: View {
    @ObservedObject var store: InventoryStore
    @State private var address = ""
    @State private var token = ""

    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 12) {
                    Image(systemName: "shippingbox.fill")
                        .font(.system(size: 42)).foregroundStyle(.tint)
                    Text("Inventory").font(.largeTitle.bold())
                    Text("Check what’s at home and update it on the go.")
                        .foregroundStyle(.secondary)
                }.listRowBackground(Color.clear)
            }
            Section {
                TextField("https://mac.example.ts.net", text: $address)
                    .keyboardType(.URL).accessibilityLabel("Private HTTPS address")
                SecureField("Inventory token", text: $token)
            } header: {
                Text("Connect to your Mac")
            } footer: {
                Text("In Inventory on the Mac, open Sharing & iPhone for your private address and token. Each person needs their own token.")
            }
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            if let message = store.message {
                Section {
                    Label(message, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
                }
            }
            Section {
                Button {
                    Task { await store.connect(address: address, token: token) }
                } label: {
                    Group {
                        if store.busy { ProgressView().tint(.white) }
                        else { Text("Connect").bold() }
                    }.frame(maxWidth: .infinity, minHeight: 32)
                }
                .buttonStyle(.borderedProminent)
                .disabled(store.busy || address.isEmpty || token.isEmpty)
                .listRowBackground(Color.clear).listRowInsets(EdgeInsets())
            }
        }
        .scrollDismissesKeyboard(.interactively)
    }
}

struct InventoryList: View {
    @ObservedObject var store: InventoryStore
    @State private var selection: String?
    @State private var filter: Filter = .all
    @State private var query = ""
    @State private var editing: EditTarget?
    @State private var forgetting = false
    @State private var dismissing = false

    private var inventories: [Inventory] { store.copy?.snapshot.inventories ?? [] }
    private var inventory: Inventory? {
        inventories.first { $0.id == selection } ?? inventories.first
    }

    var body: some View {
        List {
            if let inventory {
                Section {
                    filters(inventory)
                        .listRowBackground(Color.clear)
                        .listRowInsets(EdgeInsets())
                        .listRowSeparator(.hidden)
                    let items = inventory.matching(filter, query)
                    if items.isEmpty {
                        empty(inventory)
                    } else {
                        ForEach(items) { item in
                            ItemRow(item: item, canSave: store.canSave) {
                                editing = EditTarget(inventory: inventory.id, item: item)
                            } confirm: {
                                Task {
                                    await store.submit(Mutation(inventory: inventory.id, previous: item, fields: nil))
                                }
                            }
                        }
                    }
                }
            } else if let snapshot = store.copy?.snapshot {
                ContentUnavailableView("No inventories", systemImage: "tray",
                    description: Text(snapshot.role == "owner" ? "Create an inventory on the Mac." :
                        "Ask the owner to share an inventory on the Mac. Then pull to refresh."))
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            VStack(alignment: .leading, spacing: 0) {
                freshness
                if let pending = store.copy?.pending {
                    pendingView(pending)
                } else if let message = store.message {
                    Label(message, systemImage: "exclamationmark.triangle")
                        .font(.callout)
                        .padding(.horizontal, 20).padding(.bottom, 10)
                        .accessibilityAddTraits(.isHeader)
                }
            }.background(.bar)
        }
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always),
                    prompt: "Search items, locations or notes")
        .navigationTitle(inventory?.name ?? "Inventory")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { toolbar }
        .refreshable { await store.refresh() }
        .onChange(of: inventory?.id) {
            filter = .all
            query = ""
            editing = nil
        }
        .sheet(item: $editing) { target in
            if inventory?.id == target.inventory {
                ItemEditor(store: store, target: target)
            }
        }
        .confirmationDialog("Remove this phone’s copy and token?", isPresented: $forgetting, titleVisibility: .visible) {
            Button("Disconnect", role: .destructive) { store.disconnect() }
        } message: {
            Text("Items on the Mac stay intact. You’ll need a token to reconnect.")
        }
        .confirmationDialog("Stop offering this retry?", isPresented: $dismissing, titleVisibility: .visible) {
            Button("Dismiss retry", role: .destructive) { store.dismissPending() }
        } message: {
            Text("Refresh and check the item first. The Mac may have received your change.")
        }
    }

    @ToolbarContentBuilder
    private var toolbar: some ToolbarContent {
        ToolbarItem(placement: .topBarLeading) {
            Menu {
                if let role = store.copy?.snapshot.role { Text("Connected as \(role)") }
                Button("Disconnect", systemImage: "rectangle.portrait.and.arrow.right", role: .destructive) {
                    forgetting = true
                }.disabled(store.busy)
            } label: { Label("Connection", systemImage: "person.crop.circle") }
        }
        if let inventory {
            ToolbarItem(placement: .principal) {
                Menu {
                    ForEach(inventories) { value in
                        Button {
                            selection = value.id
                        } label: {
                            if value.id == inventory.id { Label(value.name, systemImage: "checkmark") }
                            else { Text(value.name) }
                        }
                    }
                } label: {
                    HStack(spacing: 5) {
                        Text(inventory.name).font(.headline).lineLimit(1)
                        Image(systemName: "chevron.down.circle.fill").font(.caption).foregroundStyle(.secondary)
                    }
                }.accessibilityHint("Switch inventory")
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button("Add item", systemImage: "plus") {
                    editing = EditTarget(inventory: inventory.id, item: nil)
                }.disabled(!store.canSave)
            }
        }
    }

    private var freshness: some View {
        HStack(spacing: 8) {
            if store.busy { ProgressView().controlSize(.small) }
            if let copy = store.copy {
                Text("Updated \(copy.refreshed.formatted(date: .abbreviated, time: .shortened))")
            } else {
                Text(store.busy ? "Refreshing…" : "No local copy")
            }
            Spacer()
            Button("Refresh", systemImage: "arrow.clockwise") {
                Task { await store.refresh() }
            }.disabled(store.busy)
        }
        .font(.footnote).foregroundStyle(.secondary)
        .padding(.horizontal, 20).frame(minHeight: 44)
    }

    private func pendingView(_ pending: Mutation) -> some View {
        let list = inventories.first { $0.id == pending.inventory_id }
        let name = pending.item?.name ?? list?.items.first { $0.id == pending.item_id }?.name ?? "item"
        return VStack(alignment: .leading, spacing: 4) {
            Text("Couldn’t verify the change to \(name) in \(list?.name ?? "Inventory"). Refresh or retry safely.")
                .font(.callout).lineLimit(3)
            HStack {
                Button("Retry change") { Task { await store.retry() } }
                Spacer()
                Button("Dismiss") { dismissing = true }
            }.buttonStyle(.borderless).disabled(store.busy).frame(minHeight: 44)
        }.padding(.horizontal, 20)
    }

    private func filters(_ list: Inventory) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 7) {
                ForEach(Filter.allCases, id: \.self) { candidate in
                    let count = list.items.count(where: candidate.includes)
                    Button {
                        filter = candidate
                    } label: {
                        HStack(spacing: 5) {
                            Text(candidate.rawValue)
                            Text(count.formatted()).monospacedDigit().opacity(0.8)
                        }.font(.subheadline.weight(.medium))
                            .foregroundStyle(filter == candidate ? Color.white : Color.primary)
                            .padding(.horizontal, 12).padding(.vertical, 9)
                            .background(filter == candidate ? Color(red: 0.02, green: 0.39, blue: 0.36)
                                        : Color(uiColor: .secondarySystemGroupedBackground), in: Capsule())
                            .frame(minHeight: 44)
                    }
                    .buttonStyle(.plain)
                    .accessibilityAddTraits(filter == candidate ? .isSelected : [])
                }
            }
        }.padding(.bottom, 8)
    }

    @ViewBuilder
    private func empty(_ list: Inventory) -> some View {
        if list.items.isEmpty {
            ContentUnavailableView {
                Label("No items yet", systemImage: "shippingbox")
            } description: {
                Text("Add your first item to \(list.name).")
            } actions: {
                Button("Add item") { editing = EditTarget(inventory: list.id, item: nil) }.disabled(!store.canSave)
            }
        } else if !query.isEmpty {
            ContentUnavailableView.search(text: query)
        } else {
            ContentUnavailableView("All caught up", systemImage: "checkmark.seal",
                                   description: Text("No items match this filter."))
        }
    }
}
