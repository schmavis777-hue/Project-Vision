package ch.vision.app

import android.app.Notification
import android.app.RemoteInput
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import org.json.JSONArray
import org.json.JSONObject

/**
 * „Lies meine Benachrichtigungen“ und „Antworte Lea, dass ich unterwegs bin“.
 * Liest nur, wenn du fragst. Nichts wird gespeichert. Login-Codes werden nie vorgelesen,
 * Bank-, Bezahl- und Passwort-Apps bleiben aussen vor. Antworten nur nach deinem Ja.
 */
class NoticeService : NotificationListenerService() {
    override fun onListenerConnected() { instance = this }
    override fun onListenerDisconnected() { if (instance === this) instance = null }
    override fun onDestroy() { if (instance === this) instance = null; super.onDestroy() }

    companion object {
        @Volatile private var instance: NoticeService? = null

        fun enabled(ctx: Context): Boolean {
            val flat = Settings.Secure.getString(ctx.contentResolver, "enabled_notification_listeners") ?: return false
            val me = ComponentName(ctx, NoticeService::class.java).flattenToString()
            return flat.split(":").any { it == me }
        }

        fun access(ctx: Context, open: Boolean): JSONObject {
            val on = enabled(ctx)
            if (!on && open) {
                val i = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                try { (MainActivity.current ?: ctx).startActivity(i) } catch (_: Exception) {}
            }
            return JSONObject().put("enabled", on).put("connected", instance != null)
        }

        private val SKIP_PKG = Regex(
            "bank|banking|pay|wallet|twint|revolut|paypal|postfinance|raiffeisen|ubs|credit|sparkasse|n26|klarna|" +
                "1password|bitwarden|lastpass|keepass|dashlane|authenticator|authy|otp|passwor|vault|crypto|binance|coinbase",
            RegexOption.IGNORE_CASE)
        private val CODE_HINT = Regex("code|otp|verif|bestätig|passcode|einmal|one.time|2fa|login|anmeld|pin", RegexOption.IGNORE_CASE)
        private val DIGITS = Regex("\\b\\d{4,8}\\b")

        private fun clean(text: String): String =
            if (CODE_HINT.containsMatchIn(text) && DIGITS.containsMatchIn(text)) DIGITS.replace(text, "••••") else text

        private fun replyAction(n: Notification): Notification.Action? =
            n.actions?.firstOrNull { a -> a.remoteInputs?.any { it.allowFreeFormInput } == true }

        private fun label(ctx: Context, pkg: String): String = try {
            val pm = ctx.packageManager
            pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString()
        } catch (_: Exception) { pkg }

        private fun visible(ctx: Context): List<StatusBarNotification> {
            val svc = instance ?: return emptyList()
            return try {
                svc.activeNotifications.orEmpty().filter { sbn ->
                    val n = sbn.notification
                    sbn.packageName != ctx.packageName &&
                        (n.flags and Notification.FLAG_GROUP_SUMMARY) == 0 &&
                        !sbn.isOngoing &&
                        !SKIP_PKG.containsMatchIn(sbn.packageName) &&
                        !SKIP_PKG.containsMatchIn(label(ctx, sbn.packageName))
                }.sortedByDescending { it.postTime }
            } catch (_: Exception) { emptyList() }
        }

        fun list(ctx: Context, app: String, from: String): JSONObject {
            if (!enabled(ctx)) return JSONObject().put("enabled", false).put("items", JSONArray())
            val out = JSONArray()
            for (sbn in visible(ctx)) {
                val n = sbn.notification
                val ex: Bundle = n.extras
                val title = ex.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
                    ?: ex.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: ""
                val text = (ex.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: ex.getCharSequence(Notification.EXTRA_TEXT))?.toString() ?: ""
                val appName = label(ctx, sbn.packageName)
                if (app.isNotEmpty() && !Phone.norm(appName).contains(Phone.norm(app))) continue
                if (from.isNotEmpty() && !Phone.norm(title).contains(Phone.norm(from))) continue
                if (title.isEmpty() && text.isEmpty()) continue
                out.put(JSONObject()
                    .put("key", sbn.key).put("app", appName).put("pkg", sbn.packageName)
                    .put("title", clean(title)).put("text", clean(text).take(600))
                    .put("time", sbn.postTime).put("canReply", replyAction(n) != null))
                if (out.length() >= 20) break
            }
            return JSONObject().put("enabled", true).put("connected", instance != null).put("items", out)
        }

        /** Antwortet über den eigenen Antworten-Knopf der Nachricht. Nur nach deinem Ja (prüft die Seite). */
        fun reply(ctx: Context, key: String, text: String): Boolean {
            val sbn = visible(ctx).firstOrNull { it.key == key } ?: return false
            val action = replyAction(sbn.notification) ?: return false
            val inputs = action.remoteInputs ?: return false
            val intent = Intent()
            val results = Bundle()
            for (ri in inputs) results.putCharSequence(ri.resultKey, text)
            RemoteInput.addResultsToIntent(inputs, intent, results)
            return try { action.actionIntent.send(ctx, 0, intent); true } catch (_: Exception) { false }
        }
    }
}
