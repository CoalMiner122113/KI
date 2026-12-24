import SwiftUI
import UniformTypeIdentifiers

extension UTType {
    static let storylightSnapshot = UTType(exportedAs: "local.ki.storylight-snapshot", conformingTo: .zip)
}

@main
struct StorylightApp: App {
    @StateObject private var library = Library()

    var body: some Scene {
        WindowGroup {
            LibraryScreen().environmentObject(library)
                .tint(Color(red: 0.40, green: 0.31, blue: 0.70))
        }
    }
}

struct LibraryScreen: View {
    private struct BookGroup: Identifiable {
        let id: String
        let title: String?
        var books: [InstalledBook]
    }

    @EnvironmentObject private var library: Library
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
            bookList
                .navigationTitle("Library")
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) {
                        Button("Feedback", systemImage: "tray") { showFeedback = true }
                    }
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Import", systemImage: "square.and.arrow.down") { selecting = true }
                            .disabled(loading)
                    }
                }
                .navigationDestination(for: String.self) { key in
                    if let book = library.books.first(where: { $0.id == key }) {
                        BookScreen(book: book).id(book.manifest.snapshotId)
                    }
                }
        }
        .fileImporter(isPresented: $selecting, allowedContentTypes: [.storylightSnapshot]) { result in
            do { open(try result.get()) } catch { self.error = error.localizedDescription }
        }
        .onOpenURL { open($0) }
        .sheet(isPresented: $showFeedback) { FeedbackOutbox() }
        .confirmationDialog("Import reading snapshot?", isPresented: $confirmation, titleVisibility: .visible) {
            Button("Import snapshot") {
                defer { pending = nil }
                if let pending {
                    do { try library.install(pending) } catch { self.error = error.localizedDescription }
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

    private var bookList: some View {
        Group {
            if loading {
                ProgressView("Checking snapshot")
            } else if library.books.isEmpty {
                ContentUnavailableView {
                    Label("Your library is empty", systemImage: "books.vertical")
                } description: {
                    Text("Export a reading snapshot from Storylight on your Mac.")
                } actions: {
                    Button("Import snapshot") { selecting = true }.buttonStyle(.borderedProminent)
                }
            } else {
                List {
                    ForEach(groups) { group in
                        Section(group.title ?? "Books") {
                            ForEach(group.books) { book in
                                NavigationLink(value: book.id) {
                                    VStack(alignment: .leading) {
                                        Text(book.manifest.title).font(.headline)
                                        Text(book.manifest.exportedAt, format: .dateTime.month().day().year())
                                            .font(.caption).foregroundStyle(.secondary)
                                    }
                                }
                                .swipeActions {
                                    Button("Remove copy", role: .destructive) {
                                        do { try library.remove(book) } catch { self.error = error.localizedDescription }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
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

struct BookScreen: View {
    private struct Jump: Identifiable {
        let id = UUID()
        let chapter: Int
        let evidence: Snapshot.Evidence?
    }

    @EnvironmentObject private var library: Library
    let book: InstalledBook
    @State private var tab = "World"
    @State private var navigation: [String] = []
    @State private var query = ""
    @State private var bookmarksOnly = false
    @State private var charactersWithImages = false
    @State private var limitMenu = false
    @State private var future: Jump?
    @State private var chapterJump: Jump?
    @State private var feedbackTarget: FeedbackTarget?

    private var limit: Int { min(library.state(for: book).limit, book.content.chapters.count - 1) }

    private var articles: [Snapshot.VisibleArticle] {
        book.content.articles.compactMap { $0.view(through: limit) }.sorted {
            $0.name.localizedStandardCompare($1.name) == .orderedAscending
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            Picker("Book view", selection: $tab) {
                Text("World").tag("World")
                Text("Chapters").tag("Chapters")
            }
            .pickerStyle(.segmented).padding(.horizontal).padding(.bottom, 8)
            if tab == "World" {
                if let id = navigation.last, let article = articles.first(where: { $0.id == id }) {
                    articleView(article).id(id)
                } else {
                    world
                }
            } else if let jump = chapterJump {
                ChapterScreen(book: book, index: jump.chapter, evidence: jump.evidence,
                              returnToWorld: jump.evidence == nil ? nil : returnToWorld,
                              openChapter: { request($0) })
                    .id(jump.id)
            } else {
                chapterList
            }
        }
        .navigationTitle(book.manifest.title)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button("Spoiler limit", systemImage: "eye.slash") { limitMenu = true }
            }
        }
        .sheet(isPresented: $limitMenu) {
            NavigationStack {
                List(Array(book.content.chapters.enumerated()), id: \.element.id) { index, _ in
                    Button {
                        library.update(book) { $0.limit = index }
                        if let jump = chapterJump, jump.chapter > index { chapterJump = nil }
                        limitMenu = false
                    } label: {
                        HStack {
                            Text("Chapter \(index + 1)")
                            Spacer()
                            if index == limit { Image(systemName: "checkmark").accessibilityLabel("Selected") }
                        }
                    }
                }
                .navigationTitle("Through chapter…")
                .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Done") { limitMenu = false } } }
            }
        }
        .sheet(item: $feedbackTarget) { target in
            FeedbackComposer(book: book, target: target)
        }
        .alert("Reveal chapter \((future?.chapter ?? limit) + 1)?",
               isPresented: Binding(get: { future != nil }, set: { if !$0 { future = nil } }),
               presenting: future) { jump in
            Button("Reveal chapter") {
                library.update(book) { $0.limit = jump.chapter }
                show(jump)
                future = nil
            }
            Button("Cancel", role: .cancel) { future = nil }
        } message: { _ in
            Text("This raises the spoiler limit for the book.")
        }
    }

    private var world: some View {
        let visible = articles.filter { $0.matches(query) && (!bookmarksOnly || library.state(for: book).bookmarks.contains($0.id)) }
        return List {
            Section {
                TextField("Search names and aliases", text: $query)
                    .textInputAutocapitalization(.never)
                Toggle("Bookmarks only", isOn: $bookmarksOnly)
                Toggle("Characters with reference images", isOn: $charactersWithImages)
            }
            ForEach(["Characters", "Equipment"], id: \.self) { label in
                let isCharacters = label == "Characters"
                let entries = visible.filter {
                    ($0.kind == "character") == isCharacters &&
                    (!isCharacters || !charactersWithImages || !$0.images.isEmpty)
                }
                if !entries.isEmpty || (isCharacters && charactersWithImages) {
                    Section(label) {
                        if entries.isEmpty {
                            Text("No matching characters with reference images.").foregroundStyle(.secondary)
                        }
                        ForEach(entries) { article in
                            Button { navigation.append(article.id) } label: {
                                HStack {
                                    Text(article.name)
                                    Spacer()
                                    if !article.images.isEmpty {
                                        Image(systemName: "photo").foregroundStyle(.secondary).accessibilityHidden(true)
                                    }
                                }
                            }
                            .foregroundStyle(.primary)
                            .accessibilityValue(article.images.isEmpty ? "" : "Reference image available")
                        }
                    }
                }
            }
            if visible.isEmpty {
                Text(articles.isEmpty ? "No world entries are available through chapter \(limit + 1)." : "No matching entries.")
                    .foregroundStyle(.secondary)
            }
            Text("World data · \(book.manifest.worldCoverage) of \(book.content.chapters.count) exported chapters")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private func articleView(_ article: Snapshot.VisibleArticle) -> some View {
        List {
            Section {
                Button("Back to \(navigation.count > 1 ? "previous entry" : "World")", systemImage: "chevron.left") {
                    _ = navigation.popLast()
                }
                Text(article.name).font(.title.bold()).accessibilityAddTraits(.isHeader)
                Button("Suggest correction", systemImage: "text.bubble") {
                    feedbackTarget = .init(kind: "article", targetId: article.id, title: article.name,
                                           articleId: article.id, chapter: limit, original: article.name)
                }
                if !article.aliases.isEmpty { Text(article.aliases.joined(separator: ", ")).foregroundStyle(.secondary) }
                Button(library.state(for: book).bookmarks.contains(article.id) ? "Remove bookmark" : "Bookmark",
                       systemImage: "bookmark") {
                    library.update(book) { state in
                        if state.bookmarks.remove(article.id) == nil { state.bookmarks.insert(article.id) }
                    }
                }
                ForEach(article.images) { image in
                    ArtworkView(artwork: image, folder: book.folder).frame(height: 220)
                    if image.targetId != nil {
                        Button("Suggest image improvement", systemImage: "photo.badge.plus") {
                            feedbackTarget = .image(image, articleId: article.id)
                        }
                    }
                }
            }
            if !article.facts.isEmpty {
                Section("World details") {
                    ForEach(article.facts) { item in
                        VStack(alignment: .leading, spacing: 6) {
                            Text(item.fact.subject).font(.headline)
                            Text(item.fact.value)
                            if let evidence = item.fact.evidence {
                                Button("Read source · chapter \(item.chapter + 1)") { request(item.chapter, evidence: evidence) }
                                    .font(.subheadline)
                            }
                            Button("Suggest a correction to this fact") {
                                feedbackTarget = .init(kind: "fact", targetId: item.fact.key, title: item.fact.subject,
                                                       articleId: article.id, chapter: limit, original: item.fact.value,
                                                       excerpt: item.fact.evidence?.quote)
                            }.font(.subheadline)
                        }
                        .buttonStyle(.borderless)
                    }
                    Text("Generated from Storylight’s chapter analysis").font(.caption).foregroundStyle(.secondary)
                }
            }
            let related = articles.filter { candidate in
                candidate.id != article.id && article.facts.contains { item in
                    ([candidate.name] + candidate.aliases).contains { $0.caseInsensitiveCompare(item.fact.value) == .orderedSame }
                }
            }
            if !related.isEmpty {
                Section("Related entries") {
                    ForEach(related) { item in Button(item.name) { navigation.append(item.id) } }
                }
            }
            if !article.changes.isEmpty {
                Section("Equipment history") {
                    ForEach(Array(article.changes.enumerated()), id: \.offset) { _, item in
                        Button {
                            request(item.chapter, evidence: item.fact.evidence)
                        } label: {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(item.fact.operation == "remove" ? "Removed · \(item.fact.subject)" : item.fact.subject)
                                Text("Chapter \(item.chapter + 1) · \(item.fact.value)")
                                    .font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
            }
            if !article.appearances.isEmpty {
                Section("Appearances") {
                    ForEach(article.appearances, id: \.self) { index in
                        Button(book.content.chapters[index].title) { request(index) }
                    }
                }
            }
        }
    }

    private var chapterList: some View {
        List {
            if let index = book.content.chapters.firstIndex(where: { $0.id == library.state(for: book).chapterID }),
               index <= limit {
                Button("Continue chapter \(index + 1)", systemImage: "book") { request(index) }
            }
            ForEach(Array(book.content.chapters.enumerated()), id: \.element.id) { index, chapter in
                Button {
                    request(index)
                } label: {
                    HStack {
                        Text(index <= limit ? chapter.title : "Chapter \(index + 1)")
                        Spacer()
                        if index > limit { Image(systemName: "lock").accessibilityLabel("Beyond spoiler limit") }
                    }
                }
            }
        }
    }

    private func request(_ index: Int, evidence: Snapshot.Evidence? = nil) {
        if index == -1 { chapterJump = nil; return }
        guard book.content.chapters.indices.contains(index) else { return }
        let jump = Jump(chapter: index, evidence: evidence)
        if index > limit { future = jump } else { show(jump) }
    }

    private func show(_ jump: Jump) {
        chapterJump = jump
        tab = "Chapters"
    }

    private func returnToWorld() {
        chapterJump = nil
        tab = "World"
    }
}

struct FeedbackComposer: View {
    @EnvironmentObject private var library: Library
    @Environment(\.dismiss) private var dismiss
    let book: InstalledBook
    let target: FeedbackTarget
    @State private var change = ""
    @State private var error: String?
    @State private var saved = false

    private var note: String { change.trimmingCharacters(in: .whitespacesAndNewlines) }

    var body: some View {
        NavigationStack {
            Form {
                Section(target.title) {
                    TextField("Describe what should change", text: $change, axis: .vertical)
                        .lineLimit(4...10)
                    if let error { Text(error).foregroundStyle(.red) }
                }
            }
            .navigationTitle(["scene", "reference"].contains(target.kind) ? "Suggest improvement" : "Suggest correction")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") {
                        do {
                            try library.suggest(note, target: target, book: book)
                            saved = true
                        } catch { self.error = error.localizedDescription }
                    }.disabled(note.isEmpty || note.utf8.count > 4000 || saved)
                }
            }
            .alert("Saved on iPhone", isPresented: $saved) {
                Button("Done") { dismiss() }
            } message: {
                Text("Open Feedback in the Library to share this with your Mac.")
            }
        }
    }
}

struct FeedbackOutbox: View {
    @EnvironmentObject private var library: Library
    @Environment(\.dismiss) private var dismiss
    @State private var file: URL?
    @State private var error: String?

    var body: some View {
        NavigationStack {
            List {
                if library.feedback.isEmpty {
                    Text("Suggestions you save on this phone will appear here.")
                } else {
                    Section {
                        if let file {
                            ShareLink(item: file) { Label("Share feedback file", systemImage: "square.and.arrow.up") }
                        }
                        if let error { Text(error).foregroundStyle(.red) }
                    } footer: {
                        Text("AirDrop the file to your Mac, then import it under Storylight’s Project menu.")
                    }
                    ForEach(library.feedback.reversed()) { item in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(item.target.title).font(.headline)
                            Text(item.bookTitle).font(.caption).foregroundStyle(.secondary)
                            Text(item.change)
                        }
                    }
                }
            }
            .navigationTitle("Feedback")
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .onAppear {
                guard !library.feedback.isEmpty else { return }
                do { file = try library.feedbackExport() } catch { self.error = error.localizedDescription }
            }
        }
    }
}
