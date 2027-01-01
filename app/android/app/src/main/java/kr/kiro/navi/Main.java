package kr.kiro.navi;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.location.*;
import android.net.Uri;
import android.os.*;
import android.util.Rational;
import android.view.*;
import android.webkit.*;
import androidx.webkit.*;
import java.util.*;
import org.json.JSONObject;

/** 웹 Kiro(navi.html)를 그대로 띄우고, 위치·소리·백그라운드만 앱이 맡는다 */
public class Main extends Activity {
    static final String ORIGIN = "https://rlawlgus8281.github.io", URL = ORIGIN + "/navi/navi.html";
    private WebView w; private Sound sound; private KN kn; private LocationManager lm; private boolean nav, sim, geo, ready, pipOn; private Location last; private JSONObject pendGo; private boolean failed; private String lastPack, pendResume; private final Handler h = new Handler(Looper.getMainLooper());
    /** 안내 중에는 5초마다 상태를 받아 둔다. 웹 화면이 꺼지면 이것으로 이어 간다 */
    private final Runnable snap = new Runnable() { public void run() { if (!nav || sim) return; if (ready) w.evaluateJavascript("window.KiroIn&&nav?KiroIn('pack',{}):null", r -> { if (r != null && r.length() > 100) lastPack = r; }); h.postDelayed(this, 5000); } };

    /** 안내 중에는 화면이 꺼져도 웹이 계속 돌도록, 가려졌다는 신호를 웹에 넘기지 않는다 */
    static class Web extends WebView { boolean keep; Web(Context c) { super(c); }
        @Override protected void onWindowVisibilityChanged(int v) { super.onWindowVisibilityChanged(keep ? View.VISIBLE : v); } }

    private final LocationListener ll = new LocationListener() {
        public void onLocationChanged(Location l) { onLoc(l); }
        public void onProviderEnabled(String p) {} public void onProviderDisabled(String p) { if (LocationManager.GPS_PROVIDER.equals(p)) geoErr("휴대폰의 위치가 꺼져 있습니다"); }
        public void onStatusChanged(String p, int s, Bundle b) {}
    };

    /** 안내가 없을 때 닫으면 앱을 완전히 끈다. 뒤에 남아 있으면 덮어 설치할 때 오래 걸린다. 설정이 저장될 틈을 6초 준다 */
    private static final Handler H = new Handler(Looper.getMainLooper()); private static final Runnable OFFK = () -> android.os.Process.killProcess(android.os.Process.myPid());
    @Override protected void onCreate(Bundle s) {
        super.onCreate(s); H.removeCallbacks(OFFK);
        sound = new Sound(this, new Sound.Cb() {
            public void ended(int id) { in("ended", "{\"id\":" + id + "}"); }
            public void tts(int id, boolean ok) { in("tts", "{\"id\":" + id + ",\"ok\":" + (ok ? 1 : 0) + "}"); }
        });
        kn = new KN(this, j -> in("kn", j)); lm = getSystemService(LocationManager.class); take(getIntent()); open();
    }
    /** 웹 화면을 만든다. 메모리가 모자라 웹 화면만 꺼졌을 때도 다시 부른다 */
    private void open() {
        ready = false; Web v = new Web(this); v.keep = nav; w = v; w.setBackgroundColor(Color.BLACK); setContentView(w);
        if ((getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0) WebView.setWebContentsDebuggingEnabled(true); // 시험용으로 만든 앱에서만
        WebSettings t = w.getSettings(); t.setJavaScriptEnabled(true); t.setDomStorageEnabled(true); t.setMediaPlaybackRequiresUserGesture(false); t.setTextZoom(100); t.setAllowFileAccess(false); t.setAllowContentAccess(false); t.setGeolocationEnabled(false);
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER) || !WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)) {
            new AlertDialog.Builder(this).setMessage("휴대폰의 'Android System WebView'가 오래되었습니다. Play 스토어에서 업데이트한 뒤 다시 열어 주세요.").setPositiveButton("확인", (d, i) -> finish()).show(); return; }
        Set<String> only = Collections.singleton(ORIGIN);
        WebViewCompat.addWebMessageListener(w, "KiroPort", only, (view, msg, origin, main, reply) -> { if (main) onMsg(msg.getData()); });
        String ver = "?"; try { ver = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (PackageManager.NameNotFoundException e) {}
        WebViewCompat.addDocumentStartJavaScript(w, "if(window===top)window.KiroHost={p:'android',v:'" + ver + "',post:m=>KiroPort.postMessage(m)}", only);
        w.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView x, WebResourceRequest r) { Uri u = r.getUrl(); if (!r.isForMainFrame() && (("" + u.getScheme()).startsWith("http") || "about".equals(u.getScheme()) || "blob".equals(u.getScheme()) || "data".equals(u.getScheme()))) return false; return outside(u); }
            @Override public void onReceivedError(WebView x, WebResourceRequest r, WebResourceError e) { if (r.isForMainFrame()) { failed = true; x.loadDataWithBaseURL(null, OFF, "text/html", "utf-8", null); } }
            @Override public boolean onRenderProcessGone(WebView x, RenderProcessGoneDetail d) {
                android.util.Log.w("Kiro", "웹 화면이 꺼져 다시 엽니다"); if (nav && !sim) pendResume = lastPack; if (x == w) { ((ViewGroup) x.getParent()).removeView(x); x.destroy(); open(); } return true; }
        });
        w.setWebChromeClient(new WebChromeClient());
        w.loadUrl(URL);
    }
    private static final String OFF = "<meta name=viewport content='width=device-width'><body style='background:#14201b;color:#fff;font:18px sans-serif;display:grid;place-items:center;height:90vh;text-align:center'><div><p>인터넷에 연결되지 않아<br>Kiro를 열지 못했습니다</p><a href='" + URL + "' style='display:inline-block;padding:14px 28px;border-radius:12px;background:#2563eb;color:#fff;text-decoration:none'>다시 열기</a></div>";

    /** Kiro 주소가 아니면 앱 밖에서 연다. 카카오내비·지도 앱 주소도 여기로 온다 */
    private boolean outside(Uri u) {
        if (u.toString().startsWith(ORIGIN + "/navi/")) { failed = false; return false; }
        try {
            Intent i = "intent".equals(u.getScheme()) ? Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME) : new Intent(Intent.ACTION_VIEW, u);
            i.setComponent(null); i.setSelector(null); i.addCategory(Intent.CATEGORY_BROWSABLE); startActivity(i);
        } catch (Exception e) { android.widget.Toast.makeText(this, "열 수 있는 앱이 없습니다", android.widget.Toast.LENGTH_SHORT).show(); }
        return true;
    }
    private void in(String k, String json) { if (ready) w.evaluateJavascript("window.KiroIn&&KiroIn('" + k + "'," + json + ")", null); }

    private void onMsg(String m) {
        try {
            JSONObject o = new JSONObject(m);
            switch (o.optString("t")) {
                case "ready": ready = true; if (pendResume != null) { in("resume", "JSON.parse(" + pendResume + ")"); pendResume = null; } if (last != null) onLoc(last); if (pendGo != null) { in("go", pendGo.toString()); pendGo = null; } break;
                case "geo": geo = true; askGeo(); break;
                case "play": sound.play(o.getInt("id"), o.getString("d"), o.optBoolean("duck", true)); break;
                case "cut": sound.cut(o.getInt("id")); break;
                case "tts": sound.say(o.getInt("id"), o.getString("text"), (float) o.optDouble("vol", 1), o.optBoolean("duck", true)); break;
                case "ttscut": sound.cutTts(); break;
                case "awake": if (o.optBoolean("on")) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); break;
                case "nav": sim = o.optBoolean("sim"); if (o.optInt("on") == 1 || sim) startNav(); else stopNav(); break;
                case "kn": kn.on(o); break;
                case "note": if (nav) Drive.update(this, o.optString("s")); break;
                // 아래는 웹만 고쳐서 나중에 쓸 수 있게 열어 둔 통로
                case "vib": getSystemService(Vibrator.class).vibrate(VibrationEffect.createOneShot(Math.max(1, Math.min(3000, o.optInt("ms", 80))), VibrationEffect.DEFAULT_AMPLITUDE)); break;
                case "bright": { WindowManager.LayoutParams p = getWindow().getAttributes(); double b = o.optDouble("v", -1); p.screenBrightness = b < 0 ? -1f : (float) Math.max(.02, Math.min(1, b)); getWindow().setAttributes(p); break; }
                case "share": startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, o.optString("text")), null)); break;
                case "open": outside(Uri.parse(o.optString("url"))); break;
            }
        } catch (Exception e) { android.util.Log.w("Kiro", "메시지 처리 실패: " + e.getClass().getSimpleName()); }
    }

    private void startNav() { nav = true; ((Web) w).keep = true; try { startForegroundService(new Intent(this, Drive.class)); } catch (RuntimeException e) {} pipParams(); h.removeCallbacks(snap); h.postDelayed(snap, 2000); }
    private void stopNav() { nav = false; lastPack = null; kn.halt(); h.removeCallbacks(snap); ((Web) w).keep = false; stopService(new Intent(this, Drive.class)); pipParams(); if (!front) stopLoc(); }

    /* ---------- 위치 ---------- */
    private boolean front;
    private void askGeo() {
        List<String> q = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) { q.add(Manifest.permission.ACCESS_FINE_LOCATION); q.add(Manifest.permission.ACCESS_COARSE_LOCATION); }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED && !getPreferences(0).getBoolean("n", false)) { q.add(Manifest.permission.POST_NOTIFICATIONS); getPreferences(0).edit().putBoolean("n", true).apply(); }
        if (!q.isEmpty()) requestPermissions(q.toArray(new String[0]), 1); startLoc();
    }
    @Override public void onRequestPermissionsResult(int c, String[] p, int[] r) { startLoc(); }
    private void startLoc() {
        if (!geo) return;
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) { geoErr("위치 권한이 꺼져 있습니다. 휴대폰 설정에서 '정확한 위치'를 켜 주세요"); return; }
        try { lm.removeUpdates(ll);
            if (!lm.isProviderEnabled(LocationManager.GPS_PROVIDER)) geoErr("휴대폰의 위치가 꺼져 있습니다");
            lm.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000, 0, ll);
            if (lm.getAllProviders().contains(LocationManager.NETWORK_PROVIDER)) lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 3000, 0, ll);
        } catch (SecurityException | IllegalArgumentException e) { geoErr("위치를 쓸 수 없습니다"); }
    }
    private void stopLoc() { lm.removeUpdates(ll); }
    private void geoErr(String m) { in("geoerr", "{\"m\":" + JSONObject.quote(m) + "}"); }
    private void onLoc(Location l) {
        boolean g = LocationManager.GPS_PROVIDER.equals(l.getProvider());
        // 위성 위치가 잘 들어오는 동안에는 기지국·와이파이 위치를 쓰지 않는다
        if (!g && last != null && LocationManager.GPS_PROVIDER.equals(last.getProvider()) && l.getElapsedRealtimeNanos() - last.getElapsedRealtimeNanos() < (nav ? 60e9 : 15e9)) return;
        last = l;
        in("loc", String.format(Locale.US, "{\"la\":%.7f,\"lo\":%.7f,\"ac\":%.1f,\"v\":%.2f,\"h\":%.1f,\"t\":%d}", l.getLatitude(), l.getLongitude(), l.hasAccuracy() ? l.getAccuracy() : 50, l.hasSpeed() ? l.getSpeed() : -1, l.hasBearing() ? l.getBearing() : -1, l.getTime()));
    }

    /* ---------- 화면 ---------- */
    @Override protected void onStart() { super.onStart(); front = true; w.onResume(); if (geo) startLoc(); }
    @Override protected void onStop() { super.onStop(); front = false; if (!nav) { stopLoc(); w.onPause(); } }
    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); take(i); }
    private void take(Intent i) {
        if (i == null) return;
        if (Drive.STOP.equals(i.getAction())) { if (ready) w.evaluateJavascript("nav&&stop()", null); stopNav(); i.setAction(null); return; }
        Uri u = i.getData(); if (u == null || !"kiro".equals(u.getScheme())) return; i.setData(null);
        try { JSONObject o = new JSONObject(); for (String k : new String[]{"to", "x", "y", "name"}) { String v = u.getQueryParameter(k); if (v != null) o.put(k, v); } if (ready) in("go", o.toString()); else pendGo = o; } catch (Exception e) {}
    }
    @Override public void onBackPressed() {
        if (!ready || failed) { super.onBackPressed(); return; }
        w.evaluateJavascript("window.KiroIn?KiroIn('back',{}):false", r -> { if ("true".equals(r)) return; if (nav) moveTaskToBack(true); else finishAndRemoveTask(); });
    }
    private void pipParams() {
        if (!getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) return;
        PictureInPictureParams.Builder b = new PictureInPictureParams.Builder().setAspectRatio(new Rational(16, 10));
        if (Build.VERSION.SDK_INT >= 31) b.setAutoEnterEnabled(nav); try { setPictureInPictureParams(b.build()); } catch (RuntimeException e) {}
    }
    @Override protected void onUserLeaveHint() {
        super.onUserLeaveHint();
        if (nav && Build.VERSION.SDK_INT < 31 && getPackageManager().hasSystemFeature(PackageManager.FEATURE_PICTURE_IN_PICTURE)) try { enterPictureInPictureMode(new PictureInPictureParams.Builder().setAspectRatio(new Rational(16, 10)).build()); } catch (RuntimeException e) {}
    }
    @Override public void onPictureInPictureModeChanged(boolean on, android.content.res.Configuration c) { super.onPictureInPictureModeChanged(on, c); pipOn = on; in("pip", "{\"on\":" + (on ? 1 : 0) + "}"); }
    @Override protected void onDestroy() { stopLoc(); kn.halt(); h.removeCallbacks(snap); if (isFinishing()) stopService(new Intent(this, Drive.class)); if (sound != null) sound.close(); if (w != null) { ((ViewGroup) w.getParent()).removeView(w); w.destroy(); } super.onDestroy(); if (isFinishing()) { H.removeCallbacks(OFFK); H.postDelayed(OFFK, 6000); } }
}
