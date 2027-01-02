import SwiftUI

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
                Section {
                    Text(target.title).font(.headline)
                    if let original = target.original, original != target.title { Text(original).foregroundStyle(KI.dim) }
                    TextField("Describe what should change", text: $change, axis: .vertical)
                        .lineLimit(4...10)
                    if note.utf8.count > 4000 { Text("Shorten the suggestion to save it.").foregroundStyle(.red) }
                    if let error { Text(error).foregroundStyle(.red) }
                }
            }
            .navigationTitle(["scene", "reference"].contains(target.kind) ? "Suggest improvement" : "Suggest correction")
            .storylightBar()
            .scrollContentBackground(.hidden).background(KI.page)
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
                Text("Choose Feedback next to Library to share this with your Mac.")
            }
        }
    }
}

struct FeedbackOutbox: View {
    @EnvironmentObject private var library: Library
    @State private var file: URL?
    @State private var error: String?

    var body: some View {
        Page {
            Text("Feedback").pageTitle()
            if library.feedback.isEmpty {
                Spotlight {
                    VStack(alignment: .leading, spacing: 12) {
                        Image(systemName: "tray").font(.largeTitle).foregroundStyle(KI.mint)
                        Text("No saved suggestions").font(.title2.bold())
                        Text("Suggest a correction in World or open a scene to suggest an improvement. Your notes stay on this iPhone until you share them.")
                            .foregroundStyle(KI.quiet)
                    }
                }
            } else {
                VStack(alignment: .leading, spacing: 12) {
                    if let file {
                        ShareLink(item: file) { Label("Share feedback file", systemImage: "square.and.arrow.up") }
                            .buttonStyle(PrimaryButton())
                    }
                    if let error { Text(error).foregroundStyle(.red) }
                    Text("AirDrop the file to your Mac and import it from Storylight’s Project menu. Your notes stay here for reuse.")
                        .font(.subheadline).foregroundStyle(KI.dim)
                }
                .frame(maxWidth: .infinity, alignment: .leading).padding(16).panel(KI.soft)
                Text("Saved on iPhone · \(library.feedback.count)").sectionLabel()
                ForEach(library.feedback.reversed()) { item in
                    VStack(alignment: .leading, spacing: 8) {
                        Text(item.bookTitle).font(.caption.bold()).foregroundStyle(KI.leaf)
                        Text(item.target.title).font(.headline)
                        Text(item.change)
                        Text(item.createdAt, style: .date).font(.caption).foregroundStyle(KI.dim)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading).padding(16).panel()
                }
            }
        }
        .onAppear {
            guard !library.feedback.isEmpty else { return }
            do { file = try library.feedbackExport() } catch { self.error = error.localizedDescription }
        }
    }
}
