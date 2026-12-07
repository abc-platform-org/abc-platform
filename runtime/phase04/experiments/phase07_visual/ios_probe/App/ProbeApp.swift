import CryptoKit
import Network
import SwiftUI
import WebKit

@main
struct ProbeApp: App {
    var body: some Scene { WindowGroup { ProbeScreen() } }
}

/// One preview at a time. Unknown network status is not offline evidence.
@MainActor
final class ProbeSession: ObservableObject {
    @Published private(set) var offline = false
    @Published private(set) var web: WKWebView?
    @Published private(set) var status = "«حالت پرواز» را روشن کنید و وای‌فای را خاموش نگه دارید."

    private let monitor = NWPathMonitor()
    private let navigation = LockedNavigation()
    @Published private var foreground = false
    @Published private(set) var revealed = false
    private var running: Task<Void, Never>?
    private var epoch = UUID()

    init() {
        monitor.pathUpdateHandler = { [weak self] path in
            let disconnected = path.status == .unsatisfied
            Task { @MainActor [weak self] in self?.setOffline(disconnected) }
        }
        monitor.start(queue: DispatchQueue(label: "abc.offline.observer"))
    }

    deinit { monitor.cancel() }

    var ready: Bool { offline && foreground && monitor.currentPath.status == .unsatisfied }

    func setForeground(_ active: Bool) {
        foreground = active
        if !active { clear(message: "با خروج از صفحه، پیش‌نمایش پاک شد.") }
    }

    private func setOffline(_ value: Bool) {
        offline = value
        if !value { clear(message: "شبکه در دسترس است. پیش‌نمایش قفل شد.") }
        else if web == nil { status = "آفلاین است. یکی از دو نمونهٔ ساختگی را انتخاب کنید." }
    }

    func clear(message: String = "پیش‌نمایش پاک شد.") {
        epoch = UUID()
        running?.cancel()
        running = nil
        let previous = web
        web = nil
        revealed = false
        // Drop the non-persistent view even if the JS cleanup cannot run.
        previous?.isHidden = true
        previous?.evaluateJavaScript("window.abcClear?.()", completionHandler: nil)
        previous?.stopLoading()
        status = message
    }

    func run(_ sample: Sample, copper: Bool) {
        guard ready else { return }
        clear(message: "در حال آزمون روی همین دستگاه…")
        let ticket = epoch
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        let view = WKWebView(frame: .zero, configuration: config)
        view.navigationDelegate = navigation
        view.allowsLinkPreview = false
        web = view
        running = Task { [weak self] in
            guard let self else { return }
            do {
                let result = try await runPage(view, sample: sample, copper: copper, ticket: ticket)
                guard ready, epoch == ticket, !Task.isCancelled else { return }
                if result == "LOCAL_SYNTHETIC_PREVIEW" && sample != .negative {
                    revealed = true
                    status = "پیش‌نمایش ساختگی آماده است. پیکسل‌های قفل‌شده و بیرون از محدوده تغییر نکردند."
                } else if result == "NOT_APPROVED_SYNTHETIC_FIXTURE" && sample == .negative {
                    clear(message: "آزمون کنترل موفق بود: نمونهٔ دستکاری‌شده رد شد و پیش‌نمایشی نساخت.")
                } else {
                    clear(message: "آزمون موفق نبود؛ هیچ پیش‌نمایشی باز نماند.")
                }
            } catch {
                if epoch == ticket { clear(message: "آزمون کامل نشد؛ پیش‌نمایش بسته شد.") }
            }
        }
    }

    private func bundlePath(_ name: String, ext: String) throws -> URL {
        guard let url = Bundle.main.url(forResource: name, withExtension: ext, subdirectory: "ProbeAssets")
        else { throw CocoaError(.fileNoSuchFile) }
        return url
    }

    private func runPage(_ view: WKWebView, sample: Sample, copper: Bool, ticket: UUID) async throws -> String {
        let html = try String(contentsOf: bundlePath("probe", ext: "html"), encoding: .utf8)
        // In-memory HTML only. The navigation delegate permits its first blank main-frame load.
        navigation.bootstrap(view)
        view.loadHTMLString(html, baseURL: nil)
        for _ in 0..<100 {
            try Task.checkCancellation()
            guard ready, ticket == epoch else { throw CancellationError() }
            if (try? await view.evaluateJavaScript("typeof window.abcRun === 'function'")) as? Bool == true {
                var data = try Data(contentsOf: bundlePath("ABC-synthetic", ext: sample.suffix))
                defer { data.resetBytes(in: 0..<data.count) }
                if sample == .negative { data[data.count - 1] ^= 1 }
                let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
                let output = try await view.callAsyncJavaScript(
                    "return await window.abcRun(encoded, mime, digest, variant);",
                    arguments: ["encoded": data.base64EncodedString(), "mime": sample.mime,
                                "digest": digest, "variant": copper ? "COPPER" : "ASH"],
                    in: nil, contentWorld: .page
                )
                return output as? String ?? "UNKNOWN_RESULT"
            }
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        return "BOOT_TIMEOUT"
    }
}

enum Sample: Equatable { case png, jpeg, negative
    var suffix: String { self == .jpeg ? "jpg" : "png" }
    var mime: String { self == .jpeg ? "image/jpeg" : "image/png" }
}

@MainActor
private final class LockedNavigation: NSObject, WKNavigationDelegate {
    private weak var allowedView: WKWebView?

    func bootstrap(_ webView: WKWebView) { allowedView = webView }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        // Some OS versions represent the initial HTML navigation as about:blank.
        guard webView === allowedView, action.targetFrame?.isMainFrame == true,
              action.request.url?.absoluteString == "about:blank" else { return .cancel }
        allowedView = nil
        return .allow
    }
}

private struct ProbeWeb: UIViewRepresentable {
    let view: WKWebView
    func makeUIView(context: Context) -> WKWebView { view }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}

private struct ProbeScreen: View {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var probe = ProbeSession()
    @State private var copper = true

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                Text("آزمایشگاه رنگ مو").font(.largeTitle.bold()).accessibilityAddTraits(.isHeader)
                Text("نسخهٔ مهندسی خصوصی. این آزمایش فقط با نمونه‌های ساختگیِ داخل بسته کار می‌کند.")
                Text(probe.status).font(.callout).padding().frame(maxWidth: .infinity, alignment: .leading)
                    .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 12))
                Picker("پالت رنگ", selection: $copper) {
                    Text("مسی").tag(true)
                    Text("خاکستری").tag(false)
                }.pickerStyle(.segmented).onChange(of: copper) { _, _ in probe.clear() }
                Group {
                    Button("اجرای نمونهٔ ساختگی PNG") { probe.run(.png, copper: copper) }
                    Button("اجرای نمونهٔ ساختگی JPEG") { probe.run(.jpeg, copper: copper) }
                    Button("کنترل منفی: نمونهٔ دستکاری‌شده") { probe.run(.negative, copper: copper) }
                }.buttonStyle(.borderedProminent).controlSize(.large).disabled(!probe.ready)
                if let view = probe.web {
                    ProbeWeb(view: view).frame(height: 280).clipShape(RoundedRectangle(cornerRadius: 16))
                        .id(ObjectIdentifier(view))
                        .overlay { if !probe.revealed { Color(uiColor: .systemBackground) } }
                        .accessibilityHidden(!probe.revealed)
                        .accessibilityLabel("پیش‌نمایش موقت روی دستگاه")
                    Button("پاک‌کردن پیش‌نمایش") { probe.clear() }.buttonStyle(.bordered)
                }
                Text(verbatim: "ABC-L07-IOS-DEVICE-0.1.0").font(.footnote.monospaced())
                    .environment(\.layoutDirection, .leftToRight)
            }.padding(24)
        }
        .environment(\.layoutDirection, .rightToLeft)
        .onChange(of: scenePhase, initial: true) { _, phase in probe.setForeground(phase == .active) }
    }
}
