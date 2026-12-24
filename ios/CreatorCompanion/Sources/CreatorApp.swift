import SwiftUI

@main
struct CreatorApp: App {
    var body: some Scene {
        WindowGroup { ProjectsScreen() }
    }
}

private struct ProjectsScreen: View {
    @State private var connection: CreatorConnection?
    @State private var projects: [CreatorProject] = []
    @State private var showingSetup = false
    @State private var author = false
    @State private var loading = false
    @State private var issue: String?

    var body: some View {
        Group {
            if let connection, author {
                TabView {
                    NavigationStack { ChangeListScreen(connection: connection).id(connection.enrollmentKey) }
                        .tabItem { Label("Specs", systemImage: "doc.text") }
                    library.tabItem { Label("Library", systemImage: "books.vertical") }
                }
            } else {
                library
            }
        }
        .task {
            do {
                connection = try CreatorConnection.load()
                if let connection { await loadAccess(connection) }
                await refresh()
            } catch { issue = error.localizedDescription }
        }
        .sheet(isPresented: $showingSetup) {
            SetupScreen(address: connection?.address.absoluteString ?? "") { candidate, available in
                author = false
                connection = candidate
                projects = available
                issue = nil
                Task { await loadAccess(candidate) }
            }
        }
    }

    private func loadAccess(_ candidate: CreatorConnection) async {
        let key = "author-" + candidate.enrollmentKey
        author = UserDefaults.standard.bool(forKey: key)
        do {
            let access: CreatorConnection.Access = try await candidate.request("access")
            guard connection?.token == candidate.token else { return }
            author = access.author
            UserDefaults.standard.set(author, forKey: key)
        } catch {
            // A new hub is required for the authoring API. Keep the last confirmed
            // access level while offline so local drafts remain reachable.
        }
    }

    private var library: some View {
        NavigationStack {
            Group {
                if let connection {
                    if loading && projects.isEmpty {
                        ProgressView("Loading projects…")
                    } else if let issue {
                        ContentUnavailableView {
                            Label("Creator unavailable", systemImage: "network.slash")
                        } description: {
                            Text(issue)
                        } actions: {
                            Button("Retry") { Task { await refresh() } }
                        }
                    } else if projects.isEmpty {
                        ContentUnavailableView {
                            Label("No active projects", systemImage: "folder")
                        } actions: {
                            Button("Refresh") { Task { await refresh() } }
                        }
                    } else {
                        List(projects) { project in
                            NavigationLink(value: project) {
                                Label(project.title, systemImage: "folder")
                            }
                        }
                        .refreshable { await refresh() }
                        .navigationDestination(for: CreatorProject.self) { project in
                            LibraryScreen(project: project, connection: connection)
                        }
                    }
                } else {
                    ContentUnavailableView {
                        Label("Connect to Creator", systemImage: "macbook.and.iphone")
                    } description: {
                        Text(issue ?? "Use the address and device token from Creator’s iPhone setup on the Mac.")
                    } actions: {
                        Button("Set Up Connection") { showingSetup = true }
                            .buttonStyle(.borderedProminent)
                    }
                }
            }
            .navigationTitle("Creator")
            .toolbar {
                if connection != nil {
                    Button("Connection", systemImage: "gearshape") { showingSetup = true }
                }
            }
        }

    }

    private func refresh() async {
        guard let connection, !loading else { return }
        loading = true
        defer { loading = false }
        do {
            let available = try await connection.projects()
            guard self.connection?.token == connection.token else { return }
            projects = available
            issue = nil
        } catch {
            guard self.connection?.token == connection.token, !Task.isCancelled else { return }
            issue = error.localizedDescription
        }
    }
}

private struct SetupScreen: View {
    @Environment(\.dismiss) private var dismiss
    @State var address: String
    var connected: (CreatorConnection, [CreatorProject]) -> Void
    @State private var token = ""
    @State private var issue: String?
    @State private var busy = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("https://mac.tailnet.ts.net", text: $address)
                        .accessibilityLabel("Mac address")
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Device token", text: $token)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } footer: {
                    Text("Find these in Creator → iPhone setup on the Mac. Keep Tailscale connected on both devices.")
                }
                if let issue { Text(issue).foregroundStyle(.red) }
                Button(busy ? "Connecting…" : "Connect") { Task { await connect() } }
                    .disabled(busy || address.isEmpty || token.isEmpty)
            }
            .navigationTitle("KI Connection")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() }.disabled(busy) } }
        }
        .interactiveDismissDisabled(busy)
    }

    private func connect() async {
        busy = true
        issue = nil
        defer { busy = false }
        do {
            let candidate = try CreatorConnection(address: address, token: token)
            let projects = try await candidate.projects()
            try candidate.save()
            connected(candidate, projects)
            dismiss()
        } catch {
            issue = error.localizedDescription
        }
    }
}

private struct LibraryScreen: View {
    let project: CreatorProject
    let connection: CreatorConnection
    @State private var library: CreatorLibrary?
    @State private var issue: String?
    @State private var showingFeedback = false

    var body: some View {
        List {
            if let issue {
                Text(issue).foregroundStyle(.red)
                Button("Retry") { Task { await load() } }
            } else if let library {
                if library.entries.isEmpty {
                    ContentUnavailableView("No saved specs", systemImage: "doc.text")
                } else {
                    ForEach(sections, id: \.kind) { section in
                        let entries = library.entries.filter { $0.kind == section.kind && !$0.versions.isEmpty }
                        if !entries.isEmpty {
                            Section(section.title) {
                                ForEach(entries) { group in
                                    NavigationLink {
                                        SpecScreen(project: project, connection: connection, group: group)
                                    } label: {
                                        Text(group.title)
                                    }
                                }
                            }
                        }
                    }
                }
            } else {
                ProgressView("Loading specs…")
            }
        }
        .navigationTitle(project.title)
        .toolbar { Button("Feedback", systemImage: "square.and.pencil") { showingFeedback = true } }
        .task { await load() }
        .refreshable { await load() }
        .sheet(isPresented: $showingFeedback) {
            FeedbackScreen(project: project, spec: nil, connection: connection)
        }
    }

    private let sections = [
        (kind: "project", title: "Project"), (kind: "service", title: "Services"),
        (kind: "tool", title: "Tools"), (kind: "ios-app", title: "iOS Apps"),
        (kind: "proposal", title: "Proposals")
    ]

    private func load() async {
        do {
            library = try await connection.library(project)
            issue = nil
        } catch where !Task.isCancelled {
            issue = error.localizedDescription
        } catch {}
    }
}

private struct SpecScreen: View {
    let project: CreatorProject
    let connection: CreatorConnection
    let group: CreatorSpecGroup
    @State private var selection: String
    @State private var document: CreatorSpec?
    @State private var source = false
    @State private var issue: String?
    @State private var showingFeedback = false

    init(project: CreatorProject, connection: CreatorConnection, group: CreatorSpecGroup) {
        self.project = project
        self.connection = connection
        self.group = group
        _selection = State(initialValue: group.versions.first?.id ?? "")
    }

    var body: some View {
        VStack(spacing: 0) {
            if group.versions.count > 1 {
                Picker("Spec version", selection: $selection) {
                    ForEach(group.versions) { spec in Text(spec.status).tag(spec.id) }
                }
                .padding(.horizontal)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if let document, document.id == selection, let markdown = document.markdown {
                VStack(spacing: 0) {
                    Picker("Spec format", selection: $source) {
                        Text("Rendered").tag(false)
                        Text("Markdown").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .padding()
                    if source {
                        ScrollView {
                            Text(verbatim: markdown)
                                .font(.system(.body, design: .monospaced))
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding()
                        }
                    } else {
                        MarkdownReader(markdown: markdown) {
                            source = true
                            issue = "The reader could not render this spec. Its Markdown is available."
                        }
                    }
                    if let issue {
                        Text(issue).font(.footnote).foregroundStyle(.secondary).padding()
                    }
                }
            } else if let issue {
                ContentUnavailableView {
                    Label("Spec unavailable", systemImage: "doc.text")
                } description: {
                    Text(issue)
                } actions: {
                    Button("Retry") { Task { await load() } }
                }
            } else {
                ProgressView("Loading spec…")
            }
        }
        .navigationTitle(group.title)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            Button("Feedback", systemImage: "square.and.pencil") { showingFeedback = true }
                .disabled(document?.id != selection)
        }
        .task(id: selection) { await load() }
        .sheet(isPresented: $showingFeedback) {
            FeedbackScreen(project: project, spec: document, connection: connection)
        }
    }

    private func load() async {
        guard let reference = group.versions.first(where: { $0.id == selection }) else { return }
        issue = nil
        do {
            let spec = try await connection.spec(reference, project: project)
            guard !Task.isCancelled, selection == reference.id else { return }
            guard spec.markdown != nil else { throw ConnectionIssue("Creator returned an empty spec.") }
            document = spec
        } catch where !Task.isCancelled && selection == reference.id {
            issue = error.localizedDescription
        } catch {}
    }
}

private struct FeedbackScreen: View {
    @Environment(\.dismiss) private var dismiss
    let project: CreatorProject
    let spec: CreatorSpec?
    let connection: CreatorConnection
    @State private var kind = "suggestion"
    @State private var text = ""
    @State private var issue: String?
    @State private var attempt: Submission?
    @State private var sending = false
    @State private var sent = false

    var body: some View {
        NavigationStack {
            Group {
                if sent {
                    ContentUnavailableView {
                        Label("Sent to Creator", systemImage: "checkmark.circle")
                    } description: {
                        Text("Your note is in iPhone feedback for \(project.title) on the Mac.")
                    } actions: {
                        Button("Done") { dismiss() }.buttonStyle(.borderedProminent)
                    }
                } else {
                    Form {
                        Section {
                            LabeledContent("Project", value: project.title)
                            if let spec { LabeledContent("Spec", value: "\(spec.title) · \(spec.status)") }
                            Picker("Type", selection: $kind) {
                                Text("Suggestion").tag("suggestion")
                                Text("Feedback").tag("feedback")
                            }
                            TextEditor(text: $text)
                                .frame(minHeight: 130)
                                .accessibilityLabel("Feedback message")
                        }
                        .disabled(sending)
                        if let issue { Text(issue).foregroundStyle(.red) }
                        Button(sending ? "Sending…" : "Send to Creator") { Task { await send() } }
                            .disabled(sending || message.isEmpty || message.unicodeScalars.count > 4000)
                    }
                }
            }
            .navigationTitle("Send Feedback")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                if !sent {
                    ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() }.disabled(sending) }
                }
            }
        }
        .interactiveDismissDisabled(sending)
    }

    private var message: String { text.trimmingCharacters(in: .whitespacesAndNewlines) }

    private func send() async {
        let existingID = attempt?.kind == kind && attempt?.text == message ? attempt?.id : nil
        let submission = Submission(id: existingID ?? UUID(), kind: kind, revision: spec?.id, text: message)
        attempt = submission
        sending = true
        issue = nil
        defer { sending = false }
        do {
            try await connection.submit(submission, project: project)
            sent = true
        } catch {
            issue = error.localizedDescription
        }
    }
}
