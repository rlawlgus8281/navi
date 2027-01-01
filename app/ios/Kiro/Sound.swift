import AVFoundation

/// 안내 소리. 말하는 동안만 음악을 줄이거나 멈추고, 끝나면 돌려준다. 무음 모드에서도 들린다
final class Sound: NSObject, AVAudioPlayerDelegate, AVSpeechSynthesizerDelegate {
    var ended: (Int) -> Void = { _ in }, ttsDone: (Int, Bool) -> Void = { _, _ in }
    private(set) var count = 0
    private var on: [Int: AVAudioPlayer] = [:], syn = AVSpeechSynthesizer(), ttsId = 0, off: DispatchWorkItem?, mode: Bool?, active = false
    override init() { super.init(); syn.delegate = self }

    private func take(_ duck: Bool) {
        off?.cancel(); off = nil; let s = AVAudioSession.sharedInstance()
        if mode != duck { try? s.setCategory(.playback, mode: .voicePrompt, options: duck ? [.duckOthers, .interruptSpokenAudioAndMixWithOthers] : []); mode = duck }
        if !active { do { try s.setActive(true); active = true } catch { try? s.setCategory(.playback, options: [.mixWithOthers]); mode = nil; active = (try? s.setActive(true)) != nil } }
    }
    private func give() {
        off?.cancel(); let w = DispatchWorkItem { [weak self] in
            guard let self = self, self.on.isEmpty, self.ttsId == 0 else { return }
            self.active = false; try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation) }
        off = w; DispatchQueue.main.asyncAfter(deadline: .now() + 0.5, execute: w)
    }
    func play(_ id: Int, _ b64: String, _ duck: Bool) {
        cut(id); take(duck)
        guard let d = Data(base64Encoded: b64, options: .ignoreUnknownCharacters), let p = try? AVAudioPlayer(data: d) else { give(); ended(id); return }
        on[id] = p; count += 1; p.delegate = self; if !p.play() { done(p) }
    }
    private func done(_ p: AVAudioPlayer) { guard let id = on.first(where: { $0.value === p })?.key else { return }; on[id] = nil; give(); ended(id) }
    func cut(_ id: Int) { if let p = on.removeValue(forKey: id) { p.delegate = nil; p.stop(); give() } }
    func audioPlayerDidFinishPlaying(_ p: AVAudioPlayer, successfully: Bool) { DispatchQueue.main.async { self.done(p) } }
    func audioPlayerDecodeErrorDidOccur(_ p: AVAudioPlayer, error: Error?) { DispatchQueue.main.async { self.done(p) } }

    func say(_ id: Int, _ text: String, _ vol: Float, _ duck: Bool) {
        cutTts(); guard let v = AVSpeechSynthesisVoice.speechVoices().filter({ $0.language == "ko-KR" }).max(by: { $0.quality.rawValue < $1.quality.rawValue }) else { ttsDone(id, false); return }
        take(duck); ttsId = id; let u = AVSpeechUtterance(string: text); u.voice = v; u.volume = vol; syn.speak(u)
    }
    func cutTts() { if ttsId != 0 { ttsId = 0; syn.stopSpeaking(at: .immediate); give() } }
    func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) { DispatchQueue.main.async { let i = self.ttsId; guard i != 0, !self.syn.isSpeaking else { return }; self.ttsId = 0; self.give(); self.ttsDone(i, true) } }
}
