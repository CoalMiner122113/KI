import SwiftUI
import WebKit

struct MarkdownReader: UIViewRepresentable {
    let markdown: String
    let onFailure: () -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.isOpaque = false
        webView.backgroundColor = .systemBackground
        if let reader = context.coordinator.reader {
            webView.loadFileURL(reader, allowingReadAccessTo: reader.deletingLastPathComponent())
        } else {
            Task { @MainActor in onFailure() }
        }
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        context.coordinator.parent = self
        context.coordinator.render(in: webView)
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate {
        var parent: MarkdownReader
        let reader = Bundle.main.url(forResource: "reader", withExtension: "html")
        private var loaded = false
        private var rendered: String?

        init(_ parent: MarkdownReader) { self.parent = parent }

        func render(in webView: WKWebView) {
            guard loaded, rendered != parent.markdown else { return }
            let markdown = parent.markdown
            rendered = markdown
            Task { [weak self] in
                do {
                    _ = try await webView.callAsyncJavaScript("await showSpec(markdown)",
                                                              arguments: ["markdown": markdown],
                                                              in: nil, contentWorld: .page)
                } catch {
                    if self?.rendered == markdown { self?.parent.onFailure() }
                }
            }
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            loaded = true
            rendered = nil
            render(in: webView)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: any Error) {
            parent.onFailure()
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: any Error) {
            parent.onFailure()
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            parent.onFailure()
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor @Sendable (WKNavigationActionPolicy) -> Void) {
            decisionHandler(action.request.url == reader && action.targetFrame?.isMainFrame == true ? .allow : .cancel)
        }
    }
}
