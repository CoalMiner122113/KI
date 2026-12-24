import SwiftUI

struct StudyScreen: View {
    struct Issue: Identifiable { let id: String }
    @EnvironmentObject private var store: LearningStore
    let original: LearningModule
    @State private var page: StudyPage
    @State private var issue: Issue?
    @State private var section: Int?

    init(original: LearningModule, page: StudyPage? = nil) {
        self.original = original
        _page = State(initialValue: page ?? .lesson)
    }

    private var module: LearningModule { store.installed(original.key) ?? original }

    var body: some View {
        ScrollViewReader { reader in
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    Text(module.objective).font(.title3)
                    if let warning = store.summary(module.key)?.warning {
                        Label(warning, systemImage: "exclamationmark.triangle")
                    }
                    if let latest = store.summary(module.key), latest.revision > module.revision {
                        Label("An updated revision is available in the course library.", systemImage: "arrow.down.circle")
                    }
                    if let correction = module.correction { Text("Correction: \(correction)") }
                    Picker("Study section", selection: $page) {
                        ForEach(StudyPage.allCases.filter { $0 != .visual || module.visual != nil }) {
                            Text($0.title).tag($0)
                        }
                    }.pickerStyle(.menu)
                    content
                }
                .padding()
                .frame(maxWidth: 700, alignment: .leading)
            }
            .onChange(of: section) { _, value in
                if let value { reader.scrollTo(value, anchor: .top); section = nil }
            }
        }
        .navigationTitle(module.title)
        .navigationBarTitleDisplayMode(.inline)
        .onAppear {
            if page == .lesson,
               let saved = store.journal.activity.last(where: { $0.key == module.key && $0.kind == .resume }),
               let previous = StudyPage(rawValue: saved.item), previous != .visual || module.visual != nil {
                page = previous
            }
            savePosition()
        }
        .onChange(of: page) { _, _ in savePosition() }
        .onChange(of: module.revision) { _, _ in
            if page == .visual && module.visual == nil { page = .lesson }
        }
        .sheet(item: $issue) { target in IssueScreen(module: module, item: target.id) }
    }

    @ViewBuilder
    private var content: some View {
        switch page {
        case .lesson:
            ForEach(Array(module.sections.enumerated()), id: \.offset) { index, section in
                VStack(alignment: .leading, spacing: 8) {
                    Text(section.title).font(.headline).accessibilityAddTraits(.isHeader)
                    Text(section.text).textSelection(.enabled)
                }.id(index)
            }
            if !module.sources.isEmpty {
                Text("References").font(.headline).accessibilityAddTraits(.isHeader)
                ForEach(Array(module.sources.enumerated()), id: \.offset) { _, source in
                    VStack(alignment: .leading, spacing: 5) {
                        Link(source.title, destination: source.url)
                        Text(source.note).font(.footnote)
                    }
                }
            }
            Button("Report lesson issue") { issue = Issue(id: "lesson") }
        case .visual:
            if let visual = module.visual {
                VisualScreen(visual: visual).id(module.revision)
                Button("Report exercise issue") { issue = Issue(id: "visual") }
            }
        case .quiz:
            ForEach(module.quiz) { question in
                QuizQuestion(module: module, question: question, review: {
                    page = .lesson
                    section = question.section
                }, report: { issue = Issue(id: question.id) })
                Divider()
            }
        case .cards:
            ForEach(module.cards) { card in
                CardScreen(module: module, card: card)
                Divider()
            }
        case .history:
            HistoryRows(key: module.key)
        }
    }

    private func savePosition() {
        do { try store.record(module, .resume, item: page.rawValue, value: .number(0)) }
        catch { store.report(error) }
    }
}

private struct VisualScreen: View {
    let visual: LearningModule.Visual
    @State private var index = 0

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(visual.title).font(.headline).accessibilityAddTraits(.isHeader)
            Text(visual.intro)
            switch visual.kind {
            case .steps:
                Text("Step \(index + 1) of \(visual.entries.count)").font(.caption)
                Text(visual.entries[index].label).bold()
                Text(visual.entries[index].detail)
                HStack {
                    Button("Previous") { index -= 1 }.disabled(index == 0)
                    Spacer()
                    Button("Next") { index += 1 }.disabled(index + 1 == visual.entries.count)
                }.buttonStyle(.bordered)
            case .compare:
                Picker("Compare cases", selection: $index) {
                    ForEach(visual.entries.indices, id: \.self) { entry in
                        Text(visual.entries[entry].label).tag(entry)
                    }
                }
                let value = visual.entries[index].value ?? 0
                let highest = max(1, visual.entries.compactMap(\.value).max() ?? 1)
                ProgressView(value: value, total: highest) {
                    Text(visual.entries[index].label + " · " + value.formatted(.number.precision(.fractionLength(0...3))))
                }
                Text(visual.entries[index].detail)
            case .match:
                let options = visual.entries.map(\.detail).sorted()
                ForEach(visual.entries, id: \.label) { entry in
                    MatchEntry(label: entry.label, correct: entry.detail, options: options)
                }
            }
        }
    }
}

private struct MatchEntry: View {
    let label: String
    let correct: String
    let options: [String]
    @State private var selected: String?

    var body: some View {
        VStack(alignment: .leading) {
            Picker(label, selection: $selected) {
                Text("Choose a match").tag(String?.none)
                ForEach(options, id: \.self) { Text($0).tag(Optional($0)) }
            }.pickerStyle(.navigationLink)
            if let selected {
                Text(selected == correct ? "Correct match." : "Try another match.").font(.callout)
            }
        }
    }
}

private struct QuizQuestion: View {
    @EnvironmentObject private var store: LearningStore
    let module: LearningModule
    let question: LearningModule.Question
    let review: () -> Void
    let report: () -> Void
    @State private var selected: Int?

    private var previous: Int? {
        store.journal.activity.last {
            $0.key == module.key && $0.kind == .quiz && $0.item == question.id
        }?.value.number
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(question.prompt).font(.headline).accessibilityAddTraits(.isHeader)
            if previous == nil && module.review?.contains(question.id) == true {
                Text("Updated question · review again").font(.footnote)
            }
            ForEach(question.choices.indices, id: \.self) { index in
                Button(question.choices[index]) {
                    do {
                        try store.record(module, .quiz, item: question.id, value: .number(index))
                        selected = index
                    } catch { store.report(error) }
                }.buttonStyle(.bordered)
            }
            if let selected = selected ?? previous {
                Text((selected == question.correct ? "Correct. " : "Incorrect. ") + question.explanation)
                if selected != question.correct { Button("Review lesson section", action: review) }
            }
            Button("Report question issue", action: report).font(.footnote)
        }
    }
}

struct CardScreen: View {
    @EnvironmentObject private var store: LearningStore
    let module: LearningModule
    let card: LearningModule.Card
    var onRating: ((Date) -> Void)?
    @State private var revealed = false
    @State private var scheduled: Date?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(card.front).font(.headline).accessibilityAddTraits(.isHeader)
            if module.review?.contains(card.id) == true && store.due(module, card: card) == .distantPast {
                Text("Updated flashcard · review again").font(.footnote)
            }
            if !revealed { Button("Reveal answer") { revealed = true } }
            if revealed {
                Text(card.back)
                ViewThatFits(in: .horizontal) {
                    HStack { ratingButtons }
                    VStack(alignment: .leading) { ratingButtons }
                }.buttonStyle(.bordered)
            }
            if let scheduled {
                Text("Review scheduled for \(scheduled.formatted(date: .abbreviated, time: .omitted)).")
                    .font(.footnote)
            }
        }
    }

    @ViewBuilder
    private var ratingButtons: some View {
        ForEach(Array(["Again", "Hard", "Good", "Easy"].enumerated()), id: \.offset) { index, label in
            Button(label) {
                do {
                    try store.record(module, .card, item: card.id, value: .number(index))
                    let due = store.due(module, card: card)
                    scheduled = due
                    revealed = false
                    onRating?(due)
                } catch { store.report(error) }
            }
        }
    }
}

private struct IssueScreen: View {
    @EnvironmentObject private var store: LearningStore
    @Environment(\.dismiss) private var dismiss
    let module: LearningModule
    let item: String
    @State private var text = ""

    var body: some View {
        NavigationStack {
            Form {
                TextField("What needs correcting?", text: $text, axis: .vertical)
                Button("Save issue") {
                    do {
                        try store.record(module, .issue, item: item, value: .text(text))
                        dismiss()
                    } catch { store.report(error) }
                }.disabled(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || text.count > 1200)
            }.navigationTitle("Report an Issue")
                .toolbar { Button("Cancel") { dismiss() } }
        }
    }
}

struct HistoryScreen: View {
    let key: ModuleKey?
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) { HistoryRows(key: key) }.padding()
        }.navigationTitle("Quiz History")
    }
}

private struct HistoryRows: View {
    @EnvironmentObject private var store: LearningStore
    let key: ModuleKey?

    var body: some View {
        let attempts = store.journal.activity.filter { $0.kind == .quiz && (key == nil || $0.key == key) }
        if attempts.isEmpty { Text("No quiz attempts yet.") }
        ForEach(attempts.reversed()) { event in
            VStack(alignment: .leading, spacing: 4) {
                if let module = store.package(event.key, revision: event.revision),
                   let question = module.quiz.first(where: { $0.id == event.item }),
                   let answer = event.value.number, question.choices.indices.contains(answer) {
                    Text(question.prompt).font(.headline)
                    Text(question.choices[answer] + (question.correct == answer ? " · Correct" : " · Incorrect"))
                    Text(module.title).font(.footnote)
                } else {
                    Text("Quiz attempt").font(.headline)
                }
                Text("Revision \(event.revision) · \(event.date.formatted())").font(.footnote).foregroundStyle(.secondary)
            }.task { await store.retrieveHistory(event) }
            Divider()
        }
    }
}
