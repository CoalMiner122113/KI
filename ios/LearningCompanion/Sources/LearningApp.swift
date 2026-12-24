import SwiftUI

@main
struct LearningApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var store = LearningStore()

    var body: some Scene {
        WindowGroup {
            LibraryScreen()
                .environmentObject(store)
                .task(id: scenePhase) {
                    guard scenePhase == .active else { return }
                    while !Task.isCancelled {
                        await store.sync()
                        do { try await Task.sleep(for: .seconds(15)) }
                        catch { return }
                    }
                }
                .alert("KI Learning", isPresented: Binding(get: { store.error != nil },
                                                            set: { if !$0 { store.error = nil } })) {
                    Button("OK") { store.error = nil }
                } message: {
                    Text(store.error ?? "")
                }
        }
    }
}

private struct LibraryScreen: View {
    @EnvironmentObject private var store: LearningStore
    @State private var settings = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Text(store.syncStatus)
                    if store.pending > 0 { Text("\(store.pending) activities awaiting sync").foregroundStyle(.secondary) }
                    if store.enrollment != nil {
                        Button("Sync with Mac") { Task { await store.sync() } }.disabled(store.syncing)
                    } else {
                        Button("Connect to Mac") { settings = true }
                    }
                }
                if let event = store.journal.activity.last(where: { $0.kind == .resume }),
                   let next = store.installed(event.key) {
                    Section {
                        NavigationLink {
                            StudyScreen(original: next, page: StudyPage(rawValue: event.item) ?? .lesson)
                        } label: {
                            VStack(alignment: .leading) {
                                Text("Continue studying")
                                Text(next.title).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
                if !store.downloads.isEmpty {
                    NavigationLink("Review queue") { ReviewQueue() }
                    Section("Downloaded modules") {
                        ForEach(store.downloads, id: \.key) { module in
                            NavigationLink(module.title) { StudyScreen(original: module) }
                                .swipeActions {
                                    Button("Remove download", role: .destructive) {
                                        do { try store.remove(module) } catch { store.report(error) }
                                    }
                                }
                        }
                    }
                }
                Section("Courses on Mac") {
                    if store.courses.isEmpty { Text("Courses appear here after the Mac finishes AI review.") }
                    ForEach(store.courses) { course in
                        NavigationLink(course.title) { CourseScreen(courseID: course.id) }
                    }
                }
                if store.journal.activity.contains(where: { $0.kind == .issue }) {
                    NavigationLink("Reported issues") { ReportedIssues() }
                }
                if store.journal.activity.contains(where: { $0.kind == .quiz }) {
                    NavigationLink("Quiz history") { HistoryScreen(key: nil) }
                }
            }
            .navigationTitle("KI Learning")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Setup", systemImage: "gearshape") { settings = true }
                }
            }
            .sheet(isPresented: $settings) { SettingsScreen() }
            .refreshable { await store.sync() }
        }
    }
}

private struct SettingsScreen: View {
    @EnvironmentObject private var store: LearningStore
    @Environment(\.dismiss) private var dismiss
    @State private var address = ""
    @State private var token = ""
    @State private var busy = false
    @State private var error: String?

    var body: some View {
        NavigationStack {
            Form {
                Section("Private connection") {
                    TextField("Mac HTTPS address", text: $address)
                        .keyboardType(.URL).textContentType(.URL).textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Enrollment token", text: $token).textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("Connect") {
                        busy = true
                        Task {
                            defer { busy = false }
                            do {
                                try await store.enroll(address: address, token: token)
                                token = ""
                                dismiss()
                            } catch { self.error = error.localizedDescription }
                        }
                    }.disabled(busy || address.isEmpty || token.isEmpty || store.syncing || store.downloading)
                    if busy { ProgressView("Connecting") }
                    if let message = error ?? store.enrollmentError {
                        Text(message).foregroundStyle(.red)
                    }
                }
                if store.enrollment != nil {
                    Button("Disconnect this phone", role: .destructive) {
                        do { try store.disconnect(); dismiss() }
                        catch { self.error = error.localizedDescription }
                    }.disabled(busy || store.syncing || store.downloading)
                }
            }
            .navigationTitle("iPhone Setup")
            .toolbar { Button("Done") { dismiss() } }
            .onAppear { address = store.enrollment?.address.absoluteString ?? "" }
        }
    }
}

private struct CourseScreen: View {
    @EnvironmentObject private var store: LearningStore
    let courseID: String

    var body: some View {
        if let course = store.courses.first(where: { $0.id == courseID }) {
            List {
                if store.enrollment != nil {
                    Button("Download available modules") {
                        Task { await store.download(course, modules: course.modules) }
                    }.disabled(store.downloading)
                }
                if store.downloading { ProgressView("Downloading") }
                ForEach(course.modules) { summary in
                    let key = ModuleKey(course: course.id, module: summary.module)
                    let downloaded = store.installed(key)
                    Section(summary.title) {
                        Text(summary.objective)
                        Text("\(summary.minutes) min").foregroundStyle(.secondary)
                        if let warning = summary.warning { Label(warning, systemImage: "exclamationmark.triangle") }
                        if let correction = summary.correction { Text("Correction: \(correction)") }
                        if let module = downloaded {
                            NavigationLink("Study offline") { StudyScreen(original: module) }
                            let ids = Set(module.quiz.map(\.id))
                            let count = Set(store.journal.activity.filter {
                                $0.key == key && $0.kind == .quiz && ids.contains($0.item)
                            }.map(\.item)).count
                            Text("\(count) of \(module.quiz.count) questions attempted").font(.footnote).foregroundStyle(.secondary)
                        }
                        if downloaded?.revision != summary.revision && store.enrollment != nil {
                            Button(downloaded == nil ? "Download module" : "Download correction") {
                                Task { await store.download(course, modules: [summary]) }
                            }.disabled(store.downloading)
                        }
                    }
                }
            }.navigationTitle(course.title)
        } else {
            ContentUnavailableView("Course unavailable", systemImage: "books.vertical")
        }
    }
}

private struct ReportedIssues: View {
    @EnvironmentObject private var store: LearningStore
    var body: some View {
        List(store.journal.activity.filter { $0.kind == .issue }.reversed()) { event in
            VStack(alignment: .leading, spacing: 8) {
                if case .text(let text) = event.value { Text(text) }
                Text(store.issueStatus(event.id)).font(.footnote).foregroundStyle(.secondary)
                Text(event.date.formatted()).font(.caption).foregroundStyle(.secondary)
            }
        }.navigationTitle("Reported Issues")
    }
}

private struct ReviewQueue: View {
    struct Entry: Identifiable {
        let module: LearningModule
        let card: LearningModule.Card
        var id: String { "\(module.course)/\(module.module)/\(card.id)" }
    }
    @EnvironmentObject private var store: LearningStore
    @State private var scheduled: Date?

    var body: some View {
        let due = store.downloads.flatMap { module in
            module.cards.filter { store.due(module, card: $0) <= .now }.map { Entry(module: module, card: $0) }
        }
        List {
            if let scheduled {
                Text("Review scheduled for \(scheduled.formatted(date: .abbreviated, time: .omitted)).")
            }
            if due.isEmpty { Text("No downloaded flashcards are due.") }
            ForEach(due) { entry in
                Section(entry.module.title) {
                    CardScreen(module: entry.module, card: entry.card) { scheduled = $0 }
                }
            }
        }.navigationTitle("Review Queue")
    }
}
