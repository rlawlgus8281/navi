import UIKit
import WebKit
import CoreLocation

let ORIGIN = "https://rlawlgus8281.github.io", HOME = URL(string: ORIGIN + "/navi/navi.html")!

@main final class App: UIResponder, UIApplicationDelegate {
    var window: UIWindow?; let vc = Main()
    func application(_ a: UIApplication, didFinishLaunchingWithOptions o: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        window = UIWindow(frame: UIScreen.main.bounds); window!.rootViewController = vc; window!.makeKeyAndVisible(); return true }
    func application(_ a: UIApplication, open u: URL, options: [UIApplication.OpenURLOptionsKey: Any] = [:]) -> Bool { vc.link(u) }
    func applicationWillResignActive(_ a: UIApplication) { vc.snap() }
    func applicationDidEnterBackground(_ a: UIApplication) { vc.toBack() }
    func applicationWillEnterForeground(_ a: UIApplication) { vc.toFront() }
}

/// 웹 Kiro(navi.html)를 그대로 띄우고, 위치·소리·백그라운드만 앱이 맡는다
final class Main: UIViewController, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, CLLocationManagerDelegate {
    private var w: WKWebView!; private let lm = CLLocationManager(), sound = Sound(), engine = Engine(base: ORIGIN + "/navi/"), kn = KNBridge()
    private var ready = false, geo = false, nav = false, back = false, engineOn = false, dead = false, failed = false
    private var last: CLLocation?, lastPack: String?, pendGo: String?, pendResume: String?, tick: Timer?
    override var prefersHomeIndicatorAutoHidden: Bool { nav }

    override func viewDidLoad() {
        super.viewDidLoad(); view.backgroundColor = UIColor(red: 0.08, green: 0.125, blue: 0.106, alpha: 1)
        let c = WKWebViewConfiguration(); c.allowsInlineMediaPlayback = true; c.mediaTypesRequiringUserActionForPlayback = []
        let v = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        c.userContentController.add(self, name: "kiro")
        c.userContentController.addUserScript(WKUserScript(source: "if(location.origin==='\(ORIGIN)')window.KiroHost={p:'ios',v:'\(v)',post:m=>webkit.messageHandlers.kiro.postMessage(m)}", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        w = WKWebView(frame: view.bounds, configuration: c); w.autoresizingMask = [.flexibleWidth, .flexibleHeight]; w.isOpaque = false; w.backgroundColor = view.backgroundColor
        w.scrollView.contentInsetAdjustmentBehavior = .never; w.scrollView.bounces = false; w.navigationDelegate = self; w.uiDelegate = self; w.allowsLinkPreview = false
        view.addSubview(w)
        lm.delegate = self; lm.desiredAccuracy = kCLLocationAccuracyBestForNavigation; lm.activityType = .automotiveNavigation; lm.pausesLocationUpdatesAutomatically = false; lm.distanceFilter = kCLDistanceFilterNone
        sound.ended = { [weak self] i in self?.reply("ended", "{\"id\":\(i)}") }
        sound.ttsDone = { [weak self] i, ok in self?.reply("tts", "{\"id\":\(i),\"ok\":\(ok ? 1 : 0)}") }
        engine.onPost = { [weak self] m in DispatchQueue.main.async { self?.fromEngine(m) } }
        engine.log = { NSLog("Kiro 엔진 %@", $0) }
        kn.out = { [weak self] j in self?.reply("kn", j) }
        w.load(URLRequest(url: HOME))
    }

    // MARK: 웹과 주고받기
    private func toWeb(_ k: String, _ j: String) { if ready { w.evaluateJavaScript("window.KiroIn&&KiroIn('\(k)',\(j));0") } }
    /// 소리가 끝났다는 소식은 지금 안내를 맡은 쪽에 보낸다
    private func reply(_ k: String, _ j: String) { engineOn ? engine.send(k, j) : toWeb(k, j) }
    private func quote(_ s: String) -> String { String(data: try! JSONSerialization.data(withJSONObject: s, options: .fragmentsAllowed), encoding: .utf8)! }

    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) {
        guard m.frameInfo.isMainFrame, "https://" + m.frameInfo.securityOrigin.host == ORIGIN, let s = m.body as? String, let o = parse(s) else { return }
        switch o["t"] as? String ?? "" {
        case "ready": ready = true; dead = false
            #if DEBUG
            test()
            #endif
            if let p = pendResume { pendResume = nil; toWeb("resume", p) }
            if let l = last { loc(l) }; if let g = pendGo { pendGo = nil; toWeb("go", g) }
        case "geo": geo = true; if lm.authorizationStatus == .notDetermined { lm.requestWhenInUseAuthorization() } else { startLoc() }
        case "awake": UIApplication.shared.isIdleTimerDisabled = o["on"] as? Bool ?? false
        case "kn": kn.on(o)
        case "nav": setNav((o["on"] as? Int ?? 0) == 1)
        case "code":
            guard let bg = o["bg"] as? String, let js = o["js"] as? String, let v = o["v"] as? Int, engine.version != v else { return }
            w.evaluateJavaScript("KiroIn('pack',{})") { r, _ in
                let ls = (r as? String).flatMap { self.parse($0) }?["ls"] as? [String: String] ?? [:]; self.lastPack = r as? String; self.engine.load(bg: bg, js: js, ls: ls, version: v) }
        // 아래는 웹만 고쳐서 나중에 쓸 수 있게 열어 둔 통로
        case "vib": UINotificationFeedbackGenerator().notificationOccurred(.warning)
        case "bright": if let v = o["v"] as? Double, v >= 0 { UIScreen.main.brightness = CGFloat(min(1, max(0.02, v))) }
        case "share": let a = UIActivityViewController(activityItems: [o["text"] as? String ?? ""], applicationActivities: nil); a.popoverPresentationController?.sourceView = view; present(a, animated: true)
        case "open": if let u = URL(string: o["url"] as? String ?? "") { UIApplication.shared.open(u) }
        default: audio(o)
        }
    }
    private func parse(_ s: String) -> [String: Any]? { (try? JSONSerialization.jsonObject(with: Data(s.utf8))) as? [String: Any] }
    private func audio(_ o: [String: Any]) {
        let id = o["id"] as? Int ?? 0, duck = o["duck"] as? Bool ?? true
        switch o["t"] as? String ?? "" {
        case "play": if let d = o["d"] as? String { sound.play(id, d, duck) }
        case "cut": sound.cut(id)
        case "tts": sound.say(id, o["text"] as? String ?? "", (o["vol"] as? NSNumber)?.floatValue ?? 1, duck)
        case "ttscut": sound.cutTts()
        default: break
        }
    }
    private func fromEngine(_ m: String) {
        guard engineOn, let o = parse(m) else { return }
        if o["t"] as? String == "kn" { kn.on(o); return }
        if o["t"] as? String == "end" { nav = false; kn.halt(); stopLoc(); return }   // 뒤에서 도착해 안내가 끝남
        audio(o)
    }

    #if DEBUG
    /// 가상 아이폰 시험: 준비되면 시험 코드를 돌리고 3초마다 상태를 적는다
    private var tested = false, nloc = 0, lerr = ""
    private func test() {
        guard !tested, let p = ProcessInfo.processInfo.environment["KIRO_TEST"], let js = try? String(contentsOfFile: p, encoding: .utf8) else { return }; tested = true
        w.evaluateJavaScript(js) { r, e in print("시험 시작", r ?? "", e ?? "") }
        // 가상 아이폰은 첫 위치만 보내고 멈출 때가 있어, 길을 따라 1초마다 직접 넣는다
        let way = (try? String(contentsOfFile: "/tmp/way", encoding: .utf8))?.split(separator: " ").map { $0.split(separator: ",").compactMap { Double($0) } } ?? []; var i = 0
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
            guard i + 1 < way.count else { return }; let a = way[i], b = way[i + 1]; i += 1
            let dy = (b[0] - a[0]) * 111_000, dx = (b[1] - a[1]) * 91_000, h = (atan2(dx, dy) * 180 / .pi + 360).truncatingRemainder(dividingBy: 360)
            self.locationManager(self.lm, didUpdateLocations: [CLLocation(coordinate: CLLocationCoordinate2D(latitude: a[0], longitude: a[1]), altitude: 20, horizontalAccuracy: 6, verticalAccuracy: 6, course: h, speed: hypot(dx, dy), timestamp: Date())])
        }
        Timer.scheduledTimer(withTimeInterval: 3, repeats: true) { _ in
            let q = "(typeof nav!=='undefined'&&nav?Math.round(nav.al)+'m ':'안내 없음 ')+sndLog+' 오류'+errN+' '+errLog+(window.KNL?' 카카오 '+JSON.stringify(KNL):'')"
            self.engine.eval(q) { a in print("상태 뒤=\(self.back) 엔진=\(self.engineOn) v\(self.engine.version) 엔진쪽[\(a)] 소리 \(self.sound.count) 위치 \(self.nloc) 권한 \(self.lm.authorizationStatus.rawValue) geo \(self.geo) \(self.lerr)"); fflush(stdout) }
            if !self.back { self.w.evaluateJavaScript(q) { r, _ in print("   웹쪽[\(r ?? "")]"); fflush(stdout) } }
        }
    }
    #endif

    // MARK: 앞뒤로 오갈 때
    private func setNav(_ on: Bool) {
        nav = on; if geo { lm.allowsBackgroundLocationUpdates = on; lm.showsBackgroundLocationIndicator = on }; setNeedsUpdateOfHomeIndicatorAutoHidden()
        tick?.invalidate(); tick = nil; if !on { engine.close(); kn.halt(); lastPack = nil; return }
        // 화면이 갑자기 꺼져 상태를 못 받을 때를 위해 10초마다 받아 둔다
        tick = Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { [weak self] _ in self?.snap() }
    }
    /// 뒤로 가기 직전(아직 웹이 도는 동안) 상태를 받아 둔다
    func snap() { guard nav, !back, ready else { return }; w.evaluateJavaScript("KiroIn('pack',{})") { r, _ in if let p = r as? String { self.lastPack = p } } }
    func toBack() {
        back = true; guard nav, engine.version > 0 else { if !nav { stopLoc() }; return }
        var bt = UIBackgroundTaskIdentifier.invalid; bt = UIApplication.shared.beginBackgroundTask { UIApplication.shared.endBackgroundTask(bt); bt = .invalid }
        var went = false
        let go: (String?) -> Void = { p in
            guard !went, self.back else { return }; went = true; guard let p = p ?? self.lastPack else { return }
            self.engineOn = true; self.engine.resume(p); if let l = self.last { self.loc(l) }
            if bt != .invalid { UIApplication.shared.endBackgroundTask(bt); bt = .invalid }
        }
        w.evaluateJavaScript("KiroIn('pack',{})") { r, _ in go(r as? String) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { go(nil) }
    }
    func toFront() {
        back = false; if geo { startLoc() }
        guard engineOn else { if dead { reload() }; return }
        engine.pack { p in DispatchQueue.main.async {
            self.engineOn = false; self.engine.idle()
            guard let p = p else { if self.dead { self.reload() }; return }
            if self.dead { self.pendResume = p; self.reload() } else { self.toWeb("resume", p); if let l = self.last { self.loc(l) } }
        } }
    }
    private func reload() { ready = false; dead = false; w.load(URLRequest(url: HOME)) }
    func webViewWebContentProcessDidTerminate(_ v: WKWebView) { ready = false; dead = true; if !back { if nav { pendResume = lastPack }; reload() } }

    // MARK: 위치
    private func startLoc() {
        switch lm.authorizationStatus {
        case .authorizedAlways, .authorizedWhenInUse: lm.startUpdatingLocation(); if lm.accuracyAuthorization == .reducedAccuracy { toWeb("geoerr", "{\"m\":\"아이폰 설정 → Kiro → 위치에서 '정확한 위치'를 켜 주세요\"}") }
        case .denied, .restricted: toWeb("geoerr", "{\"m\":\"위치 권한이 꺼져 있습니다. 아이폰 설정 → Kiro → 위치에서 켜 주세요\"}")
        default: break
        }
    }
    private func stopLoc() { lm.stopUpdatingLocation(); lm.allowsBackgroundLocationUpdates = false }
    func locationManagerDidChangeAuthorization(_ m: CLLocationManager) { if geo { startLoc() } }
    func locationManager(_ m: CLLocationManager, didFailWithError e: Error) {
        #if DEBUG
        lerr = "\(e)"
        #endif
        if (e as? CLError)?.code != .locationUnknown { toWeb("geoerr", "{\"m\":\"위치를 찾지 못했습니다\"}") } }
    func locationManager(_ m: CLLocationManager, didUpdateLocations l: [CLLocation]) { 
        #if DEBUG
        nloc += l.count; lerr = l.last.map { "\($0.horizontalAccuracy) \($0.speed)" } ?? ""
        #endif
        for x in l where x.horizontalAccuracy >= 0 { last = x; loc(x) } }
    private func loc(_ l: CLLocation) {
        let j = String(format: "{\"la\":%.7f,\"lo\":%.7f,\"ac\":%.1f,\"v\":%.2f,\"h\":%.1f,\"t\":%.0f}", locale: Locale(identifier: "en_US_POSIX"), l.coordinate.latitude, l.coordinate.longitude, l.horizontalAccuracy, l.speed, l.course, l.timestamp.timeIntervalSince1970 * 1000)
        if engineOn { engine.loc(j) } else if !back { toWeb("loc", j) }
    }

    // MARK: 주소 열기
    func link(_ u: URL) -> Bool {
        guard u.scheme == "kiro", let c = URLComponents(url: u, resolvingAgainstBaseURL: false) else { return false }
        var o: [String: String] = [:]; for q in c.queryItems ?? [] where ["to", "x", "y", "name"].contains(q.name) { o[q.name] = q.value }
        guard let d = try? JSONSerialization.data(withJSONObject: o), let s = String(data: d, encoding: .utf8) else { return false }
        if ready { toWeb("go", s) } else { pendGo = s }; return true
    }
    func webView(_ v: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler d: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let u = a.request.url else { d(.cancel); return }
        if u.scheme == "about" || u.scheme == "blob" || u.scheme == "data" || (a.targetFrame != nil && a.targetFrame?.isMainFrame == false && u.scheme == "https") || u.absoluteString.hasPrefix(ORIGIN + "/navi/") { d(.allow); return }
        d(.cancel); UIApplication.shared.open(u)
    }
    func webView(_ v: WKWebView, createWebViewWith c: WKWebViewConfiguration, for a: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? { if let u = a.request.url { UIApplication.shared.open(u) }; return nil }
    func webView(_ v: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) {
        if (e as NSError).code == NSURLErrorCancelled { return }
        v.loadHTMLString("<meta name=viewport content='width=device-width'><body style='background:#14201b;color:#fff;font:18px -apple-system;display:grid;place-items:center;height:90vh;text-align:center'><div><p>인터넷에 연결되지 않아<br>Kiro를 열지 못했습니다</p><a href='\(HOME)' style='display:inline-block;padding:14px 28px;border-radius:12px;background:#2563eb;color:#fff;text-decoration:none'>다시 열기</a></div>", baseURL: nil)
    }
    func webView(_ v: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler d: @escaping () -> Void) { ask(m, false) { _ in d() } }
    func webView(_ v: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler d: @escaping (Bool) -> Void) { ask(m, true, d) }
    private func ask(_ m: String, _ two: Bool, _ d: @escaping (Bool) -> Void) {
        guard presentedViewController == nil else { d(false); return }
        let a = UIAlertController(title: nil, message: m, preferredStyle: .alert); if two { a.addAction(UIAlertAction(title: "취소", style: .cancel) { _ in d(false) }) }
        a.addAction(UIAlertAction(title: "확인", style: .default) { _ in d(true) }); present(a, animated: true)
    }
}
