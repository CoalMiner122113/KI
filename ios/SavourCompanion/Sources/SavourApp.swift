import SwiftUI

@main
struct SavourApp: App {
    @StateObject private var store = SavourStore()
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            NavigationStack {
                if let library = store.library {
                    Bookshelf(library: library)
                } else {
                    ConnectionScreen()
                }
            }
            .environmentObject(store)
            .tint(.tomato)
            .task(id: phase) {
                if phase == .active { await store.refresh() }
            }
        }
    }
}

extension Color {
    static let tomato = Color(red: 0.80, green: 0.24, blue: 0.11)
    static let paper = Color(uiColor: UIColor { traits in
        traits.userInterfaceStyle == .dark ? UIColor(white: 0.085, alpha: 1) :
            UIColor(red: 1, green: 0.994, blue: 0.98, alpha: 1)
    })
}

private struct ConnectionScreen: View {
    @EnvironmentObject private var store: SavourStore
    @Environment(\.dismiss) private var dismiss
    @Environment(\.colorScheme) private var colorScheme
    @State private var address = ""
    @State private var token = ""
    @State private var validation: String?
    @State private var confirming = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                if store.library == nil {
                    VStack(spacing: 4) {
                        if let path = Bundle.main.path(forResource: "pasta", ofType: "webp"),
                           let pasta = UIImage(contentsOfFile: path) {
                            let art = Image(uiImage: pasta).resizable().scaledToFit().frame(height: 148)
                                .accessibilityHidden(true)
                            if colorScheme == .dark {
                                art.colorInvert().hueRotation(.degrees(180)).blendMode(.screen)
                            } else {
                                art.blendMode(.multiply)
                            }
                        }
                        Text("Savour").font(.system(.largeTitle, design: .serif, weight: .semibold))
                        Text("Bring your recipes into the kitchen, even when your Mac is asleep.")
                            .multilineTextAlignment(.center).foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity).padding(.vertical)
                }
                Text(store.connection == nil ? "Connect to your Mac" : "Update connection")
                    .font(.system(.title2, design: .serif, weight: .semibold))
                Text("In Savour on your Mac, open iPhone & MCP and create an iPhone token.")
                    .foregroundStyle(.secondary)
                VStack(alignment: .leading, spacing: 8) {
                    Text("Private address").font(.subheadline.bold())
                    TextField("https://mac.example.ts.net", text: $address)
                        .keyboardType(.URL).textContentType(.URL)
                    Text("iPhone token").font(.subheadline.bold()).padding(.top, 6)
                    SecureField("Paste token", text: $token)
                }
                .autocorrectionDisabled().textInputAutocapitalization(.never).textFieldStyle(.roundedBorder)
                if let warning = validation ?? store.message {
                    Text(warning).font(.callout).foregroundStyle(.red)
                }
                Button {
                    validation = nil
                    do {
                        let input = try Connection(address: address, token: token)
                        let updating = store.library != nil
                        Task {
                            await store.refresh(using: input)
                            if updating && store.message == nil { dismiss() }
                        }
                    } catch { validation = error.localizedDescription }
                } label: {
                    Text(store.refreshing ? "Connecting…" : "Connect").frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent).controlSize(.large)
                .disabled(store.refreshing || token.isEmpty || address.isEmpty)
                if store.library != nil {
                    Divider()
                    Button("Forget this library", role: .destructive) { confirming = true }
                        .disabled(store.refreshing)
                        .confirmationDialog("Remove saved recipes, photos and this connection from your iPhone?",
                                            isPresented: $confirming, titleVisibility: .visible) {
                            Button("Forget library", role: .destructive) { store.forget() }
                        } message: { Text("The originals stay on your Mac. Revoke the token in iPhone & MCP.") }
                }
            }
            .padding(24)
        }
        .background(Color.paper)
        .onAppear { address = store.connection?.address.absoluteString ?? "" }
        .navigationTitle(store.library == nil ? "" : "Connection")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if store.library != nil {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } }
            }
        }
    }
}

private struct Bookshelf: View {
    let library: Library
    @EnvironmentObject private var store: SavourStore
    @State private var settings = false
    @State private var query = ""
    @State private var favorites = false
    @State private var selected: String?

    var body: some View {
        let results = library.search(query, cookbook: selected, favorites: favorites)
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 18) {
                filters
                if let issue = store.message {
                    Button { settings = true } label: {
                        Label("Using saved recipes. " + issue, systemImage: "icloud.slash")
                            .font(.callout).multilineTextAlignment(.leading)
                    }
                }
                if results.isEmpty {
                    if library.recipes.isEmpty {
                        ContentUnavailableView("No recipes yet", systemImage: "book",
                                               description: Text("Add your first recipe in Savour on your Mac."))
                    } else {
                        ContentUnavailableView("No matching recipes", systemImage: "magnifyingglass",
                                               description: Text("Try a different search or cookbook."))
                    }
                }
                ForEach(results) { recipe in
                    NavigationLink {
                        RecipeDetail(recipe: recipe, library: library)
                    } label: {
                        RecipeTile(recipe: recipe, hero: results.first?.id == recipe.id)
                    }
                    .buttonStyle(.plain)
                    Divider()
                }
                if let date = store.lastUpdate {
                    Text("Saved \(date.formatted(date: .abbreviated, time: .shortened))")
                        .font(.footnote).foregroundStyle(.secondary)
                }
            }
            .padding(.horizontal, 20).padding(.vertical, 12)
        }
        .background(Color.paper)
        .scrollDismissesKeyboard(.immediately)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .principal) {
                Text("Savour").font(.system(.title2, design: .serif, weight: .bold))
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button { Task { await store.refresh() } } label: {
                    if store.refreshing { ProgressView() }
                    else { Label("Refresh", systemImage: "arrow.clockwise") }
                }.disabled(store.refreshing || store.connection == nil)
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button { settings = true } label: { Label("Connection", systemImage: "gearshape") }
            }
        }
        .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always),
                    prompt: "Search recipes and ingredients")
        .refreshable { await store.refresh() }
        .sheet(isPresented: $settings) { NavigationStack { ConnectionScreen() } }
        .onChange(of: library.revision) {
            if !library.cookbooks.contains(where: { $0.id == selected }) { selected = nil }
        }
    }

    private var filters: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 8) {
                filter("All", icon: "fork.knife", active: !favorites && selected == nil) {
                    selected = nil
                    favorites = false
                }
                filter("Favorites", icon: "heart.fill", active: favorites, tint: .tomato) { favorites.toggle() }
                ForEach(library.cookbooks) { book in
                    filter(book.name, icon: "book.closed.fill", active: selected == book.id, tint: book.tint) {
                        selected = selected == book.id ? nil : book.id
                    }
                }
            }
        }.scrollIndicators(.hidden)
    }

    private func filter(_ name: String, icon: String, active: Bool, tint: Color = .primary,
                        action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Label { Text(name) } icon: {
                Image(systemName: icon).foregroundStyle(active ? Color.white : tint)
            }
                .font(.subheadline.weight(.medium))
                .padding(.horizontal, 13).padding(.vertical, 10)
                .foregroundStyle(active ? Color.white : .primary)
                .background(active ? Color.tomato : Color.secondary.opacity(0.10), in: Capsule())
        }.accessibilityAddTraits(active ? .isSelected : [])
    }
}

private extension Cookbook {
    var tint: Color {
        switch color {
        case "sage": Color(red: 0.49, green: 0.61, blue: 0.46)
        case "orange": Color(red: 0.91, green: 0.58, blue: 0.37)
        case "blue": Color(red: 0.47, green: 0.60, blue: 0.77)
        case "pink": Color(red: 0.82, green: 0.52, blue: 0.57)
        case "gold": Color(red: 0.87, green: 0.67, blue: 0.27)
        case "violet": Color(red: 0.65, green: 0.55, blue: 0.77)
        case "teal": Color(red: 0.33, green: 0.64, blue: 0.62)
        default: Color.tomato
        }
    }
}
