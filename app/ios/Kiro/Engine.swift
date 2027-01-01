import Foundation
import JavaScriptCore
import AVFoundation

/// 백그라운드 안내 엔진. 아이폰은 앱이 뒤로 가면 웹 화면을 멈추므로,
/// 웹에서 받은 같은 코드(navi.html)를 앱 안의 자바스크립트 엔진에서 화면 없이 돌린다.
final class Engine {
    let q = DispatchQueue(label: "kiro.engine", qos: .userInitiated)
    private var cx: JSContext?
    private var timers: [Int: DispatchSourceTimer] = [:]
    private var changed: [String: Any] = [:]
    private(set) var version = 0
    private let base: String
    private let net: URLSession
    /// 웹 코드가 앱에 부탁하는 일(소리, 끝남 등). 엔진 줄에서 부른다
    var onPost: (String) -> Void = { _ in }
    var log: (String) -> Void = { _ in }

    init(base: String, session: URLSession? = nil) {
        self.base = base
        let c = URLSessionConfiguration.default
        c.urlCache = URLCache(memoryCapacity: 8 << 20, diskCapacity: 80 << 20)
        c.timeoutIntervalForRequest = 15
        net = session ?? URLSession(configuration: c)
    }

    func load(bg: String, js: String, ls: [String: String], version v: Int) {
        q.async { self.close_(); self.boot(bg, js, ls, v) }
    }
    func close() { q.async { self.close_() } }
    private func close_() { timers.values.forEach { $0.cancel() }; timers = [:]; cx = nil; version = 0; changed = [:] }

    private func boot(_ bg: String, _ js: String, _ ls: [String: String], _ v: Int) {
        guard let c = JSContext() else { return }
        cx = c
        c.exceptionHandler = { [weak self] _, e in self?.log("JS \(e?.toString() ?? "") @\(e?.objectForKeyedSubscript("line")?.toString() ?? "")") }
        let n: @convention(block) (String, JSValue) -> Void = { [weak self] k, d in self?.native(k, d) }
        let post: @convention(block) (String) -> Void = { [weak self] m in self?.onPost(m) }
        let dec: @convention(block) (JSValue) -> JSValue? = { [weak self] b in self?.decode(b) }
        c.setObject(n, forKeyedSubscript: "__n" as NSString)
        c.setObject(post, forKeyedSubscript: "__post" as NSString)
        c.setObject(dec, forKeyedSubscript: "__dec" as NSString)
        c.setObject(base, forKeyedSubscript: "__base" as NSString)
        c.setObject(ls, forKeyedSubscript: "__ls" as NSString)
        c.evaluateScript("var KiroHost={p:'bg',v:'1',post:m=>__post(m)};")
        c.evaluateScript(bg); c.evaluateScript(js)
        if call("typeof KiroIn==='function'")?.toBool() == true { version = v } else { log("엔진 준비 실패"); close_() }
    }
    private func call(_ s: String) -> JSValue? { cx?.evaluateScript(s) }

    /// 웹에서 넘겨준 상태로 안내를 이어받는다
    func resume(_ pack: String) { q.async { self.changed = [:]; self.invoke("resume", json: pack); self.changed = [:] } }
    func loc(_ json: String) { q.async { self.invoke("loc", json: json) } }
    func send(_ k: String, _ json: String) { q.async { self.invoke(k, json: json) } }
    private func invoke(_ k: String, json: String) {
        guard let c = cx, let p = c.objectForKeyedSubscript("JSON")?.invokeMethod("parse", withArguments: [json]) else { return }
        _ = c.objectForKeyedSubscript("KiroIn")?.call(withArguments: [k, p])
    }
    /// 지금 상태를 글자로. 안내가 끝났으면 end
    func pack(_ done: @escaping (String?) -> Void) {
        q.async {
            guard let c = self.cx, let s = c.objectForKeyedSubscript("KiroIn")?.call(withArguments: ["pack", NSDictionary()]), s.isString,
                  var o = (try? JSONSerialization.jsonObject(with: Data(s.toString().utf8))) as? [String: Any] else { done(nil); return }
            if self.call("nav?1:0")?.toInt32() == 0 { o["end"] = 1 }
            o["ls"] = self.changed
            let d = try? JSONSerialization.data(withJSONObject: o); done(d.flatMap { String(data: $0, encoding: .utf8) })
        }
    }
    func idle() { q.async { _ = self.call("nav=null;void 0") } }
    func eval(_ s: String, _ done: @escaping (String) -> Void) { q.async { done(self.call(s)?.toString() ?? "") } }

    // MARK: 웹 코드가 쓰는 것들
    private func native(_ k: String, _ d: JSValue) {
        switch k {
        case "timer":
            let id = Int(d.objectForKeyedSubscript("id").toInt32()), ms = max(0, d.objectForKeyedSubscript("ms").toDouble()), r = d.objectForKeyedSubscript("r").toInt32() == 1
            let t = DispatchSource.makeTimerSource(queue: q); timers[id] = t
            let s = DispatchTimeInterval.microseconds(Int(min(ms, 86_400_000) * 1000))
            t.schedule(deadline: .now() + s, repeating: r ? s : .never, leeway: .milliseconds(5))
            t.setEventHandler { [weak self] in
                guard let self = self, let f = self.cx?.objectForKeyedSubscript("__timer") else { return }
                if !r { self.timers.removeValue(forKey: id)?.cancel() }
                _ = f.call(withArguments: [id])
            }
            t.resume()
        case "untimer": timers.removeValue(forKey: Int(d.objectForKeyedSubscript("id").toInt32()))?.cancel()
        case "ls":
            if let key = d.objectForKeyedSubscript("k").toString() { let v = d.objectForKeyedSubscript("v")!; changed[key] = v.isNull ? NSNull() : v.toString()! }
        case "fetch": fetch(d)
        default: break
        }
    }
    private func fetch(_ d: JSValue) {
        let id = d.objectForKeyedSubscript("id").toInt32()
        guard let u = URL(string: d.objectForKeyedSubscript("url").toString()), u.scheme == "https" || u.isFileURL else { fetched(id, 0, nil, "주소 오류"); return }
        var r = URLRequest(url: u); r.httpMethod = d.objectForKeyedSubscript("method").toString()
        for (k, v) in (d.objectForKeyedSubscript("headers").toDictionary() as? [String: Any]) ?? [:] { r.setValue("\(v)", forHTTPHeaderField: k) }
        let b = d.objectForKeyedSubscript("body")!; if b.isString { r.httpBody = b.toString().data(using: .utf8) }
        net.dataTask(with: r) { [weak self] data, res, err in
            self?.q.async { let s = (res as? HTTPURLResponse)?.statusCode ?? (data != nil ? 200 : 0); self?.fetched(id, s, data, err == nil ? nil : "연결하지 못함") }
        }.resume()
    }
    private func fetched(_ id: Int32, _ s: Int, _ data: Data?, _ err: String?) {
        guard let c = cx, let f = c.objectForKeyedSubscript("__fetched") else { return }
        let b: Any = data.flatMap { self.buffer($0, c) } ?? NSNull()
        _ = f.call(withArguments: [id, s, b, err ?? NSNull()])
    }
    private func buffer(_ d: Data, _ c: JSContext) -> JSValue? {
        let n = d.count, p = UnsafeMutableRawPointer.allocate(byteCount: max(1, n), alignment: 16)
        d.copyBytes(to: UnsafeMutableRawBufferPointer(start: p, count: n))
        guard let r = JSObjectMakeArrayBufferWithBytesNoCopy(c.jsGlobalContextRef, p, n, { b, _ in b?.deallocate() }, nil, nil) else { return nil }
        return JSValue(jsValueRef: r, in: c)
    }
    /// mp3 조각을 소리 값으로 푼다
    private func decode(_ b: JSValue) -> JSValue? {
        guard let c = cx, let g = c.jsGlobalContextRef, let o = JSValueToObject(g, b.jsValueRef, nil), let p = JSObjectGetArrayBufferBytesPtr(g, o, nil) else { return nil }
        let d = Data(bytes: p, count: JSObjectGetArrayBufferByteLength(g, o, nil))
        let u = FileManager.default.temporaryDirectory.appendingPathComponent("kiro-\(UUID().uuidString).mp3"); defer { try? FileManager.default.removeItem(at: u) }
        do {
            try d.write(to: u); let f = try AVAudioFile(forReading: u)
            guard let buf = AVAudioPCMBuffer(pcmFormat: f.processingFormat, frameCapacity: AVAudioFrameCount(f.length)) else { return nil }
            try f.read(into: buf); guard let ch = buf.floatChannelData else { return nil }
            let v = Data(bytes: ch[0], count: Int(buf.frameLength) * 4), r = JSValue(newObjectIn: c)!
            r.setObject(f.processingFormat.sampleRate, forKeyedSubscript: "s" as NSString); r.setObject(buffer(v, c), forKeyedSubscript: "d" as NSString); return r
        } catch { log("소리 풀기 실패"); return nil }
    }
}
