import Foundation
// 맥에서 진짜 엔진을 돌려 본다: EngineTest 웹폴더 시험자료.json
let A = CommandLine.arguments, dir = URL(fileURLWithPath: A[1]), job = try! JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: A[2]))) as! [String: Any]
let html = try! String(contentsOf: dir.appendingPathComponent("navi.html"), encoding: .utf8), bg = try! String(contentsOf: dir.appendingPathComponent("app-bg.js"), encoding: .utf8)
let js = html.components(separatedBy: "<script>").map { $0.components(separatedBy: "</script>")[0] }.first { $0.contains("const VER=") }!
let e = Engine(base: "https://rlawlgus8281.github.io/navi/"); var plays = 0, secs = 0.0, tts = 0, other: [String: Int] = [:]
e.log = { print("LOG", $0) }
e.onPost = { m in
    let o = try! JSONSerialization.jsonObject(with: Data(m.utf8)) as! [String: Any], t = o["t"] as! String
    if t == "play" { let d = Data(base64Encoded: o["d"] as! String)!, s = Double(d.count - 44) / 48000; if s > 0.6 { plays += 1; secs += s }; let id = o["id"] as! Int; DispatchQueue.main.asyncAfter(deadline: .now() + s / 20) { e.send("ended", "{\"id\":\(id)}") } }
    else if t == "tts" { tts += 1; print("TTS", o["text"] ?? "") } else { other[t, default: 0] += 1 }
}
let t0 = Date(); e.load(bg: bg, js: js, ls: job["ls"] as! [String: String], version: 1)
func wait(_ s: Double) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
func ev(_ s: String) -> String { let g = DispatchSemaphore(value: 0); var r = ""; e.eval(s) { r = $0; g.signal() }; g.wait(); return r }
print("준비", e.version); print("부팅(초)", Date().timeIntervalSince(t0), ev("VER"))
// 시험에서는 시계를 20배로 돌린다
_ = ev("{const D=Date.now.bind(Date),b=D();Date.now=()=>b+(D()-b)*20}0")
_ = ev("globalThis.SAID=[];{const s0=say;say=(t,...a)=>{SAID.push(t);return s0(t,...a)}}0")
for _ in 0..<60 { if (Int(ev("AIX.size")) ?? 0) >= 1459 { break }; wait(0.5) }
print("음성 조각", ev("AIX.size"), ev("aiErr"))
let st = String(data: try! JSONSerialization.data(withJSONObject: ["s": job["s"]!]), encoding: .utf8)!
e.resume(st); _ = ev("sayEnd=0;lastSay=0;fix.t=Date.now();nav.ft=0;vHist=[];0"); print("이어받음", ev("nav?Math.round(nav.al)+'/'+Math.round(nav.rt.len):'없음'"))
let P = job["pts"] as! [[String: Any]]; let t1 = Date(); var mx = 0.0
for p in P { let j = String(data: try! JSONSerialization.data(withJSONObject: p), encoding: .utf8)!, a = Date(); e.loc(j); _ = ev("0"); mx = max(mx, Date().timeIntervalSince(a)); wait(max(0.001, 0.05 - Date().timeIntervalSince(a))) }
print("위치", P.count, "최대 처리(ms)", Int(mx * 1000), "걸린 초", Int(Date().timeIntervalSince(t1))); print("남은 m", ev("nav?Math.round(nav.rt.len-nav.al):'끝'"), "오류", ev("errN+' '+errLog"))
let said = (try! JSONSerialization.jsonObject(with: Data(ev("JSON.stringify(SAID)").utf8))) as! [String], want = job["say"] as! [String]
print("웹이 한 말", want.count, "엔진이 한 말", said.count, "소리", plays, "총 초", Int(secs), "기기음성", tts, other)
for s in said { print("  ", s) }
let g = DispatchSemaphore(value: 0); e.pack { p in print("돌려줄 상태", p?.count ?? -1); g.signal() }; g.wait()
if plays < want.count / 2 || tts > 0 || said.count < want.count / 2 { print("실패"); exit(1) }; print("통과")
