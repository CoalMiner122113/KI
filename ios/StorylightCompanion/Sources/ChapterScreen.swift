import ImageIO
import SwiftUI

struct ChapterScreen: View {
    @EnvironmentObject private var library: Library
    let book: InstalledBook
    let index: Int
    let evidence: Snapshot.Evidence?
    let returnToWorld: (() -> Void)?
    let openChapter: (Int) -> Void

    @State private var scene: String?
    @State private var fullParagraph: Int?
    @State private var summaryParagraph: Int?
    @State private var sourceParagraph: Int? = -1
    @State private var sourceTextHidden: Bool?
    @State private var sourceImageHidden: Bool?
    @State private var ready = false
    @State private var detailImage: Snapshot.Artwork?

    private var chapter: Snapshot.Chapter { book.content.chapters[index] }
    private var saved: ReadingState { library.state(for: book) }
    private var textModes: [ChapterTextMode] { chapter.textModes }
    private var preferredMode: ChapterTextMode { saved.textMode ?? .fullText }
    private var mode: ChapterTextMode {
        let requested = evidence.map { $0.origin == "recap" ? ChapterTextMode.summary : .fullText } ?? preferredMode
        return textModes.contains(requested) ? requested : textModes.first ?? requested
    }
    private var hasText: Bool { evidence != nil || !textModes.isEmpty }
    private var hasImage: Bool { !chapter.scenes.isEmpty }
    private var canSwitchMode: Bool { panels.text && textModes.count == 2 && evidence == nil }
    private var panels: (text: Bool, image: Bool) {
        let textHidden = sourceTextHidden ?? saved.textHidden
        let imageHidden = sourceImageHidden ?? saved.imageHidden ?? false
        let image = hasImage && (!imageHidden || !hasText)
        return (hasText && (!textHidden || !image), image)
    }
    private var position: Binding<Int?> {
        if evidence != nil { return $sourceParagraph }
        let current = mode == .summary ? $summaryParagraph : $fullParagraph
        return Binding(get: { current.wrappedValue }, set: { value in
            if let value { current.wrappedValue = value }
        })
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 4) {
                if let returnToWorld {
                    Button("Back to article", systemImage: "arrow.uturn.backward", action: returnToWorld)
                } else {
                    Button("All chapters", systemImage: "list.bullet") { openChapter(-1) }
                }
                Text(chapter.title).font(.headline).lineLimit(2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .accessibilityAddTraits(.isHeader)
                Button("Previous chapter", systemImage: "chevron.left") { openChapter(index - 1) }
                    .disabled(index == 0)
                Button("Next chapter", systemImage: "chevron.right") { openChapter(index + 1) }
                    .disabled(index + 1 == book.content.chapters.count)
            }
            .labelStyle(.iconOnly).buttonStyle(ReaderButton())
            .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            .padding(.horizontal, 10).padding(.vertical, 4)
            if (hasImage && hasText) || canSwitchMode {
                HStack(spacing: 8) {
                    if canSwitchMode {
                        Picker("Chapter text mode", selection: Binding(get: { mode }, set: { value in
                            library.update(book) { $0.textMode = value }
                        })) {
                            ForEach(textModes, id: \.self) { choice in Text(choice.title).tag(choice) }
                        }
                        .pickerStyle(.segmented)
                    } else {
                        Text(evidence != nil ? "Source view" : panels.text ? mode.title : "Scene view").sectionLabel()
                        Spacer()
                    }
                    if hasText && hasImage { panelControls }
                }
                .padding(.horizontal, 16).padding(.bottom, 8)
                .dynamicTypeSize(...DynamicTypeSize.xxLarge)
            }
            Divider()
            GeometryReader { area in
                let split = panels.text && panels.image
                let panelHeight = split ? max(0, (area.size.height - 1) / 2) : area.size.height
                VStack(spacing: 0) {
                    if panels.image { gallery.frame(height: panelHeight).clipped() }
                    if split { Divider().frame(height: 1) }
                    if panels.text {
                        textPane.id(mode).frame(height: panelHeight)
                            .contentShape(Rectangle())
                            .simultaneousGesture(DragGesture(minimumDistance: 24).onEnded { value in
                                let offset = value.translation
                                guard abs(offset.width) >= 60, abs(offset.width) > 2 * abs(offset.height) else { return }
                                let destination = index + (offset.width < 0 ? 1 : -1)
                                if book.content.chapters.indices.contains(destination) { openChapter(destination) }
                            })
                    }
                    if !panels.text && !panels.image {
                        ContentUnavailableView("Chapter content unavailable", systemImage: "book.closed",
                                               description: Text("Re-export the book from the Mac to get chapter content."))
                    }
                }
                .frame(width: area.size.width)
            }
        }
        .sheet(item: $detailImage) { image in
            ImageDetail(book: book, image: image)
        }
        .onAppear {
            if saved.chapterID == chapter.id {
                scene = chapter.scenes.first { $0.id == saved.sceneID }?.id ?? chapter.scenes.first?.id
            } else {
                scene = chapter.scenes.first?.id
            }
            fullParagraph = saved.position(.fullText, for: chapter)
            summaryParagraph = saved.position(.summary, for: chapter)
            if evidence == nil {
                library.update(book) { state in
                    state.chapterID = chapter.id
                    state.lastReadAt = .now
                    state.sceneID = scene
                    state.paragraph = chapter.textModes.first == .summary ? summaryParagraph : fullParagraph
                }
            }
            ready = true
        }
        .onChange(of: scene) { _, value in
            if ready && evidence == nil { library.update(book) { $0.sceneID = value } }
        }
        .onChange(of: fullParagraph) { _, value in savePosition(value, in: .fullText) }
        .onChange(of: summaryParagraph) { _, value in savePosition(value, in: .summary) }
    }

    @ViewBuilder private var panelControls: some View {
        Button(panels.text ? "Hide text" : "Show text", systemImage: "text.alignleft") {
            let hide = panels.text
            if evidence != nil {
                if !hide { sourceParagraph = -1 }
                sourceTextHidden = hide
            } else {
                library.update(book) { $0.textHidden = hide }
            }
        }
        .labelStyle(.iconOnly).buttonStyle(ReaderButton(active: panels.text))
        .disabled(panels.text && !panels.image)
        Button(panels.image ? "Hide image" : "Show image", systemImage: "photo") {
            let hide = panels.image
            if evidence != nil { sourceImageHidden = hide }
            else { library.update(book) { $0.imageHidden = hide } }
        }
        .labelStyle(.iconOnly).buttonStyle(ReaderButton(active: panels.image))
        .disabled(panels.image && !panels.text)
    }

    private func savePosition(_ value: Int?, in textMode: ChapterTextMode) {
        guard ready, panels.text, evidence == nil, mode == textMode, let value else { return }
        library.update(book) { $0.savePosition(value, mode: textMode, chapterID: chapter.id) }
    }

    private var gallery: some View {
        VStack(spacing: 2) {
            TabView(selection: $scene) {
                ForEach(chapter.scenes) { image in
                    Button { detailImage = image } label: {
                        ArtworkView(artwork: image, folder: book.folder)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(image.title)
                    .accessibilityHint("Opens scene details")
                    .tag(Optional(image.id))
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            if chapter.scenes.count > 1 {
                let position = chapter.scenes.firstIndex { $0.id == scene } ?? 0
                HStack {
                    Button("Previous image", systemImage: "chevron.left") {
                        scene = chapter.scenes[position - 1].id
                    }
                    .labelStyle(.iconOnly).disabled(position == 0)
                    Text("Image \(position + 1) of \(chapter.scenes.count)").font(.caption)
                    Button("Next image", systemImage: "chevron.right") {
                        scene = chapter.scenes[position + 1].id
                    }
                    .labelStyle(.iconOnly).disabled(position == chapter.scenes.count - 1)
                }.buttonStyle(ReaderButton()).dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            }
        }
        .padding(.top, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(KI.panel)
    }

    private var textPane: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 14) {
                if let evidence {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(evidence.origin == "chapter" ? "Source passage" :
                                evidence.origin == "recap" ? "Source recap excerpt" : "Analysis excerpt")
                            .font(.headline)
                        Text(evidence.quote)
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(14).panel(KI.soft).id(-1)
                }
                if textModes.count == 1 {
                    Text(mode == .summary ? "Full text unavailable" : "Summary unavailable")
                        .font(.caption).foregroundStyle(.secondary)
                }
                ForEach(Array(chapter.blocks(for: mode).enumerated()), id: \.offset) { offset, text in
                    Text(text).font(.system(.title3, design: .serif)).lineSpacing(6)
                        .frame(maxWidth: .infinity, alignment: .leading).id(offset)
                }
            }
            .scrollTargetLayout()
            .padding(.vertical, 20)
        }
        .scrollPosition(id: position)
        .padding(.horizontal, 22)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

private struct ReaderButton: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    var active = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .frame(minWidth: 44, minHeight: 44)
            .foregroundStyle(KI.leaf)
            .background(active ? KI.soft : .clear, in: RoundedRectangle(cornerRadius: 10))
            .contentShape(Rectangle())
            .opacity(enabled ? (configuration.isPressed ? 0.55 : 1) : 0.4)
    }
}

struct ImageDetail: View {
    @Environment(\.dismiss) private var dismiss
    let book: InstalledBook
    let image: Snapshot.Artwork
    @State private var descriptionShown = false
    @State private var suggesting = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    ArtworkView(artwork: image, folder: book.folder).frame(height: 340).panel()
                    DisclosureGroup("Scene description", isExpanded: $descriptionShown) {
                        Text(image.description ?? "No scene description was included in this snapshot.")
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(.vertical, 8)
                    }
                    .padding(14).panel()
                    if image.targetId != nil {
                        Button("Suggest improvement", systemImage: "photo.badge.plus") { suggesting = true }
                            .buttonStyle(PrimaryButton())
                    }
                }.padding()
            }
            .background(KI.page)
            .navigationTitle(image.title)
            .storylightBar()
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
        .sheet(isPresented: $suggesting) { FeedbackComposer(book: book, target: .image(image)) }
    }
}

struct ArtworkView: View {
    let artwork: Snapshot.Artwork
    let folder: URL
    var cropped = false
    @State private var thumbnail: UIImage?

    var body: some View {
        GeometryReader { geometry in
            Group {
                if let thumbnail {
                    Image(uiImage: thumbnail).resizable().aspectRatio(contentMode: cropped ? .fill : .fit)
                        .accessibilityLabel(artwork.role == "reference" ? artwork.description ?? artwork.title : artwork.title)
                } else {
                    Color(.secondarySystemBackground).overlay {
                        Label("Image unavailable", systemImage: "photo")
                    }.accessibilityLabel(artwork.title)
                }
            }
            .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .task(id: artwork.file) {
            let url = folder.appendingPathComponent(artwork.file)
            let image = await Task.detached {
                guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
                      let frame = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                        kCGImageSourceCreateThumbnailFromImageAlways: true,
                        kCGImageSourceCreateThumbnailWithTransform: true,
                        kCGImageSourceThumbnailMaxPixelSize: cropped ? 180 : 1600,
                      ] as CFDictionary) else { return nil as UIImage? }
                return UIImage(cgImage: frame)
            }.value
            if !Task.isCancelled { thumbnail = image }
        }
    }
}
