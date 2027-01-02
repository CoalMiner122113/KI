import SwiftUI

struct BookScreen: View {
    private struct Jump: Identifiable {
        let id = UUID()
        let chapter: Int
        let evidence: Snapshot.Evidence?
    }

    @EnvironmentObject private var library: Library
    @Environment(\.dynamicTypeSize) private var typeSize
    let book: InstalledBook
    @State private var reading: Bool
    @State private var navigation: [String] = []
    @State private var query = ""
    @State private var bookmarksOnly = false
    @State private var charactersWithImages = false
    @State private var limitMenu = false
    @State private var future: Jump?
    @State private var chapterJump: Jump?
    @State private var feedbackTarget: FeedbackTarget?

    init(book: InstalledBook, startChapter: Int?) {
        self.book = book
        _reading = State(initialValue: startChapter != nil)
        _chapterJump = State(initialValue: startChapter.map { Jump(chapter: $0, evidence: nil) })
    }

    private var saved: ReadingState { library.state(for: book) }
    private var limit: Int { saved.spoilerLimit(in: book) }

    private var articles: [Snapshot.VisibleArticle] {
        book.content.articles.compactMap { $0.view(through: limit) }.sorted {
            $0.name.localizedStandardCompare($1.name) == .orderedAscending
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            NavigationStrip {
                NavigationChoice(title: "World", symbol: "globe", selected: !reading) {
                    if !reading { navigation.removeAll() }
                    reading = false
                }
                NavigationChoice(title: "Chapters", symbol: "book", selected: reading) {
                    if reading { chapterJump = nil }
                    reading = true
                }
            }
            if !reading {
                if let id = navigation.last, let article = articles.first(where: { $0.id == id }) {
                    articleView(article).id(id)
                } else {
                    world
                }
            } else if let jump = chapterJump, jump.chapter <= limit {
                ChapterScreen(book: book, index: jump.chapter, evidence: jump.evidence,
                              returnToWorld: jump.evidence == nil ? nil : returnToWorld,
                              openChapter: { request($0) })
                    .id(jump.id)
            } else {
                chapterList
            }
        }
        .background(KI.page)
        .navigationTitle(book.manifest.title)
        .storylightBar()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { limitMenu = true } label: {
                    HStack(spacing: 5) {
                        Image(systemName: "eye.slash")
                        Text("\(limit + 1)").monospacedDigit()
                    }
                }
                .accessibilityLabel("Spoiler limit")
                .accessibilityValue("Through chapter \(limit + 1)")
            }
        }
        .sheet(isPresented: $limitMenu) {
            NavigationStack {
                List {
                    Section {
                        ForEach(Array(book.content.chapters.enumerated()), id: \.element.id) { index, _ in
                            Button {
                                if index < limit { navigation.removeAll() }
                                library.update(book) { $0.limit = index }
                                if let jump = chapterJump, jump.chapter > index { chapterJump = nil }
                                limitMenu = false
                            } label: {
                                HStack {
                                    Text("Chapter \(index + 1)")
                                    Spacer()
                                    if index == limit { Image(systemName: "checkmark").accessibilityLabel("Selected") }
                                }
                                .frame(minHeight: 44).contentShape(Rectangle())
                            }
                            .listRowBackground(KI.panel)
                        }
                    } header: {
                        Text("Show World entries, artwork and chapter titles through the chapter you choose.")
                            .textCase(nil)
                    }
                }
                .scrollContentBackground(.hidden).background(KI.page)
                .navigationTitle("Through chapter…")
                .storylightBar()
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
        let entries = articles
        let visible = entries.filter { $0.matches(query) && (!bookmarksOnly || saved.bookmarks.contains($0.id)) }
        return Page {
            limitBanner
            VStack(spacing: 10) {
                HStack {
                    Image(systemName: "magnifyingglass").foregroundStyle(KI.dim).dynamicTypeSize(...DynamicTypeSize.xxxLarge)
                    TextField("Search names and aliases", text: $query, prompt: Text("Search names and aliases").foregroundColor(KI.dim))
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    if !query.isEmpty {
                        Button("Clear search", systemImage: "xmark.circle.fill") { query = "" }
                            .labelStyle(.iconOnly).buttonStyle(ArticleAction())
                    }
                }
                .frame(minHeight: 48).padding(.horizontal, 14).panel()
                ViewThatFits(in: .horizontal) {
                    HStack { filters.fixedSize() }
                    VStack(alignment: .leading) { filters }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            ForEach(["Characters", "Equipment"], id: \.self) { label in
                let isCharacters = label == "Characters"
                let matches = visible.filter {
                    ($0.kind == "character") == isCharacters &&
                    (!isCharacters || !charactersWithImages || !$0.images.isEmpty)
                }
                if !matches.isEmpty || (isCharacters && charactersWithImages) {
                    HStack {
                        Text(label).sectionLabel()
                        Spacer()
                        Text("\(matches.count)").font(.caption.monospacedDigit()).foregroundStyle(KI.dim)
                    }
                    if matches.isEmpty {
                        Text("No matching characters with reference images.").foregroundStyle(KI.dim)
                    }
                    ForEach(matches) { article in articleRow(article) }
                }
            }
            if visible.isEmpty && !charactersWithImages {
                Text(entries.isEmpty ? "No world entries are available through chapter \(limit + 1)." : "No matching entries.")
                    .foregroundStyle(KI.dim)
            }
            Text("World data · \(book.manifest.worldCoverage) of \(book.content.chapters.count) exported chapters")
                .font(.caption).foregroundStyle(KI.dim)
        }
    }

    private var limitBanner: some View {
        Button { limitMenu = true } label: {
            let layout = typeSize.isAccessibilitySize
                ? AnyLayout(VStackLayout(alignment: .leading, spacing: 6)) : AnyLayout(HStackLayout())
            layout {
                Label("Through chapter \(limit + 1)", systemImage: "eye.slash").font(.subheadline.weight(.semibold))
                if !typeSize.isAccessibilitySize { Spacer() }
                Text("Change").font(.subheadline)
            }
            .foregroundStyle(KI.leaf)
            .dynamicTypeSize(...DynamicTypeSize.accessibility2)
            .padding(.horizontal, 14).padding(.vertical, 8)
            .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading).panel(KI.soft)
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder private var filters: some View {
        filter("Bookmarks", symbol: "bookmark", isOn: $bookmarksOnly)
            .accessibilityLabel("Bookmarks only")
        filter("With portraits", symbol: "person.crop.square", isOn: $charactersWithImages)
            .accessibilityLabel("Characters with reference images")
    }

    private func filter(_ label: String, symbol: String, isOn: Binding<Bool>) -> some View {
        Button { isOn.wrappedValue.toggle() } label: {
            Label(label, systemImage: isOn.wrappedValue ? "checkmark" : symbol)
                .font(.subheadline.weight(.medium)).padding(.horizontal, 12)
                .frame(minHeight: 44)
                .foregroundStyle(isOn.wrappedValue ? KI.page : KI.leaf)
                .panel(isOn.wrappedValue ? KI.leaf : KI.panel)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isOn.wrappedValue ? .isSelected : [])
    }

    private func articleRow(_ article: Snapshot.VisibleArticle) -> some View {
        let layout = typeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: 12)) : AnyLayout(HStackLayout(spacing: 12))
        return Button { navigation.append(article.id) } label: {
            layout {
                if let image = article.images.first {
                    ArtworkView(artwork: image, folder: book.folder, cropped: true)
                        .frame(width: 50, height: 50).clipShape(RoundedRectangle(cornerRadius: 9))
                        .accessibilityHidden(true)
                } else {
                    Image(systemName: article.kind == "character" ? "person" : "shield")
                        .foregroundStyle(KI.leaf).frame(width: 50, height: 50)
                        .background(KI.soft, in: RoundedRectangle(cornerRadius: 9))
                }
                VStack(alignment: .leading, spacing: 3) {
                    Text(article.name).font(.headline)
                    if !article.aliases.isEmpty {
                        Text(article.aliases.joined(separator: ", ")).font(.caption).foregroundStyle(KI.dim)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                HStack {
                    if saved.bookmarks.contains(article.id) {
                        Image(systemName: "bookmark.fill").foregroundStyle(KI.leaf).accessibilityLabel("Bookmarked")
                    }
                    if !article.images.isEmpty {
                        Image(systemName: "photo").foregroundStyle(KI.dim).accessibilityHidden(true)
                    }
                    Image(systemName: "chevron.right").font(.caption.bold()).foregroundStyle(KI.dim)
                }
                .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            }
            .padding(12).panel()
        }
        .buttonStyle(.plain)
        .accessibilityValue(article.images.isEmpty ? "" : "Reference image available")
    }

    private func articleView(_ article: Snapshot.VisibleArticle) -> some View {
        let bookmarked = saved.bookmarks.contains(article.id)
        return Page {
            Button("Back to \(navigation.count > 1 ? "previous entry" : "World")", systemImage: "chevron.left") {
                _ = navigation.popLast()
            }
            HStack {
                Text(article.name).pageTitle()
                Spacer()
                Button(bookmarked ? "Remove bookmark" : "Bookmark",
                       systemImage: bookmarked ? "bookmark.fill" : "bookmark") {
                    library.update(book) { state in
                        if state.bookmarks.remove(article.id) == nil { state.bookmarks.insert(article.id) }
                    }
                }
                .labelStyle(.iconOnly).font(.title2).dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            }
            if !article.aliases.isEmpty { Text(article.aliases.joined(separator: ", ")).foregroundStyle(KI.dim) }
            ForEach(article.images) { image in
                VStack(alignment: .leading, spacing: 8) {
                    ArtworkView(artwork: image, folder: book.folder).frame(height: 230)
                    Text(image.description ?? image.title).font(.subheadline).foregroundStyle(KI.dim)
                    if image.targetId != nil {
                        Button("Suggest image improvement", systemImage: "photo.badge.plus") {
                            feedbackTarget = .image(image, articleId: article.id)
                        }.font(.subheadline)
                    }
                }
                .padding(12).panel()
            }
            Button("Suggest correction", systemImage: "text.bubble") {
                feedbackTarget = .init(kind: "article", targetId: article.id, title: article.name,
                                       articleId: article.id, chapter: limit, original: article.name)
            }
            if !article.facts.isEmpty {
                Text("World details").sectionLabel()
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
                    .frame(maxWidth: .infinity, alignment: .leading).padding(16).panel()
                }
                Text("Generated from Storylight’s chapter analysis").font(.caption).foregroundStyle(KI.dim)
            }
            let related = articles.filter { candidate in
                candidate.id != article.id && article.facts.contains { item in
                    ([candidate.name] + candidate.aliases).contains { $0.caseInsensitiveCompare(item.fact.value) == .orderedSame }
                }
            }
            if !related.isEmpty {
                Text("Related entries").sectionLabel()
                ForEach(related) { item in Button(item.name) { navigation.append(item.id) } }
            }
            if !article.changes.isEmpty {
                Text("Equipment history").sectionLabel()
                ForEach(Array(article.changes.enumerated()), id: \.offset) { _, item in
                    Button {
                        request(item.chapter, evidence: item.fact.evidence)
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(item.fact.operation == "remove" ? "Removed · \(item.fact.subject)" : item.fact.subject)
                            Text("Chapter \(item.chapter + 1) · \(item.fact.value)")
                                .font(.caption).foregroundStyle(KI.dim)
                        }
                    }
                }
            }
            if !article.appearances.isEmpty {
                Text("Appearances").sectionLabel()
                ForEach(article.appearances, id: \.self) { index in
                    Button(book.content.chapters[index].title) { request(index) }
                }
            }
        }
        .buttonStyle(ArticleAction())
    }

    private var chapterList: some View {
        Page {
            limitBanner
            if let index = saved.resumeIndex(in: book) {
                Button("Continue chapter \(index + 1)", systemImage: "book") { request(index) }
                    .buttonStyle(PrimaryButton())
            }
            Text("Chapters · \(book.content.chapters.count)").sectionLabel()
            ForEach(Array(book.content.chapters.enumerated()), id: \.element.id) { index, chapter in
                Button { request(index) } label: {
                    HStack(spacing: 12) {
                        if !typeSize.isAccessibilitySize {
                            Text(String(format: "%02d", index + 1))
                                .font(.system(.headline, design: .monospaced)).foregroundStyle(KI.leaf)
                                .frame(minWidth: 40, minHeight: 40).background(KI.soft, in: RoundedRectangle(cornerRadius: 8))
                                .accessibilityHidden(true)
                        }
                        VStack(alignment: .leading, spacing: 4) {
                            Text(index <= limit ? chapter.title : "Chapter \(index + 1)").font(.headline)
                            if index <= limit {
                                Text(chapter.textModes.map(\.title).joined(separator: " · "))
                                    .font(.caption).foregroundStyle(KI.dim)
                            }
                        }
                        Spacer()
                        if index > limit {
                            Image(systemName: "lock").accessibilityLabel("Beyond spoiler limit").foregroundStyle(KI.dim)
                        } else {
                            Image(systemName: "chevron.right").font(.caption.bold()).foregroundStyle(KI.leaf)
                        }
                    }
                    .padding(14).panel()
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("chapter-\(index + 1)")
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
        reading = true
    }

    private func returnToWorld() {
        chapterJump = nil
        reading = false
    }
}

private struct ArticleAction: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .frame(minWidth: 44, minHeight: 44, alignment: .leading)
            .contentShape(Rectangle())
            .foregroundStyle(KI.leaf)
            .opacity(configuration.isPressed ? 0.6 : 1)
    }
}
