package kr.kiro.navi;

import android.content.Context;
import android.media.*;
import android.os.*;
import android.speech.tts.*;
import android.util.Base64;
import java.util.*;

/** 안내 소리. 말하는 동안만 음악을 줄이거나 멈추고, 끝나면 돌려준다 */
class Sound {
    interface Cb { void ended(int id); void tts(int id, boolean ok); }
    private final AudioManager am; private final Cb cb; private final Handler h = new Handler(Looper.getMainLooper());
    private final Map<Integer, MediaPlayer> on = new HashMap<>();
    private final AudioAttributes attr = new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build();
    private AudioFocusRequest focus; private boolean focusDuck; private TextToSpeech tts; private int ttsId = 0, ttsState = 0; // 0 준비 중, 1 됨, 2 안 됨
    private final Runnable release = () -> { if (on.isEmpty() && ttsId == 0 && focus != null) { amf().abandonAudioFocusRequest(focus); focus = null; } };

    Sound(Context c, Cb cb) {
        am = c.getSystemService(AudioManager.class); this.cb = cb;
        tts = new TextToSpeech(c, s -> {
            if (s != TextToSpeech.SUCCESS) { ttsState = 2; return; }
            int r = tts.setLanguage(Locale.KOREAN); ttsState = r == TextToSpeech.LANG_MISSING_DATA || r == TextToSpeech.LANG_NOT_SUPPORTED ? 2 : 1; tts.setAudioAttributes(attr);
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                public void onStart(String u) {}
                public void onDone(String u) { h.post(() -> endTts(Integer.parseInt(u), true)); }
                public void onError(String u) { h.post(() -> endTts(Integer.parseInt(u), false)); }
            });
        });
    }
    private AudioManager amf() { return am; }
    private void take(boolean duck) {
        h.removeCallbacks(release);
        if (focus != null && focusDuck == duck) return;
        AudioFocusRequest old = focus; focusDuck = duck;
        focus = new AudioFocusRequest.Builder(duck ? AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK : AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(attr).setOnAudioFocusChangeListener(x -> {}, h).build();
        am.requestAudioFocus(focus); if (old != null) am.abandonAudioFocusRequest(old);
    }
    private void give() { h.removeCallbacks(release); h.postDelayed(release, 500); }

    void play(int id, String b64, boolean duck) {
        cut(id);
        final byte[] b = Base64.decode(b64, Base64.DEFAULT); take(duck);
        MediaPlayer p = new MediaPlayer(); on.put(id, p);
        try {
            p.setAudioAttributes(attr);
            p.setDataSource(new MediaDataSource() {
                public int readAt(long pos, byte[] o, int off, int n) { if (pos >= b.length) return -1; n = (int) Math.min(n, b.length - pos); System.arraycopy(b, (int) pos, o, off, n); return n; }
                public long getSize() { return b.length; }
                public void close() {}
            });
            p.setOnCompletionListener(x -> done(id, p)); p.setOnErrorListener((x, a, c) -> { done(id, p); return true; });
            p.setOnPreparedListener(MediaPlayer::start); p.prepareAsync();
        } catch (Exception e) { done(id, p); }
    }
    private void done(int id, MediaPlayer p) { if (on.get(id) != p) return; on.remove(id); p.release(); give(); cb.ended(id); }
    void cut(int id) { MediaPlayer p = on.remove(id); if (p != null) { try { p.stop(); } catch (IllegalStateException e) {} p.release(); give(); } }

    void say(int id, String text, float vol, boolean duck) {
        if (ttsState != 1) { cb.tts(id, false); return; }
        take(duck); ttsId = id; Bundle o = new Bundle(); o.putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, vol);
        if (tts.speak(text, TextToSpeech.QUEUE_FLUSH, o, String.valueOf(id)) != TextToSpeech.SUCCESS) endTts(id, false);
    }
    private void endTts(int id, boolean ok) { if (ttsId != id) return; ttsId = 0; give(); cb.tts(id, ok); }
    void cutTts() { if (ttsId != 0) { ttsId = 0; tts.stop(); give(); } }
    void close() { for (MediaPlayer p : on.values()) p.release(); on.clear(); ttsId = 0; release.run(); if (tts != null) tts.shutdown(); }
}
