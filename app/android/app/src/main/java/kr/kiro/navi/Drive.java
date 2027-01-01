package kr.kiro.navi;

import android.app.*;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.*;

/** 안내 중에만 켜지는 서비스. 이것이 떠 있는 동안 화면을 꺼도 앱이 멈추지 않는다. 알림에는 다음 안내가 나온다 */
public class Drive extends Service {
    static final String CH = "drive", STOP = "kr.kiro.navi.STOP";
    private PowerManager.WakeLock wl;

    static Notification note(Context c, String text) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel(CH) == null) {
            NotificationChannel ch = new NotificationChannel(CH, "길 안내", NotificationManager.IMPORTANCE_LOW);
            ch.setShowBadge(false);
            nm.createNotificationChannel(ch);
        }
        PendingIntent open = PendingIntent.getActivity(c, 0, new Intent(c, Main.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getActivity(c, 1, new Intent(c, Main.class).setAction(STOP).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(c, CH).setSmallIcon(R.drawable.ic_nav).setContentTitle(text == null || text.isEmpty() ? "길 안내 중" : text).setContentText("Kiro가 안내하고 있습니다")
                .setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true).setCategory(Notification.CATEGORY_NAVIGATION).setVisibility(Notification.VISIBILITY_PUBLIC)
                .addAction(new Notification.Action.Builder(null, "안내 종료", stop).build()).build();
    }

    static void update(Context c, String text) { c.getSystemService(NotificationManager.class).notify(1, note(c, text)); }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        Notification n = note(this, null);
        try {
            if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION); else startForeground(1, n);
        } catch (RuntimeException e) { stopSelf(); return START_NOT_STICKY; }
        if (wl == null) { wl = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "kiro:drive"); wl.acquire(12 * 3600_000L); }
        return START_NOT_STICKY;
    }
    @Override public void onDestroy() { if (wl != null && wl.isHeld()) wl.release(); super.onDestroy(); }
    @Override public void onTaskRemoved(Intent i) { stopSelf(); }
    @Override public IBinder onBind(Intent i) { return null; }
}
