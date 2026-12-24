import SwiftUI
import UIKit
import UniformTypeIdentifiers

final class ShareViewController: UIViewController {
    override func viewDidLoad() {
        super.viewDidLoad()
        let host = UIHostingController(rootView: SaveToWishlist(controller: self))
        addChild(host)
        host.view.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(host.view)
        NSLayoutConstraint.activate([
            host.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            host.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            host.view.topAnchor.constraint(equalTo: view.topAnchor),
            host.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        host.didMove(toParent: self)
    }

    func sharedLink() async -> (url: URL, title: String)? {
        let items = extensionContext?.inputItems.compactMap { $0 as? NSExtensionItem } ?? []
        for item in items {
            let providers = item.attachments ?? []
            let urlType = UTType.url.identifier
            var sharedURL: URL?
            var suggestedTitle: String?
            for provider in providers where provider.hasItemConformingToTypeIdentifier(urlType) {
                let value = try? await provider.loadItem(forTypeIdentifier: urlType)
                if let url = value as? URL {
                    sharedURL = WishlistLink.parseURL(url.absoluteString)
                } else if let value = value as? String {
                    sharedURL = WishlistLink.parseURL(value)
                } else if let data = value as? Data, let string = String(data: data, encoding: .utf8) {
                    sharedURL = WishlistLink.parseURL(string)
                }
                if sharedURL != nil {
                    suggestedTitle = provider.suggestedName
                    break
                }
            }
            var text = [item.attributedContentText?.string].compactMap { $0 }
            for provider in providers {
                let textTypes = [UTType.plainText.identifier, UTType.text.identifier]
                guard let type = textTypes.first(where: provider.hasItemConformingToTypeIdentifier),
                      let value = try? await provider.loadItem(forTypeIdentifier: type) else { continue }
                if let string = value as? String {
                    text.append(string)
                } else if let attributed = value as? NSAttributedString {
                    text.append(attributed.string)
                } else if let data = value as? Data, let string = String(data: data, encoding: .utf8) {
                    text.append(string)
                }
            }
            let textLinks = text.compactMap(WishlistLink.fromSharedText)
            if let url = sharedURL ?? textLinks.first?.url {
                let titles = [item.attributedTitle?.string,
                              textLinks.first(where: { $0.url == url })?.title, suggestedTitle]
                let title = titles.compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }
                    .first { !$0.isEmpty && WishlistLink.parseURL($0) == nil } ?? ""
                return (url, title)
            }
        }
        return nil
    }
}

private struct SaveToWishlist: View {
    weak var controller: ShareViewController?
    @State private var link = ""
    @State private var title = ""
    @State private var description = ""
    @State private var lists: [WishlistList] = []
    @State private var listID = WishlistList.personalID
    @State private var isLoading = true
    @State private var savedMessage: String?
    @State private var syncMessage: String?
    @State private var error: String?
    @State private var storeToSync: WishlistStore?

    var body: some View {
        NavigationStack {
            Form {
                if isLoading {
                    ProgressView("Reading shared link…")
                } else if let savedMessage {
                    Label(savedMessage, systemImage: "checkmark.circle.fill")
                        .foregroundStyle(.green)
                    if let syncMessage { Text(syncMessage).foregroundStyle(.secondary) }
                } else {
                    if !lists.isEmpty {
                        Picker("Wishlist", selection: $listID) {
                            ForEach(lists) { list in
                                Text(list.destinationTitle).tag(list.id)
                            }
                        }
                    }
                    TextField("Link", text: $link, prompt: Text("https://"))
                        .accessibilityLabel("Link")
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    TextField("Name (optional)", text: $title)
                    TextField("Description (optional)", text: $description, axis: .vertical)
                    if let error { Text(error).foregroundStyle(.red) }
                }
            }
            .navigationTitle("Wishlist")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                if savedMessage == nil {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Cancel", role: .cancel) {
                            controller?.extensionContext?.cancelRequest(withError: CocoaError(.userCancelled))
                        }
                    }
                }
                ToolbarItem(placement: .confirmationAction) {
                    if savedMessage != nil {
                        Button("Done") { controller?.extensionContext?.completeRequest(returningItems: nil) }
                    } else {
                        Button("Save", action: save)
                            .disabled(isLoading || lists.isEmpty || WishlistLink.parseURL(link) == nil)
                    }
                }
            }
        }
        .task {
            loadLists()
            if let shared = await controller?.sharedLink() {
                link = shared.url.absoluteString
                title = shared.title
            }
            isLoading = false
        }
        .task(id: storeToSync?.directory) {
            guard let storeToSync, WishlistCloud.canSync else { return }
            do {
                try await WishlistSync.run(store: storeToSync, remote: WishlistCloud())
                syncMessage = "Synced to iCloud."
            } catch let error as WishlistError {
                syncMessage = error.localizedDescription
            } catch {
                syncMessage = "Open Wishlist to retry iCloud sync."
            }
        }
    }

    private func loadLists() {
        do {
            lists = try WishlistStore.installed().library().activeLists
            if !lists.contains(where: { $0.id == listID }), let first = lists.first {
                listID = first.id
            }
            if lists.isEmpty { error = "Create or restore a list in Wishlist to save this link." }
        } catch {
            self.error = error.localizedDescription
        }
    }

    private func save() {
        do {
            let store = try WishlistStore.installed()
            guard let destination = lists.first(where: { $0.id == listID }) else { return }
            let added = try store.save(url: link, title: title, description: description, listID: listID)
            savedMessage = added ? "Saved to \(destination.destinationTitle)." : "Already in \(destination.destinationTitle)."
            if WishlistCloud.canSync {
                syncMessage = "Syncing with iCloud… You can tap Done."
                storeToSync = store
            }
        } catch {
            loadLists()
            self.error = error.localizedDescription
        }
    }
}
