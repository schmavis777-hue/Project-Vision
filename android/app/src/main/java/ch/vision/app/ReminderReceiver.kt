package ch.vision.app

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject

/** Erinnerungen: auch wenn Vision geschlossen ist (AlarmManager + Benachrichtigung). */
class Reminders(private val ctx: Context) {
    private val prefs = ctx.getSharedPreferences("vision_reminders", Context.MODE_PRIVATE)

    private fun all(): JSONArray = JSONArray(prefs.getString("list", "[]"))
    private fun save(a: JSONArray) = prefs.edit().putString("list", a.toString()).apply()

    @Synchronized fun add(at: Long, text: String): JSONObject {
        val id = prefs.getInt("next", 1)
        prefs.edit().putInt("next", id + 1).apply()
        val r = JSONObject().put("id", id).put("at", at).put("text", text)
        save(all().put(r))
        schedule(ctx, id, at, text)
        return r
    }

    @Synchronized fun list(): JSONArray {
        val now = System.currentTimeMillis()
        val keep = JSONArray()
        val a = all()
        for (i in 0 until a.length()) { val r = a.getJSONObject(i); if (r.getLong("at") > now - 60_000) keep.put(r) }
        save(keep)
        return keep
    }

    @Synchronized fun cancel(id: Int): Boolean {
        val a = all()
        val keep = JSONArray()
        var found = false
        for (i in 0 until a.length()) { val r = a.getJSONObject(i); if (r.getInt("id") == id) found = true else keep.put(r) }
        save(keep)
        (ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager).cancel(pi(ctx, id, ""))
        return found
    }

    fun rescheduleAll() {
        val a = list()
        for (i in 0 until a.length()) { val r = a.getJSONObject(i); schedule(ctx, r.getInt("id"), r.getLong("at"), r.getString("text")) }
    }

    companion object {
        private const val CHANNEL = "reminders"

        private fun pi(ctx: Context, id: Int, text: String): PendingIntent {
            val i = Intent(ctx, ReminderReceiver::class.java).putExtra("id", id).putExtra("text", text)
            return PendingIntent.getBroadcast(ctx, 1000 + id, i, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }

        fun schedule(ctx: Context, id: Int, at: Long, text: String) {
            val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            val p = pi(ctx, id, text)
            val exact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms()
            if (exact) am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, p)
            else am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, p)
        }

        fun show(ctx: Context, title: String, text: String, nid: Int) {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (nm.getNotificationChannel(CHANNEL) == null) {
                nm.createNotificationChannel(NotificationChannel(CHANNEL, ctx.getString(R.string.reminders), NotificationManager.IMPORTANCE_HIGH))
            }
            val open = PendingIntent.getActivity(ctx, nid,
                Intent(ctx, MainActivity::class.java).putExtra("vision_text", text).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val n = android.app.Notification.Builder(ctx, CHANNEL)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(android.app.Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true)
                .setContentIntent(open)
                .setCategory(android.app.Notification.CATEGORY_REMINDER)
                .build()
            try { nm.notify(nid, n) } catch (_: SecurityException) {}
        }
    }
}

class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getIntExtra("id", 0)
        val text = intent.getStringExtra("text") ?: return
        Reminders.show(context, "⏰ Vision", text, 2000 + id)
        Reminders(context).cancel(id)
        MainActivity.current?.bridge?.emit("reminder", JSONObject().put("id", id).put("text", text))
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) Reminders(context).rescheduleAll()
    }
}
