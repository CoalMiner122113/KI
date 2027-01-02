import SwiftUI
import UniformTypeIdentifiers

extension UTType {
    static let storylightSnapshot = UTType(exportedAs: "local.ki.storylight-snapshot", conformingTo: .zip)
}

@main
struct StorylightApp: App {
    @StateObject private var library = Library()
    @AppStorage("appearance") private var appearance = Appearance.system

    var body: some Scene {
        WindowGroup {
            LibraryScreen(appearance: $appearance).environmentObject(library)
                .foregroundStyle(KI.ink).tint(KI.leaf)
                .preferredColorScheme(appearance.scheme)
        }
    }
}

enum Appearance: String, CaseIterable {
    case system = "System", light = "Light", dark = "Dark"

    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}

private struct BookRoute: Hashable {
    let key: String
    var resume = false
}

struct LibraryScreen: View {
    private struct BookGroup: Identifiable {
        let id: String
        let title: String?
        var books: [InstalledBook]
    }

    @EnvironmentObject private var library: Library
    @Environment(\.dynamicTypeSize) private var typeSize
    @Binding var appearance: Appearance
    @State private var removal: InstalledBook?
    @State private var selecting = false
    @State private var loading = false
    @State private var pending: SnapshotArchive?
    @State private var confirmation = false
    @State private var error: String?
    @State private var showFeedback = false

    private var groups: [BookGroup] {
        let grouped = Dictionary(grouping: library.books) { book in
            book.manifest.collection.map { "\(book.manifest.libraryId)/\($0.id)" } ?? ""
        }
        return grouped.map { key, books in
            BookGroup(id: key, title: books.first?.manifest.collection?.title, books: books.sorted {
                let left = $0.manifest.collection?.order ?? 0
                let right = $1.manifest.collection?.order ?? 0
                if left != right { return left < right }
                return $0.manifest.title.localizedStandardCompare($1.manifest.title) == .orderedAscending
            })
        }.sorted { ($0.title ?? "") < ($1.title ?? "") }
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                header
                if showFeedback { FeedbackOutbox() }
                else if loading {
                    ProgressView("Checking snapshot").frame(maxWidth: .infinity, maxHeight: .infinity)
                } else {
                    shelf
                }
            }
            .background(KI.page)
            .toolbar(.hidden, for: .navigationBar)
            .navigationTitle("Library")
            .navigationDestination(for: BookRoute.self) { route in
                if let book = library.books.first(where: { $0.id == route.key }) {
                    BookScreen(book: book, startChapter: route.resume ? library.state(for: book).resumeIndex(in: book) ?? 0 : nil)
                        .id(book.manifest.snapshotId)
                }
            }
        }
        .confirmationDialog("Remove “\(removal?.manifest.title ?? "")” from this iPhone?",
                            isPresented: Binding(get: { removal != nil }, set: { if !$0 { removal = nil } }),
                            titleVisibility: .visible, presenting: removal) { book in
            Button("Remove copy", role: .destructive) {
                do { try library.remove(book) } catch { self.error = error.localizedDescription }
            }
            Button("Cancel", role: .cancel) {}
        } message: { _ in
            Text("This clears the local reading position and bookmarks. Saved suggestions and the Mac copy stay intact.")
        }
        .fileImporter(isPresented: $selecting, allowedContentTypes: [.storylightSnapshot]) { result in
            do { open(try result.get()) } catch { self.error = error.localizedDescription }
        }
        .onOpenURL { open($0) }
        .confirmationDialog("Import reading snapshot?", isPresented: $confirmation, titleVisibility: .visible) {
            Button("Import snapshot") {
                defer { pending = nil }
                if let pending {
                    do { try library.install(pending); showFeedback = false } catch { self.error = error.localizedDescription }
                }
            }
            Button("Cancel", role: .cancel) { pending = nil }
        } message: {
            if let snapshot = pending {
                let saved = library.books.contains { $0.id == snapshot.manifest.key }
                Text("\(snapshot.manifest.title) · \(snapshot.manifest.exportedAt.formatted())\n\(snapshot.content.chapters.count) chapters · \(snapshot.manifest.worldCoverage) with world data · \(snapshot.manifest.recapCoverage) with summaries\n\(saved ? "Updates the existing offline copy." : "Saves a new offline copy.")")
            }
        }
        .alert("Storylight", isPresented: Binding(get: { error != nil || library.persistenceError != nil },
            set: { if !$0 { error = nil; library.persistenceError = nil } })) {
            Button("OK", role: .cancel) { error = nil; library.persistenceError = nil }
        } message: { Text(error ?? library.persistenceError ?? "") }
    }

    private var header: some View {
        VStack(spacing: 6) {
            HStack(spacing: 10) {
                Text("KI").font(.title3.bold()).tracking(-1)
                    .padding(.horizontal, 8).padding(.vertical, 3)
                    .overlay { RoundedRectangle(cornerRadius: 8).stroke(KI.quiet.opacity(0.6)) }
                Text("Storylight").font(.headline)
                Spacer()
                Menu {
                    Picker("Appearance", selection: $appearance) {
                        ForEach(Appearance.allCases, id: \.self) { mode in Text(mode.rawValue).tag(mode) }
                    }
                } label: {
                    Image(systemName: "circle.lefthalf.filled").frame(width: 44, height: 44)
                }
                .accessibilityLabel("Appearance").accessibilityValue(appearance.rawValue)
            }
            .padding(.leading, 18).padding(.trailing, 8)
            .foregroundStyle(.white).dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            NavigationStrip {
                NavigationChoice(title: "Library", symbol: "books.vertical", selected: !showFeedback) {
                    showFeedback = false
                }
                NavigationChoice(title: "Feedback", symbol: "tray", selected: showFeedback, count: library.feedback.count) {
                    showFeedback = true
                }
            }
        }
        .background(KI.forest.ignoresSafeArea(edges: .top))
    }

    private var shelf: some View {
        Page {
            let heading = typeSize.isAccessibilitySize
                ? AnyLayout(VStackLayout(alignment: .leading, spacing: 12)) : AnyLayout(HStackLayout())
            heading {
                Text("Library").pageTitle()
                if !typeSize.isAccessibilitySize { Spacer() }
                if !library.books.isEmpty {
                    Button("Import", systemImage: "plus") { selecting = true }
                        .buttonStyle(PrimaryButton())
                }
            }
            if let book = library.readingPick {
                readingLink(book)
                ForEach(groups) { group in
                    Text(group.title ?? "Books").sectionLabel()
                    ForEach(group.books) { book in
                        bookRow(book)
                    }
                }
            } else {
                welcome
            }
        }
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: 22) {
            Spotlight {
                VStack(alignment: .leading, spacing: 14) {
                    Image(systemName: "book.pages.fill").font(.largeTitle).foregroundStyle(KI.mint)
                    Text("Read offline").font(.title.bold()).accessibilityAddTraits(.isHeader)
                    Text("Bring a book from your Mac to explore its chapters, characters and artwork on this iPhone.")
                        .foregroundStyle(KI.quiet)
                    Button("Import snapshot", systemImage: "square.and.arrow.down") { selecting = true }
                        .buttonStyle(.borderedProminent).controlSize(.large).tint(KI.mint).foregroundStyle(KI.forest)
                }
            }
            Text("From your Mac").sectionLabel()
            VStack(alignment: .leading, spacing: 16) {
                Label("Open the book menu in Storylight and choose Export for iPhone.", systemImage: "macbook")
                Divider()
                Label("AirDrop the snapshot to this iPhone or open it from Files.", systemImage: "square.and.arrow.down")
            }
            .font(.subheadline).labelStyle(.titleAndIcon)
            .padding(18).frame(maxWidth: .infinity, alignment: .leading).panel()
        }
    }

    private func readingLink(_ book: InstalledBook) -> some View {
        let saved = library.state(for: book).resumeIndex(in: book)
        let index = saved ?? 0
        let total = book.content.chapters.count
        return NavigationLink(value: BookRoute(key: book.id, resume: true)) {
            Spotlight {
                HStack(spacing: 16) {
                    if !typeSize.isAccessibilitySize {
                        chapterGauge(index, total: total)
                    }
                    VStack(alignment: .leading, spacing: 5) {
                        Text(saved == nil ? "Start reading" : "Continue reading")
                            .font(.system(.caption, design: .monospaced, weight: .semibold))
                            .textCase(.uppercase).tracking(1).foregroundStyle(KI.mint)
                            .dynamicTypeSize(...DynamicTypeSize.accessibility2)
                        Text(book.manifest.title).font(.title2.bold())
                        Text(book.content.chapters[index].title).font(.subheadline).foregroundStyle(KI.quiet)
                    }
                    if !typeSize.isAccessibilitySize {
                        Spacer(minLength: 0)
                        Image(systemName: "chevron.right").foregroundStyle(KI.mint)
                    }
                }
            }
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("readingPick")
    }

    private func chapterGauge(_ index: Int, total: Int) -> some View {
        ZStack {
            Circle().stroke(KI.quiet.opacity(0.3), lineWidth: 5)
            Circle().trim(from: 0, to: CGFloat(index + 1) / CGFloat(total))
                .stroke(KI.mint, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                .rotationEffect(.degrees(-90))
            VStack(spacing: 0) {
                Text("Ch.").font(.caption).foregroundStyle(KI.quiet)
                Text("\(index + 1)").font(.title2.bold()).minimumScaleFactor(0.6)
            }.padding(6)
        }
        .frame(width: 65, height: 65).dynamicTypeSize(...DynamicTypeSize.large)
        .accessibilityElement(children: .ignore).accessibilityLabel("Chapter \(index + 1) of \(total)")
    }

    private func bookRow(_ book: InstalledBook) -> some View {
        let count = book.content.chapters.count
        return HStack(spacing: 0) {
            NavigationLink(value: BookRoute(key: book.id)) {
                HStack(spacing: 14) {
                    if !typeSize.isAccessibilitySize {
                        Image(systemName: "book.closed.fill")
                            .font(.title2).foregroundStyle(KI.leaf)
                            .frame(width: 46, height: 60)
                            .background(KI.soft, in: RoundedRectangle(cornerRadius: 9))
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        Text(book.manifest.title).font(.headline)
                        Text("\(count) \(count == 1 ? "chapter" : "chapters") · \(book.manifest.exportedAt.formatted(date: .abbreviated, time: .omitted))")
                            .font(.subheadline).foregroundStyle(KI.dim)
                        Text("World \(book.manifest.worldCoverage)/\(count) · Summaries \(book.manifest.recapCoverage)/\(count)")
                            .font(.caption).foregroundStyle(KI.dim)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(.leading, 14).padding(.vertical, 16).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("Opens World")
            .accessibilityIdentifier("openBook")
            Menu {
                Button("Remove copy", systemImage: "trash", role: .destructive) { removal = book }
            } label: {
                Image(systemName: "ellipsis").dynamicTypeSize(...DynamicTypeSize.xxxLarge).frame(width: 44, height: 44).contentShape(Rectangle())
            }
            .accessibilityLabel("Options for \(book.manifest.title)")
        }.panel()
    }

    private func open(_ url: URL) {
        guard !loading else { return }
        loading = true
        Task {
            defer { loading = false }
            do {
                pending = try await Task.detached {
                    let access = url.startAccessingSecurityScopedResource()
                    defer { if access { url.stopAccessingSecurityScopedResource() } }
                    // Copy security-scoped bytes during access. SnapshotArchive keeps its mapped
                    // file alive through the import confirmation.
                    let temp = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
                    defer { try? FileManager.default.removeItem(at: temp) }
                    let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
                    guard size <= SnapshotArchive.maximumBytes else { throw SnapshotError.size }
                    try FileManager.default.copyItem(at: url, to: temp)
                    return try SnapshotArchive(url: temp)
                }.value
                confirmation = true
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
