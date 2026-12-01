// 기업집중탐구 편집기 — macOS 앱 껍데기.
// 창 하나에 편집 화면(web/index.html)을 띄움. 편집 화면은 cfapp:// 주소로 앱 안 파일을 읽고,
// 원고 데이터 읽기·편집 저장·올리기 요청은 GitHub(ybkaudio/company-focus-media)로 주고받음.
// 빌드: macapp/build.sh (Xcode Command Line Tools의 swiftc 사용)
import Cocoa
import WebKit
import UniformTypeIdentifiers

final class AppFiles: NSObject, WKURLSchemeHandler {
    let root: URL
    init(root: URL) { self.root = root }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url else { return }
        var path = url.path
        if path.isEmpty || path == "/" { path = "/index.html" }
        let file = root.appendingPathComponent(String(path.dropFirst())).standardizedFileURL
        guard file.path.hasPrefix(root.standardizedFileURL.path), let data = try? Data(contentsOf: file) else {
            task.didFailWithError(NSError(domain: "cfapp", code: 404))
            return
        }
        let types = ["html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8",
                     "json": "application/json", "woff2": "font/woff2", "png": "image/png", "jpg": "image/jpeg", "svg": "image/svg+xml"]
        let mime = types[file.pathExtension.lowercased()] ?? "application/octet-stream"
        let resp = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1",
                                   headerFields: ["Content-Type": mime, "Content-Length": String(data.count), "Cache-Control": "no-cache"])!
        task.didReceive(resp)
        task.didReceive(data)
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}

// 클립보드·인터넷 사진을 편집 화면에 넘겨줌 (편집 화면은 cfapp:// 이라 다른 사이트 사진을 직접 못 받음)
enum Photos {
    static func mime(_ ext: String) -> String {
        switch ext.lowercased() { case "png": return "image/png"; case "jpg", "jpeg": return "image/jpeg"; default: return "" }
    }
    // PNG·JPEG는 그대로, 나머지(HEIC·TIFF·WebP 등)는 JPEG로 바꿈
    static func pack(_ data: Data, mime m: String) -> [String: Any]? {
        if m == "image/png" || m == "image/jpeg" { return ["b64": data.base64EncodedString(), "mime": m] }
        guard let img = NSImage(data: data), let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
              let jpg = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.92]) else { return nil }
        return ["b64": jpg.base64EncodedString(), "mime": "image/jpeg"]
    }
    static func fromClipboard() -> [String: Any]? {
        let pb = NSPasteboard.general
        // Finder에서 복사한 사진 파일
        if let urls = pb.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true,
                .urlReadingContentsConformToTypes: [UTType.image.identifier]]) as? [URL],
           let u = urls.first, let d = try? Data(contentsOf: u) {
            return pack(d, mime: mime(u.pathExtension))
        }
        // 브라우저 '이미지 복사'
        if let d = pb.data(forType: .png) { return pack(d, mime: "image/png") }
        if let d = pb.data(forType: NSPasteboard.PasteboardType("public.jpeg")) { return pack(d, mime: "image/jpeg") }
        if let d = pb.data(forType: .tiff) { return pack(d, mime: "image/tiff") }
        return nil
    }
    static func fetch(_ url: URL, done: @escaping ([String: Any]) -> Void) {
        var req = URLRequest(url: url, timeoutInterval: 30)
        req.setValue("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15", forHTTPHeaderField: "User-Agent")
        req.setValue("image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8", forHTTPHeaderField: "Accept")
        URLSession.shared.dataTask(with: req) { data, resp, err in
            var out: [String: Any] = ["error": err?.localizedDescription ?? "받지 못함"]
            if let data = data, let http = resp as? HTTPURLResponse, (200..<300).contains(http.statusCode),
               let packed = pack(data, mime: (http.mimeType ?? "").lowercased() == "image/jpg" ? "image/jpeg" : (http.mimeType ?? "").lowercased()) {
                out = packed
            }
            DispatchQueue.main.async { done(out) }
        }.resume()
    }
}

final class Native: NSObject, WKScriptMessageHandlerWithReply {
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage,
                               replyHandler: @escaping (Any?, String?) -> Void) {
        let body = message.body as? [String: Any] ?? [:]
        switch body["op"] as? String {
        case "clip":
            replyHandler(Photos.fromClipboard() ?? [:], nil)
        case "fetch":
            guard let s = body["url"] as? String, let u = URL(string: s), u.scheme == "https" || u.scheme == "http" else {
                replyHandler(["error": "주소가 이상함"], nil); return
            }
            Photos.fetch(u) { replyHandler($0, nil) }
        default:
            replyHandler(nil, "모르는 요청")
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!
    var web: WKWebView!

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu()
        let root = Bundle.main.resourceURL!.appendingPathComponent("web")
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .default()   // 편집 중인 글·GitHub 연결은 앱을 껐다 켜도 남음
        cfg.setURLSchemeHandler(AppFiles(root: root), forURLScheme: "cfapp")
        cfg.userContentController.addScriptMessageHandler(Native(), contentWorld: .page, name: "native")
        cfg.preferences.setValue(true, forKey: "developerExtrasEnabled")   // 오른쪽 클릭 → 요소 검사(문제 찾을 때)
        web = WKWebView(frame: .zero, configuration: cfg)
        web.uiDelegate = self
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1440, height: 900),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "기업집중탐구 편집기"
        window.minSize = NSSize(width: 1000, height: 640)
        window.contentView = web
        window.setFrameAutosaveName("CFEditorMain")
        if !window.setFrameUsingName("CFEditorMain") { window.center() }
        window.makeKeyAndOrderFront(nil)
        web.load(URLRequest(url: URL(string: "cfapp://app/index.html")!))
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    // <input type="file"> → 사진 고르기 창
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let p = NSOpenPanel()
        p.canChooseFiles = true
        p.canChooseDirectories = false
        p.allowsMultipleSelection = parameters.allowsMultipleSelection
        p.allowedContentTypes = [.jpeg, .png, .webP, .heic]
        p.begin { r in completionHandler(r == .OK ? p.urls : nil) }
    }

    // 바깥 링크(GitHub 토큰 만들기 등)는 기본 브라우저로
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let u = action.request.url, u.scheme == "https", action.navigationType == .linkActivated {
            NSWorkspace.shared.open(u)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = action.request.url { NSWorkspace.shared.open(u) }
        return nil
    }

    func buildMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem(); main.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "다시 불러오기", action: #selector(reload), keyEquivalent: "r")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "기업집중탐구 편집기 끝내기", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        // 편집 메뉴가 있어야 글 칸에서 ⌘C·⌘V·⌘Z가 됨
        let editItem = NSMenuItem(); main.addItem(editItem)
        let edit = NSMenu(title: "편집")
        edit.addItem(withTitle: "실행 취소", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "실행 복귀", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(NSMenuItem.separator())
        edit.addItem(withTitle: "오려두기", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "복사하기", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        let pasteItem = edit.addItem(withTitle: "붙여넣기", action: #selector(smartPaste(_:)), keyEquivalent: "v")
        pasteItem.target = self
        edit.addItem(withTitle: "모두 선택", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        let winItem = NSMenuItem(); main.addItem(winItem)
        let win = NSMenu(title: "윈도우")
        win.addItem(withTitle: "최소화", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        win.addItem(withTitle: "닫기", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        winItem.submenu = win
        NSApp.mainMenu = main
    }

    @objc func reload() { web.reload() }

    // ⌘V: 클립보드에 사진이 있고 글 칸이 아니면 지금 장의 사진으로, 아니면 보통 붙여넣기
    @objc func smartPaste(_ sender: Any?) {
        let plain = { _ = NSApp.sendAction(#selector(NSText.paste(_:)), to: nil, from: sender) }
        guard let img = Photos.fromClipboard(), let b64 = img["b64"] as? String, let mime = img["mime"] as? String else { return plain() }
        web.callAsyncJavaScript("return window.cfPasteImage ? window.cfPasteImage(b64, mime) : false",
                                arguments: ["b64": b64, "mime": mime], in: nil, in: .page) { result in
            if case .success(let v) = result, (v as? Bool) == true { return }
            plain()
        }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
