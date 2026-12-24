import SwiftUI

private struct ChangeItem: Codable, Identifiable {
    let id: String
    let project: String
    let revision: Int
    let status: String
    let title: String
}

private struct ChangeIndex: Codable {
    var projects: [CreatorProject] = []
    var changes: [ChangeItem] = []
    var targets: [String] = []
}

private struct ChangeRun: Codable {
    let id: String?
    let status: String?
    let state: String?
    let evidence: [String]?
}

private struct Dependency: Codable, Equatable, Hashable {
    let target: String
    let requires: String
}

private struct SavedChange: Codable {
    let id: String
    let project: String
    let revision: Int
    let title: String
    let markdown: String
    let status: String
    let targets: [String]
    let criteria: [String]
    let dependencies: [Dependency]?
    let approved_commit: String?
    let decisions: [String]?
    let questions: [String]?
    let runs: [ChangeRun]?
    let path: String?
    let history: [Int]?
}

private struct ContextPreview: Decodable {
    struct Message: Decodable { let role: String; let content: String }
    let messages: [Message]
    let model: String
    let preview_digest: String
}

private struct QueueReview: Decodable {
    let queue_token: String
    let id: String
    let revision: Int
    let title: String
    let targets: [String]
    let criteria: [String]
}

private struct ChangeRequest: Codable {
    var queue_token: String?
    var request_id = UUID()
    var id: String?
    var base_revision: Int?
    var project: String?
    var title: String?
    var markdown: String?
    var targets: [String]?
    var criteria: [String]?
    var dependencies: [Dependency]?
    var decisions: [String]?
    var questions: [String]?
    var provider: String?
    var prompt: String?
    var preview_digest: String?
}

private struct PendingChange: Codable {
    let action: String
    let request: ChangeRequest
}

private struct Draft: Codable, Identifiable {
    let id: UUID
    var project: String
    var base: SavedChange?
    var title = ""
    var markdown = ""
    var criteria = ""
    var targets: [String] = []
    var dependencies: [Dependency] = []
    var decisions = ""
    var questions = ""
    var pending: PendingChange?
    var competing: SavedChange?
    var prompt = ""
    var provider = "local"

    init(project: String, id: UUID = UUID()) {
        self.id = id
        self.project = project
    }

    init(saved: SavedChange, id: UUID = UUID()) {
        self.init(project: saved.project, id: id)
        base = saved
        title = saved.title
        markdown = saved.markdown
        targets = saved.targets
        dependencies = saved.dependencies ?? []
        criteria = saved.criteria.joined(separator: "\n")
        decisions = (saved.decisions ?? []).joined(separator: "\n")
        questions = (saved.questions ?? []).joined(separator: "\n")
    }

    func lines(_ value: String) -> [String] {
        value.components(separatedBy: .newlines)
            .map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
    }

    var edited: Bool {
        guard let base else { return true }
        return title != base.title || markdown != base.markdown || targets != base.targets
            || dependencies != (base.dependencies ?? []) || lines(criteria) != base.criteria || lines(decisions) != (base.decisions ?? [])
            || lines(questions) != (base.questions ?? [])
    }

    func request(for action: String, digest: String? = nil) -> ChangeRequest {
        var payload = ChangeRequest(id: base?.id, base_revision: base?.revision)
        if action == "save" || action == "create" {
            payload.project = project
            payload.title = title
            payload.markdown = markdown
            payload.criteria = lines(criteria)
            payload.targets = targets
            payload.dependencies = dependencies
            payload.decisions = lines(decisions)
            payload.questions = lines(questions)
        } else if action == "queue-review" {
            payload.prompt = prompt.trimmingCharacters(in: .whitespacesAndNewlines)
        } else if action == "queue-from-chat" {
            payload.queue_token = digest
        } else if action == "preview" || action == "turn" {
            payload.provider = provider
            payload.prompt = prompt
            payload.preview_digest = digest
        }
        return payload
    }
}

@MainActor
private final class ChangeStore: ObservableObject {
    private struct Disk: Codable {
        var index = ChangeIndex()
        var drafts: [Draft] = []
    }

    @Published private var data = Disk()
    @Published var issue: String?
    private var readable = true
    private let url: URL

    init(connection: CreatorConnection) {
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        url = support.appending(path: "ChangeSpecs").appending(path: connection.draftStoreKey + ".json")
        do {
            if FileManager.default.fileExists(atPath: url.path) {
                data = try JSONDecoder().decode(Disk.self, from: Data(contentsOf: url))
            }
        } catch {
            readable = false
            issue = "Could not open the saved drafts on this phone. " + error.localizedDescription
        }
    }

    var index: ChangeIndex { data.index }
    var drafts: [Draft] { data.drafts }
    var available: Bool { readable }

    func draft(_ id: UUID) -> Draft? { drafts.first { $0.id == id } }

    func update(_ draft: Draft) {
        guard readable else { return }
        if let pos = data.drafts.firstIndex(where: { $0.id == draft.id }) {
            data.drafts[pos] = draft
        } else { data.drafts.append(draft) }
        persist()
    }

    func updateIndex(_ index: ChangeIndex) {
        data.index = index
        persist()
    }

    @discardableResult func persist() -> Bool {
        guard readable else { return false }
        do {
            let folder = url.deletingLastPathComponent()
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            var excluded = folder
            var values = URLResourceValues()
            values.isExcludedFromBackup = true
            try excluded.setResourceValues(values)
            try JSONEncoder().encode(data).write(to: url, options: [.atomic, .completeFileProtection])
            issue = nil
            return true
        } catch {
            issue = "Draft storage on this phone is unavailable. " + error.localizedDescription
            return false
        }
    }
}

struct ChangeListScreen: View {
    let connection: CreatorConnection
    @StateObject private var store: ChangeStore
    @State private var selected: UUID?
    @State private var issue: String?
    @State private var search = ""
    @State private var loading = false

    init(connection: CreatorConnection) {
        self.connection = connection
        _store = StateObject(wrappedValue: ChangeStore(connection: connection))
    }

    var body: some View {
        List {
            if let error = store.issue ?? issue {
                Text(error).font(.callout).foregroundStyle(.secondary)
                Button("Retry connection") { Task { await refresh() } }
            }
            if !store.drafts.isEmpty {
                Section("On this iPhone") {
                    ForEach(store.drafts.filter { matches($0.title) }) { draft in
                        Button { selected = draft.id } label: {
                            label(draft.title, draft.pending != nil ? "Awaiting receipt" :
                                    draft.competing != nil ? "Review conflict" :
                                    draft.edited ? "Local draft" : draft.base?.status ?? "Draft")
                        }
                    }
                }
            }
            Section("From the Mac") {
                ForEach(store.index.changes.filter { item in
                    matches(item.title) && !store.drafts.contains { $0.base?.id == item.id }
                }) { item in
                    Button { Task { await open(item) } } label: { label(item.title, item.status) }
                        .disabled(loading || !store.available)
                }
                if store.index.changes.isEmpty && store.drafts.isEmpty {
                    Text("Create a spec to start a change.").foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Specs")
        .searchable(text: $search, prompt: "Find a spec")
        .toolbar {
            Button("New spec", systemImage: "square.and.pencil") {
                let draft = Draft(project: "ki")
                store.update(draft)
                selected = draft.id
            }.disabled(!store.available)
        }
        .navigationDestination(item: $selected) { id in
            ChangeEditor(id: id, store: store, connection: connection)
        }
        .task { await refresh() }
        .refreshable { await refresh() }
    }

    private func label(_ title: String, _ status: String) -> some View {
        VStack(alignment: .leading) {
            Text(title.isEmpty ? "Untitled spec" : title)
            Text(status).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func matches(_ title: String) -> Bool {
        search.isEmpty || title.localizedCaseInsensitiveContains(search)
    }

    private func refresh() async {
        do {
            let index: ChangeIndex = try await connection.request("changes")
            store.updateIndex(index)
            issue = nil
        } catch where !Task.isCancelled { issue = error.localizedDescription } catch {}
    }

    private func open(_ item: ChangeItem) async {
        loading = true
        defer { loading = false }
        do {
            let saved: SavedChange = try await connection.request("changes/\(item.id)")
            let draft = Draft(saved: saved)
            store.update(draft)
            selected = draft.id
            issue = nil
        } catch { issue = error.localizedDescription }
    }
}

private struct ChangeEditor: View {
    let id: UUID
    @ObservedObject var store: ChangeStore
    let connection: CreatorConnection
    @State private var issue: String?
    @State private var busy = false
    @State private var preview: ContextPreview?
    @State private var confirming = false
    @State private var queueReview: QueueReview?

    private var draft: Draft? { store.draft(id) }

    var body: some View {
        Form {
            if let draft {
                if let error = store.issue ?? issue { Text(error).foregroundStyle(.red) }
                if let base = draft.base {
                    Section("Saved on Mac") {
                        Text(base.id).font(.caption.monospaced()).textSelection(.enabled)
                        LabeledContent("Revision", value: String(base.revision))
                        LabeledContent("Status", value: base.status)
                        if let commit = base.approved_commit {
                            Text("Approved commit " + commit).font(.caption).textSelection(.enabled)
                        }
                        if let path = base.path { Text(path).font(.caption).textSelection(.enabled) }
                        if let history = base.history, history.contains(where: { $0 < base.revision }) {
                            NavigationLink("Previous revisions") {
                                List(history.filter { $0 < base.revision }, id: \.self) { revision in
                                    NavigationLink("Revision " + String(revision)) {
                                        ChangeSnapshot(connection: connection, spec: base.id, revision: revision)
                                    }
                                }.navigationTitle("Revision history")
                            }
                        }
                        ForEach(Array((base.runs ?? []).enumerated()), id: \.offset) { index, run in
                            LabeledContent(run.id ?? "Run \(index + 1)", value: run.status ?? run.state ?? "Recorded")
                            ForEach(Array((run.evidence ?? []).enumerated()), id: \.offset) { _, entry in
                                Text(entry).font(.caption).textSelection(.enabled)
                            }
                        }
                        Button("Refresh status") { Task { await refresh() } }.disabled(busy || draft.pending != nil)
                    }
                }
                if let pending = draft.pending {
                    Section("Awaiting receipt") {
                        Text("Retry the saved \(pending.action) request when connected.")
                        Button("Retry request") { Task { await send(pending) } }.disabled(busy)
                    }
                }
                if let other = draft.competing {
                    Section("Mac revision \(other.revision)") {
                        Text(other.title).font(.headline)
                        Text(other.markdown).textSelection(.enabled)
                        Text((other.targets + other.criteria + (other.decisions ?? []) + (other.questions ?? [])).joined(separator: "\n"))
                            .font(.callout).textSelection(.enabled)
                        Text("Review the Mac changes alongside your text below, then choose the base for your next save.")
                        Button("Keep my edits on this revision") {
                            change { $0.base = other; $0.competing = nil }
                        }
                        Button("Use Mac version", role: .destructive) { store.update(Draft(saved: other, id: id)) }
                    }
                }
                fields(draft)
                    .disabled(busy || draft.pending != nil)
                Section {
                    Button(draft.base == nil ? "Create on Mac" : "Save revision") {
                        Task { await perform(draft.base == nil ? "create" : "save") }
                    }.disabled(!draft.edited || draft.title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || locked)
                }
                if draft.base != nil {
                    Section("Specs chat") {
                        Picker("Model provider", selection: binding(\.provider, "local")) {
                            Text("Local").tag("local")
                            Text("OpenAI").tag("openai")
                        }
                        TextField("Ask for a revision, or type /queue", text: binding(\.prompt, ""), axis: .vertical)
                        let words = draft.prompt.split(whereSeparator: { $0.isWhitespace })
                        let queue = words.first == "/queue"
                        Button(queue ? "Review queue request" : draft.provider == "openai" ? "Review OpenAI context" : "Draft with local model") {
                            Task { await perform(queue ? "queue-review" : draft.provider == "openai" ? "preview" : "turn") }
                        }.disabled(draft.edited || words.isEmpty)
                    }.disabled(locked)
                }
                if busy { ProgressView() }
            }
        }
        .navigationTitle(draft.flatMap { $0.title.isEmpty ? nil : $0.title } ?? "New spec")
        .navigationBarTitleDisplayMode(.inline)
        .task { if draft?.base != nil && draft?.pending == nil { await refresh() } }
        .confirmationDialog("Approve this exact revision and its targets for execution on the Mac?",
                            isPresented: $confirming, titleVisibility: .visible) {
            if let review = queueReview {
                Button("Queue revision " + String(review.revision)) {
                    guard draft?.base?.id == review.id, draft?.base?.revision == review.revision, draft?.edited == false else { return }
                    Task { await perform("queue-from-chat", digest: review.queue_token) }
                }
            }
        } message: {
            if let review = queueReview {
                Text(([review.title] + review.targets + review.criteria).joined(separator: "\n"))
            }
        }
        .sheet(isPresented: Binding(get: { preview != nil }, set: { if !$0 { preview = nil } })) {
            if let context = preview {
                NavigationStack {
                    List {
                        Section("Model") { Text(context.model) }
                        ForEach(Array(context.messages.enumerated()), id: \.offset) { _, message in
                            Section(message.role) { Text(message.content).textSelection(.enabled) }
                        }
                        Button("Send this context to OpenAI") {
                            preview = nil
                            Task { await perform("turn", digest: context.preview_digest) }
                        }
                    }
                    .navigationTitle("Outbound context")
                    .toolbar { Button("Cancel") { preview = nil } }
                }
            }
        }
    }

    private func fields(_ draft: Draft) -> some View {
        Group {
            Section("Change") {
                if draft.base == nil {
                    Picker("Owning project", selection: binding(\.project, "ki")) {
                        Text("KI platform").tag("ki")
                        ForEach(store.index.projects.filter { $0.id != "ki" }) { p in Text(p.title).tag(p.id) }
                    }
                } else { LabeledContent("Project", value: store.index.projects.first { $0.id == draft.project }?.title ?? draft.project) }
                TextField("Title", text: binding(\.title, ""))
                TextEditor(text: binding(\.markdown, "")).frame(minHeight: 150).accessibilityLabel("Requirements in Markdown")
            }
            Section("Affected components") {
                ForEach(Array(Set(store.index.targets + draft.targets)).sorted(), id: \.self) { target in
                    Toggle(target, isOn: targetBinding(target))
                }
            }
            if draft.targets.count > 1 {
                Section("Dependencies") {
                    ForEach(draft.targets, id: \.self) { target in
                        dependencyPicker(target, draft)
                    }
                    ForEach(draft.dependencies, id: \.self) { edge in Text(edge.target + " requires " + edge.requires).font(.caption) }
                }
            }
            Section("Acceptance criteria") { TextField("One check per line", text: binding(\.criteria, ""), axis: .vertical) }
            Section("Decisions") { TextField("One decision per line", text: binding(\.decisions, ""), axis: .vertical) }
            Section("Open questions") { TextField("One question per line", text: binding(\.questions, ""), axis: .vertical) }
        }
    }

    private func targetBinding(_ target: String) -> Binding<Bool> {
        Binding(get: { draft?.targets.contains(target) ?? false }, set: { isOn in
            change { current in
                current.targets.removeAll { $0 == target }
                if isOn { current.targets.append(target) }
                else { current.dependencies.removeAll { $0.target == target || $0.requires == target } }
            }
        })
    }

    private func dependencyPicker(_ target: String, _ draft: Draft) -> some View {
        Menu(target + " requires…") {
            ForEach(draft.targets.filter { $0 != target }, id: \.self) { prerequisite in
                let edge = Dependency(target: target, requires: prerequisite)
                Button {
                    change { current in
                        if current.dependencies.contains(edge) { current.dependencies.removeAll { $0 == edge } }
                        else { current.dependencies.append(edge) }
                    }
                } label: {
                    Label(prerequisite, systemImage: draft.dependencies.contains(edge) ? "checkmark.circle.fill" : "circle")
                }
            }
        }
    }

    private var locked: Bool { busy || draft?.pending != nil || draft?.competing != nil }

    private func change(_ edit: (inout Draft) -> Void) {
        guard var draft else { return }
        edit(&draft)
        store.update(draft)
    }

    private func binding<T>(_ path: WritableKeyPath<Draft, T>, _ fallback: T) -> Binding<T> {
        Binding(get: { draft?[keyPath: path] ?? fallback }, set: { value in change { $0[keyPath: path] = value } })
    }

    private func refresh() async {
        guard !busy, let base = draft?.base else { return }
        busy = true
        defer { busy = false }
        do {
            let current: SavedChange = try await connection.request("changes/\(base.id)")
            guard var draft, draft.base?.revision == base.revision, draft.pending == nil else { return }
            if current.revision != base.revision && draft.edited {
                draft.competing = current
            } else if !draft.edited {
                let retainedPrompt = draft.prompt, provider = draft.provider
                draft = Draft(saved: current, id: id)
                draft.prompt = retainedPrompt
                draft.provider = provider
            } else { draft.base = current }
            store.update(draft)
            issue = nil
        } catch where !Task.isCancelled { issue = error.localizedDescription } catch {}
    }

    private func perform(_ action: String, digest: String? = nil) async {
        guard let draft, !locked else { return }
        let request = draft.request(for: action, digest: digest)
        if action == "queue-review" {
            busy = true
            defer { busy = false }
            do {
                queueReview = try await connection.request("changes/queue-review", body: JSONEncoder().encode(request))
                confirming = true
                issue = nil
            } catch { issue = error.localizedDescription }
        } else if action == "preview" {
            busy = true
            defer { busy = false }
            do {
                preview = try await connection.request("changes/preview", body: JSONEncoder().encode(request))
                issue = nil
            } catch { issue = error.localizedDescription }
        } else {
            let pending = PendingChange(action: action, request: request)
            change { $0.pending = pending }
            if store.issue == nil { await send(pending) }
        }
    }

    private func send(_ pending: PendingChange) async {
        guard !busy, store.persist() else { return }
        busy = true
        issue = nil
        do {
            let record: SavedChange = try await connection.request("changes/\(pending.action)",
                                                                   body: JSONEncoder().encode(pending.request))
            var synced = Draft(saved: record, id: id)
            synced.provider = draft?.provider ?? "local"
            store.update(synced)
        } catch {
            if let status = (error as? ConnectionIssue)?.status, (400..<500).contains(status) && ![408, 425, 429].contains(status) {
                change { $0.pending = nil }
                if status == 409 {
                    busy = false
                    await refresh()
                }
            }
            issue = error.localizedDescription
        }
        busy = false
    }
}

private struct ChangeSnapshot: View {
    let connection: CreatorConnection
    let spec: String
    let revision: Int
    @State private var loaded: SavedChange?
    @State private var issue: String?

    var body: some View {
        List {
            if let record = loaded {
                Section(record.title) { Text(record.markdown).textSelection(.enabled) }
                Section("Targets") { ForEach(record.targets, id: \.self) { Text($0) } }
                Section("Acceptance") { ForEach(record.criteria, id: \.self) { Text($0) } }
                ForEach(Array((record.runs ?? []).enumerated()), id: \.offset) { _, run in
                    Section(run.id ?? "Execution") {
                        Text(run.state ?? "Recorded")
                        ForEach(Array((run.evidence ?? []).enumerated()), id: \.offset) { _, detail in Text(detail) }
                    }
                }
            } else if let issue { Text(issue) }
            else { ProgressView() }
        }
        .navigationTitle("Revision " + String(revision))
        .task {
            do { loaded = try await connection.request("changes/\(spec)/revisions/\(revision)") }
            catch { issue = error.localizedDescription }
        }
    }
}
