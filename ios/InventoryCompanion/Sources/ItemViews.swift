import SwiftUI

struct ItemRow: View {
    let item: Item
    let canSave: Bool
    let edit: () -> Void
    let confirm: () -> Void

    var body: some View {
        HStack {
            Button(action: edit) {
                VStack(alignment: .leading, spacing: 5) {
                    Text(item.name).font(.headline).foregroundStyle(.primary)
                    Text([item.amount, item.location].filter { !$0.isEmpty }.joined(separator: " · "))
                        .font(.subheadline).foregroundStyle(.secondary)
                    if let day = item.expires.flatMap(Day.date) {
                        let label = item.flags.contains("expired") ? "Expired" : "Expires"
                        Label("\(label) \(day.formatted(date: .abbreviated, time: .omitted))", systemImage: "calendar")
                            .font(.caption)
                            .foregroundStyle(Filter.dates.includes(item) ? Color.red : Color.secondary)
                    }
                    if Filter.low.includes(item) {
                        Label(item.minimum.flatMap { $0 > 0 ? "Restock to \($0.formatted()) \(item.unit)" : nil } ?? "Restock", systemImage: "cart")
                            .font(.caption.bold()).foregroundStyle(.orange)
                    }
                    if Filter.check.includes(item) {
                        Text("Needs a check").font(.caption).foregroundStyle(.secondary)
                    } else if let confirmed = item.confirmed, let who = item.confirmed_by {
                        Text("Checked by \(who) · \(Date(timeIntervalSince1970: confirmed).formatted(date: .abbreviated, time: .shortened))")
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("View and edit item details")
            Button(action: confirm) {
                Image(systemName: Filter.check.includes(item) ? "circle" : "checkmark.circle.fill")
                    .font(.title2).frame(width: 44, height: 44)
            }
            .buttonStyle(.borderless)
            .disabled(!canSave)
            .accessibilityLabel("Confirm \(item.name), \(item.amount)")
        }
        .padding(.vertical, 5)
    }
}

struct EditTarget: Identifiable {
    let id = UUID()
    let inventory: String
    let item: Item?
}

struct ItemEditor: View {
    @ObservedObject var store: InventoryStore
    let target: EditTarget
    @Environment(\.dismiss) private var dismiss
    @State private var name: String
    @State private var quantity: String
    @State private var unit: String
    @State private var location: String
    @State private var notes: String
    @State private var minimum: String
    @State private var dated: Bool
    @State private var expires: Date
    @State private var error: String?
    @FocusState private var focusName: Bool

    init(store: InventoryStore, target: EditTarget) {
        self.store = store
        self.target = target
        let item = target.item
        _name = State(initialValue: item?.name ?? "")
        _quantity = State(initialValue: item?.quantity.description ?? "1")
        _unit = State(initialValue: item?.unit ?? "")
        _location = State(initialValue: item?.location ?? "")
        _notes = State(initialValue: item?.notes ?? "")
        _minimum = State(initialValue: item?.minimum?.description ?? "")
        _dated = State(initialValue: item?.expires != nil)
        _expires = State(initialValue: item?.expires.flatMap(Day.date) ?? Date())
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Item name", text: $name).focused($focusName)
                    LabeledContent("Quantity") {
                        TextField("0", text: $quantity).keyboardType(.decimalPad).multilineTextAlignment(.trailing)
                    }
                    LabeledContent("Unit") {
                        TextField("kg, jars, pairs…", text: $unit).multilineTextAlignment(.trailing)
                    }
                }
                Section {
                    TextField("Location", text: $location)
                    TextField("Notes", text: $notes, axis: .vertical).lineLimit(2...6)
                }
                Section {
                    LabeledContent("Restock level") {
                        TextField("Optional", text: $minimum).keyboardType(.decimalPad).multilineTextAlignment(.trailing)
                    }
                    Toggle("Expiry date", isOn: $dated)
                    if dated {
                        DatePicker("Expires", selection: $expires, displayedComponents: .date)
                    }
                } footer: {
                    Text("The Mac checks stock levels and dates when you refresh.")
                }
                if let item = target.item {
                    Section {
                        if let stamp = item.confirmed, let who = item.confirmed_by {
                            Text("Checked by \(who) on \(Date(timeIntervalSince1970: stamp).formatted())")
                        } else {
                            Text("Not checked yet")
                        }
                    } footer: {
                        Text("Saving a change clears the previous check. Tap the circle in the list to confirm the quantity.")
                    }
                }
                if store.copy?.pending != nil {
                    Text("Resolve your previous change in the list before saving.")
                }
            }
            .disabled(store.busy)
            .navigationTitle(target.item == nil ? "Add item" : "Edit item")
            .navigationBarTitleDisplayMode(.inline)
            .interactiveDismissDisabled(store.busy)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }.disabled(store.busy)
                }
                ToolbarItem(placement: .confirmationAction) {
                    if store.busy { ProgressView() }
                    else { Button("Save", action: save).disabled(!store.canSave) }
                }
            }
            .alert("Check item details", isPresented: Binding(get: { error != nil }, set: { if !$0 { error = nil } })) {
                Button("OK", role: .cancel) {}
            } message: { Text(error ?? "") }
        }
        .onAppear { focusName = target.item == nil }
    }

    private func save() {
        do {
            let fields = try Fields(name: name.trimmingCharacters(in: .whitespacesAndNewlines),
                quantity: Fields.number(quantity), unit: unit.trimmingCharacters(in: .whitespaces),
                location: location.trimmingCharacters(in: .whitespaces), notes: notes,
                minimum: minimum.isEmpty ? nil : Fields.number(minimum), expires: dated ? Day.string(expires) : nil)
            try fields.validate()
            let mutation = Mutation(inventory: target.inventory, previous: target.item, fields: fields)
            Task {
                if await store.submit(mutation) { dismiss() }
                else { error = store.message ?? "Wait for the refresh to finish and try again." }
            }
        } catch { self.error = error.localizedDescription }
    }
}
