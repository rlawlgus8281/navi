package kr.kiro.navi;

import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.*;
import android.graphics.Bitmap;
import android.os.*;
import android.util.Base64;
import com.kakaomobility.knsdk.*;
import com.kakaomobility.knsdk.common.objects.*;
import com.kakaomobility.knsdk.common.util.*;
import com.kakaomobility.knsdk.guidance.knguidance.*;
import com.kakaomobility.knsdk.guidance.knguidance.common.KNLocation;
import com.kakaomobility.knsdk.guidance.knguidance.routeguide.KNGuide_Route;
import com.kakaomobility.knsdk.guidance.knguidance.routeguide.objects.*;
import com.kakaomobility.knsdk.guidance.knguidance.safetyguide.KNGuide_Safety;
import com.kakaomobility.knsdk.guidance.knguidance.safetyguide.objects.*;
import com.kakaomobility.knsdk.guidance.knguidance.voiceguide.KNGuide_Voice;
import com.kakaomobility.knsdk.trip.kntrip.KNTrip;
import com.kakaomobility.knsdk.trip.kntrip.knroute.KNRoute;
import java.io.ByteArrayOutputStream;
import java.security.MessageDigest;
import java.util.*;
import kotlin.Unit;
import org.json.*;

/** 카카오모빌리티 길안내 SDK에서 단속 위치와 교차로 그림만 받아 웹에 넘긴다. 화면과 음성은 쓰지 않고, 받은 것은 저장하지 않는다 */
final class KN implements KNGuidance_GuideStateDelegate, KNGuidance_LocationGuideDelegate, KNGuidance_RouteGuideDelegate, KNGuidance_SafetyGuideDelegate, KNGuidance_VoiceGuideDelegate {
    interface Out { void send(String json); }
    private final Activity a; private final Out out; private final Handler h = new Handler(Looper.getMainLooper()); private final SharedPreferences sp;
    private static boolean installed, ok, busy; private int turn; private static String okKey = "";
    private final List<Runnable> wait = new ArrayList<>(); private final Map<Integer, Object[]> trips = new LinkedHashMap<>(); private KNImageDirection img; private boolean on, simul; private int cur;

    KN(Activity a, Out out) { this.a = a; this.out = out; sp = a.getSharedPreferences("kn", 0); }

    void on(JSONObject o) {
        try {
            String k = o.optString("key").trim();
            switch (o.optString("a")) {
                case "info": if (ok || k.isEmpty()) st(ok, null, null, false); else init(k, null); break;
                case "init": if (o.optInt("re") == 1) sp.edit().putInt("try", 0).apply(); init(k, null); break;
                case "route": init(k, () -> route(o)); break;
                case "go": go(o.optInt("id"), o.optInt("sim") == 1); break;
                // 모의주행: 카카오 모의 안내를 갈림길 앞으로 건너뛰게 해 그림만 받는다
                case "jump": if (on && simul) { KNSimulGuidance s = KNSDK.INSTANCE.sharedSimulGuidance(); if (s != null) { s.jumpSimulWithRate((float) o.optDouble("r")); s.resumeSimul(); } } break;
                case "idle": if (on && simul) { KNSimulGuidance s = KNSDK.INSTANCE.sharedSimulGuidance(); if (s != null) s.pauseSimul(); } break;
                case "stop": halt(); break;
                case "self": out.send(new JSONObject().put("k", "self").put("v", self()).toString()); break;
            }
        } catch (Throwable e) { st(false, "APP", "앱 연결 오류 " + e.getClass().getSimpleName(), true); }
    }

    /* ---------- 켜기 ---------- */
    /** 카카오 안내대로 앱이 시작할 때 부른다. 여기서 두 번 이어 꺼지면 건너뛰어 앱은 열리게 한다 */
    static void install(android.app.Application p) {
        if (installed) return; SharedPreferences s = p.getSharedPreferences("kn", 0); int n = s.getInt("ins", 0); if (n >= 2) return;
        s.edit().putInt("ins", n + 1).commit(); try { KNSDK.INSTANCE.install(p, p.getFilesDir() + "/knsdk"); installed = true; } catch (Throwable e) { android.util.Log.w("Kiro", "카카오 SDK 준비 실패 " + e.getClass().getSimpleName()); } s.edit().putInt("ins", 0).apply();
    }
    public static final class Boot extends android.app.Application { @Override public void onCreate() { super.onCreate(); if (android.os.Build.VERSION.SDK_INT < 28 || getPackageName().equals(getProcessName())) install(this); } }
    private void st(boolean good, String code, String msg, boolean bad) {
        try { JSONObject j = new JSONObject().put("k", "st").put("ok", good ? 1 : 0).put("pkg", a.getPackageName()).put("hash", hash()); if (bad) j.put("bad", 1); if (code != null) j.put("code", code); if (msg != null) j.put("msg", msg); out.send(j.toString()); } catch (JSONException e) {}
    }
    private String hash() {
        try { PackageInfo p = Build.VERSION.SDK_INT >= 28 ? a.getPackageManager().getPackageInfo(a.getPackageName(), PackageManager.GET_SIGNING_CERTIFICATES) : a.getPackageManager().getPackageInfo(a.getPackageName(), PackageManager.GET_SIGNATURES);
            Signature[] s = Build.VERSION.SDK_INT >= 28 ? p.signingInfo.getApkContentsSigners() : p.signatures; return Base64.encodeToString(MessageDigest.getInstance("SHA-1").digest(s[0].toByteArray()), Base64.NO_WRAP); } catch (Exception e) { return ""; }
    }
    private void init(String key, Runnable then) {
        if (key.isEmpty()) return;
        if (ok && key.equals(okKey)) { if (then != null) then.run(); else st(true, null, null, false); return; }
        if (a.checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) { st(false, "", "위치 권한을 먼저 켜 주세요", false); return; }
        if (then != null) { wait.clear(); wait.add(then); } if (busy) return;
        // 켜다가 앱이 꺼진 일이 두 번 이어지면 쉬게 해서, 이 기능 때문에 앱을 못 여는 일을 막는다
        int n = sp.getInt("try", 0); if (n >= 2) { st(false, "", "카카오 기능을 켜다 앱이 꺼진 적이 있어 쉬고 있습니다. 키 저장을 누르면 다시 켭니다", true); return; }
        sp.edit().putInt("try", n + 1).commit(); busy = true;
        int tn = ++turn; h.postDelayed(() -> { if (busy && tn == turn) { busy = false; sp.edit().putInt("try", 0).apply(); st(false, "", "카카오 서버가 답하지 않습니다", false); } }, 90000); // 서버에 닿지 않으면 SDK가 오래 답하지 않는다
        install(a.getApplication());
        String ver = "1"; try { ver = a.getPackageManager().getPackageInfo(a.getPackageName(), 0).versionName; } catch (PackageManager.NameNotFoundException e) {}
        KNSDK.INSTANCE.initializeWithAppKey(key, ver, null, "kiro", KNLanguageType.KNLanguageType_KOREAN, err -> { h.post(() -> {
            busy = false; h.postDelayed(() -> sp.edit().putInt("try", 0).apply(), 5000);
            if (err != null) { ok = false; String c = err.getCode(); String m = "" + err.getMsg();
                // C103은 서버에 못 닿은 때에도 온다. 뒤에 이유가 붙어 있어야 서버가 거절한 것이다
                boolean no = "G401".equals(c) || "C103".equals(c) && m.contains(" - "), net = "C020".equals(c) || "C111".equals(c) || c.startsWith("G5") || "C103".equals(c) && !no;
                st(false, c, no ? "인증 실패. 키와 등록한 고유 이름·키 해시를 확인해 주세요" + (m.contains(" - ") ? " · " + m.substring(m.indexOf(" - ") + 3) : "") : net ? "카카오 서버에 연결하지 못했습니다" : m, !net); wait.clear(); return; }
            ok = true; okKey = key; st(true, null, null, false); List<Runnable> w = new ArrayList<>(wait); wait.clear(); for (Runnable r : w) r.run();
        }); return Unit.INSTANCE; });
    }

    /* ---------- 길과 단속 ---------- */
    /** 시험용: 좌표를 바꿨다가 되돌려 경도·위도 순서가 맞는지 본다 */
    static String self() { DoublePoint q = KNSDK.INSTANCE.convertWGS84ToKATEC(128.6811, 35.2279), w = KNSDK.INSTANCE.convertKATECToWGS84((int) Math.round(q.getX()), (int) Math.round(q.getY())); return q.getX() + "," + q.getY() + " → " + w.getX() + "," + w.getY(); }
    private static KNPOI poi(String n, JSONArray p) throws JSONException { DoublePoint q = KNSDK.INSTANCE.convertWGS84ToKATEC(p.getDouble(0), p.getDouble(1)); return new KNPOI(n, new IntPoint((int) Math.round(q.getX()), (int) Math.round(q.getY()))); }
    private void fail(int id, KNError e, String w) { try { out.send(new JSONObject().put("k", "rt").put("id", id).put("err", w + (e == null ? "" : " " + e.getCode() + " " + e.getMsg())).toString()); } catch (JSONException x) {} }
    private void route(JSONObject o) {
        int id = o.optInt("id");
        try {
            List<KNPOI> v = new ArrayList<>(); JSONArray q = o.optJSONArray("v"); for (int i = 0; q != null && i < q.length(); i++) v.add(poi("경유지", q.getJSONArray(i)));
            KNRoutePriority pr = new KNRoutePriority[]{KNRoutePriority.KNRoutePriority_Recommand, KNRoutePriority.KNRoutePriority_Time, KNRoutePriority.KNRoutePriority_Distance}[Math.max(0, Math.min(2, o.optInt("pri")))];
            int av = o.optInt("toll") == 1 ? KNRouteAvoidOption.KNRouteAvoidOption_Fare.getValue() : 0; boolean night = o.optInt("night") == 1;
            KNSDK.INSTANCE.makeTripWithStart(poi("출발", o.getJSONArray("s")), poi("도착", o.getJSONArray("g")), v, null, (e, t) -> { h.post(() -> {
                if (e != null || t == null) { fail(id, e, "여정"); return; }
                t.routeWithPriority(pr, av, (e2, rs) -> { h.post(() -> {
                    if (e2 != null || rs == null || rs.isEmpty()) { fail(id, e2, "경로"); return; }
                    trips.put(id, new Object[]{t, pr, av, night}); while (trips.size() > 4) trips.remove(trips.keySet().iterator().next());
                    KNRoute r = rs.get(0); new Thread(() -> { try { String s = new JSONObject().put("k", "rt").put("id", id).put("r", new JSONArray().put(pack(r))).toString(); h.post(() -> out.send(s)); } catch (Throwable x) { h.post(() -> fail(id, null, "읽기 " + x.getClass().getSimpleName())); } }).start();
                }); return Unit.INSTANCE; });
            }); return Unit.INSTANCE; });
        } catch (Throwable e) { fail(id, null, "요청 " + e.getClass().getSimpleName()); }
    }
    private static double r5(double v) { return Math.round(v * 1e6) / 1e6; }
    private static double[] wgs(KNLocation l) { DoublePoint p = KNSDK.INSTANCE.convertKATECToWGS84((int) Math.round(l.getPos().getX()), (int) Math.round(l.getPos().getY())); return new double[]{r5(p.getX()), r5(p.getY())}; }
    // 점마다 경도·위도 말고 다른 숫자도 섞여 온다. 이름과 우리나라 범위로 위도를 가린다
    private static boolean lat(String k) { k = k.toLowerCase(Locale.US); return k.equals("y") || k.contains("lat"); }
    static JSONObject pack(KNRoute r) throws JSONException {
        JSONArray pl = new JSONArray(), sf = new JSONArray(), zn = new JSONArray(); int T = r.getTotalDist(); String ks = "";
        for (Map<String, Number> m : r.routePolylineWGS84()) { double x = 0, y = 0; for (Map.Entry<String, Number> q : m.entrySet()) { if (q.getValue() == null) continue; double d = q.getValue().doubleValue(); if (x == 0 && d > 120 && d < 135) x = d; else if (d > 30 && d < 45 && (y == 0 || lat(q.getKey()))) y = d; } if (ks.isEmpty()) ks = String.join(",", m.keySet()); if (x > 0 && y > 0) pl.put(new JSONArray().put(r5(x)).put(r5(y))); }
        List<KNSafety> L = r.safetyList(); if (L != null) for (KNSafety s : L) { if (s.getLocation() == null) continue; double[] p = wgs(s.getLocation()); sf.put(new JSONArray().put(s.getCode().getValue()).put(s instanceof KNSafety_Camera ? ((KNSafety_Camera) s).getSpeedLimit() : 0).put(p[0]).put(p[1]).put(T - r.remainDistFromLocation(s.getLocation()))); }
        List<KNSafetyZone> Z = r.safetyZoneList(); if (Z != null) for (KNSafetyZone z : Z) { String n = z.getSafetyZoneType().name(); zn.put(new JSONArray().put(n.endsWith("SchoolZone") ? 0 : 1).put(T - r.remainDistFromLocation(z.getFromLocation())).put(T - r.remainDistFromLocation(z.getToLocation()))); }
        return new JSONObject().put("n", T).put("ks", ks).put("pl", pl).put("saf", sf).put("zn", zn);
    }

    /* ---------- 교차로 그림 ---------- */
    private void go(int id, boolean sim) {
        Object[] t = trips.get(id); KNGuidance g = !ok ? null : sim ? KNSDK.INSTANCE.sharedSimulGuidance() : KNSDK.INSTANCE.sharedGuidance(); if (t == null || g == null || cur == id && on) return;
        if (on) halt(); int n = sp.getInt("try", 0); sp.edit().putInt("try", n + 1).commit(); h.postDelayed(() -> sp.edit().putInt("try", 0).apply(), 8000);
        cur = id; on = true; simul = sim; g.setGuideStateDelegate(this); g.setLocationGuideDelegate(this); g.setRouteGuideDelegate(this); g.setSafetyGuideDelegate(this); g.setVoiceGuideDelegate(this);
        g.setGuideImgType((Boolean) t[3] ? KNGuideImgType.KNGuideImgType_NightLarge : KNGuideImgType.KNGuideImgType_DayLarge);
        if (g instanceof KNDriveGuidance) ((KNDriveGuidance) g).setUseAutoReroute(false); // 벗어나면 Kiro가 다시 찾아 알려 준다
        g.startWithTrip((KNTrip) t[0], (KNRoutePriority) t[1], (Integer) t[2]);
    }
    void halt() { if (!on) return; on = false; cur = 0; img = null; try { KNGuidance g = simul ? KNSDK.INSTANCE.sharedSimulGuidance() : KNSDK.INSTANCE.sharedGuidance(); if (g != null) g.stop(); if (simul) KNSDK.INSTANCE.removeSharedSimulGuidance(); } catch (Throwable e) {} }
    private static String jpg(Bitmap b) { ByteArrayOutputStream o = new ByteArrayOutputStream(); b.compress(b.hasAlpha() ? Bitmap.CompressFormat.PNG : Bitmap.CompressFormat.JPEG, 88, o); return "data:image/" + (b.hasAlpha() ? "png" : "jpeg") + ";base64," + Base64.encodeToString(o.toByteArray(), Base64.NO_WRAP); }
    @Override public void guidanceDidUpdateRouteGuide(KNGuidance g, KNGuide_Route r) { h.post(() -> {
        KNImageDirection d = r.getImgDirection(); Bitmap b = d == null ? null : d.getDirectionImg(); if (!on || d == img) return;
        try { if (b == null) { if (img != null) out.send("{\"k\":\"img\"}"); img = null; return; } img = d; double[] p = wgs(d.getLocation()); out.send(new JSONObject().put("k", "img").put("x", p[0]).put("y", p[1]).put("src", jpg(b)).toString()); } catch (Throwable e) {}
    }); }
    // 음성은 Kiro 것을 쓴다
    @Override public boolean shouldPlayVoiceGuide(KNGuidance g, KNGuide_Voice v, List<byte[]> n) { return false; }
    @Override public void willPlayVoiceGuide(KNGuidance g, KNGuide_Voice v) {} @Override public void didFinishPlayVoiceGuide(KNGuidance g, KNGuide_Voice v) {}
    @Override public void guidanceDidUpdateLocation(KNGuidance g, com.kakaomobility.knsdk.guidance.knguidance.locationguide.KNGuide_Location l) {}
    @Override public void guidanceDidUpdateSafetyGuide(KNGuidance g, KNGuide_Safety s) {} @Override public void guidanceDidUpdateAroundSafeties(KNGuidance g, List<? extends KNSafety> s) {}
    @Override public void guidanceGuideStarted(KNGuidance g) {} @Override public void guidanceCheckingRouteChange(KNGuidance g) {} @Override public void guidanceRouteUnchanged(KNGuidance g) {}
    @Override public void guidanceRouteUnchangedWithError(KNGuidance g, KNError e) {} @Override public void guidanceOutOfRoute(KNGuidance g) {}
    @Override public void guidanceRouteChanged(KNGuidance g, KNRoute a, KNLocation b, KNRoute c, KNLocation d, KNGuideRouteChangeReason r) {}
    @Override public void guidanceGuideEnded(KNGuidance g) {} @Override public void guidanceDidUpdateRoutes(KNGuidance g, List<KNRoute> r, KNMultiRouteInfo m) {} @Override public void guidanceDidUpdateIndoorRoute(KNGuidance g, KNRoute r) {}
}
