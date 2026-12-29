package ch.vision.app

import android.Manifest
import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.webkit.JavascriptInterface
import android.webkit.WebView
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Verbindung Seite ↔ Android. Die Seite ruft `VisionNative.call(id, methode, argsJson)` auf;
 * das Ergebnis kommt als `__vn.done(id, ok, daten)` zurück, Ereignisse als `__vn.event(name, daten)`.
 */
class Bridge(private val act: MainActivity, private val web: WebView) {

    private val pool = Executors.newCachedThreadPool()
    val ctx: Context get() = act.applicationContext
    val activity: MainActivity get() = act

    val keys by lazy { Keys(ctx) }
    val net by lazy { Net(this) }
    val voice by lazy { Voice(this) }
    val phone by lazy { Phone(this) }
    val reminders by lazy { Reminders(ctx) }
    val gemma by lazy { Gemma(this) }
    val updater by lazy { Updater(this) }

    /** Marker: Ergebnis kommt später (über resolve/reject). */
    object Later

    @JavascriptInterface
    fun call(id: String, method: String, args: String) {
        pool.execute {
            try {
                val a = if (args.isBlank()) JSONObject() else JSONObject(args)
                val r = dispatch(id, method, a)
                if (r !== Later) resolve(id, r)
            } catch (e: Throwable) {
                reject(id, e.message ?: e.javaClass.simpleName)
            }
        }
    }

    @JavascriptInterface
    fun platform(): String = "android"

    private fun dispatch(id: String, m: String, a: JSONObject): Any? = when (m) {
        // ---------------------------------------------------------------- App
        "info" -> JSONObject()
            .put("version", BuildConfig.VERSION_NAME).put("code", BuildConfig.VERSION_CODE)
            .put("sdk", Build.VERSION.SDK_INT).put("brand", Build.BRAND).put("model", Build.MODEL)
            .put("ramGb", ram()).put("lang", java.util.Locale.getDefault().toLanguageTag())
        "toast" -> { act.runOnUiThread { Toast.makeText(ctx, a.optString("text"), Toast.LENGTH_SHORT).show() }; true }
        "vibrate" -> { vibrate(a.optLong("ms", 40)); true }
        "keepAwake" -> { act.keepAwake(a.optBoolean("on")); true }
        "openUrl" -> { act.openUri(android.net.Uri.parse(a.getString("url"))); true }
        "permission" -> {
            val perms = when (a.optString("name")) {
                "mic" -> listOf(Manifest.permission.RECORD_AUDIO)
                "camera" -> listOf(Manifest.permission.CAMERA)
                "notify" -> if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()
                else -> emptyList()
            }
            act.ensurePermissions(perms) { ok -> resolve(id, ok) }
            Later
        }
        "notify" -> { Reminders.show(ctx, a.optString("title", "Vision"), a.optString("text"), a.optInt("nid", 7)); true }

        // ---------------------------------------------------------------- Schlüssel (verschlüsselt)
        "keyGet" -> keys.get(a.getString("name"))
        "keySet" -> { keys.set(a.getString("name"), a.optString("value")); true }
        "keyDel" -> { keys.del(a.getString("name")); true }
        "keyNames" -> JSONArray(keys.names())

        // ---------------------------------------------------------------- Netz
        "http" -> { net.request(id, a); Later }
        "httpAbort" -> { net.abort(a.getString("rid")); true }

        // ---------------------------------------------------------------- Stimme
        "listen" -> { act.ensurePermissions(listOf(Manifest.permission.RECORD_AUDIO)) { ok ->
            if (ok) voice.listen(a) else emit("stt", JSONObject().put("type", "error").put("error", "no-permission"))
        }; true }
        "listenStop" -> { voice.stopListening(); true }
        "speak" -> { voice.speak(a); true }
        "speakStop" -> { voice.stopSpeaking(); true }
        "voices" -> voice.voices(a.optString("lang"))
        "sttAvailable" -> voice.sttAvailable()

        // ---------------------------------------------------------------- Handy
        "apps" -> phone.apps()
        "openApp" -> phone.openApp(a.getString("name"))
        "alarm" -> phone.alarm(a)
        "timer" -> phone.timer(a.getInt("seconds"), a.optString("label"))
        "torch" -> phone.torch(a.getBoolean("on"))
        "volume" -> phone.volume(a)
        "media" -> phone.media(a.getString("action"))
        "battery" -> phone.battery()
        "dial" -> phone.dial(a.getString("number"))
        "sms" -> phone.sms(a.getString("number"), a.optString("text"))
        "settings" -> phone.settings(a.optString("page"))
        "view" -> phone.view(a.getString("url"))
        "clipboard" -> phone.clipboard(a)
        "share" -> phone.share(a.getString("text"))

        // ---------------------------------------------------------------- Erinnerungen
        "remind" -> {
            act.ensurePermissions(if (Build.VERSION.SDK_INT >= 33) listOf(Manifest.permission.POST_NOTIFICATIONS) else emptyList()) { _ ->
                resolve(id, reminders.add(a.getLong("at"), a.getString("text")))
            }
            Later
        }
        "reminders" -> reminders.list()
        "remindCancel" -> reminders.cancel(a.getInt("rid"))

        // ---------------------------------------------------------------- Benachrichtigungen
        "noticeAccess" -> NoticeService.access(ctx, a.optBoolean("open"))
        "notices" -> NoticeService.list(ctx, a.optString("app"), a.optString("from"))
        "noticeReply" -> NoticeService.reply(ctx, a.getString("key"), a.getString("text"))

        // ---------------------------------------------------------------- Pilot
        "pilotStatus" -> PilotService.status(ctx)
        "pilotSettings" -> { PilotService.openSettings(act); true }
        "pilotStart" -> PilotService.start(a.optString("goal"))
        "pilotStop" -> { PilotService.stop(); true }
        "pilotScreen" -> PilotService.screen()
        "pilotAct" -> PilotService.act(a)
        "teachStart" -> PilotService.teachStart(a.getString("name"))
        "teachStop" -> PilotService.teachStop(a.optBoolean("save", true))
        "teachRun" -> PilotService.teachRun(a.getJSONArray("steps"))

        // ---------------------------------------------------------------- Gemma (lokal)
        "gemmaStatus" -> gemma.status()
        "gemmaGet" -> gemma.download()
        "gemmaCancel" -> gemma.cancel()
        "gemmaDelete" -> gemma.delete()
        "gemma" -> { gemma.generate(id, a); Later }
        "gemmaStop" -> { gemma.stop(); true }

        // ---------------------------------------------------------------- Updates
        "updateCheck" -> updater.check()
        "updateInstall" -> { updater.install(id, a.getString("url")); Later }

        else -> throw IllegalArgumentException("unbekannt: $m")
    }

    // ---------------------------------------------------------------- an die Seite
    fun resolve(id: String, data: Any?) { js("window.__vn&&__vn.done(${q(id)},true,${json(data)})") }
    fun reject(id: String, msg: String) { js("window.__vn&&__vn.done(${q(id)},false,${q(msg)})") }
    fun emit(event: String, data: JSONObject) { js("window.__vn&&__vn.event(${q(event)},$data)") }

    private fun js(code: String) { web.post { web.evaluateJavascript(code, null) } }

    fun shutdown() {
        voice.release()
        pool.shutdownNow()
    }

    private fun vibrate(ms: Long) {
        val v = ctx.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator ?: return
        v.vibrate(VibrationEffect.createOneShot(ms.coerceIn(10, 600), VibrationEffect.DEFAULT_AMPLITUDE))
    }

    private fun ram(): Double {
        val am = ctx.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val mi = ActivityManager.MemoryInfo()
        am.getMemoryInfo(mi)
        return Math.round(mi.totalMem / 1e8) / 10.0
    }

    companion object {
        fun q(s: String): String = JSONObject.quote(s)
        fun json(v: Any?): String = when (v) {
            null, Unit -> "null"
            is JSONObject, is JSONArray -> v.toString()
            is String -> q(v)
            is Boolean, is Number -> v.toString()
            else -> q(v.toString())
        }
    }
}
