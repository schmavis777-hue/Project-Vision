package ch.vision.app

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.os.BatteryManager
import android.provider.AlarmClock
import android.provider.Settings
import android.view.KeyEvent
import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer

/** Sofort-Aktionen auf dem Handy – ohne KI, ohne Internet. */
class Phone(private val bridge: Bridge) {
    private val ctx: Context get() = bridge.ctx

    private fun start(i: Intent): Boolean {
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        var ok = true
        val act = MainActivity.current
        val run = Runnable {
            try { (act ?: ctx).startActivity(i) } catch (e: Exception) { ok = false }
        }
        if (act != null) {
            val latch = java.util.concurrent.CountDownLatch(1)
            act.runOnUiThread { run.run(); latch.countDown() }
            latch.await(3, java.util.concurrent.TimeUnit.SECONDS)
        } else run.run()
        return ok
    }

    // ---------------------------------------------------------------- Apps
    private data class App(val label: String, val pkg: String)

    private fun launchable(): List<App> {
        val pm = ctx.packageManager
        val i = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return pm.queryIntentActivities(i, 0)
            .map { App(it.loadLabel(pm).toString(), it.activityInfo.packageName) }
            .distinctBy { it.pkg }
            .sortedBy { it.label.lowercase() }
    }

    fun apps(): JSONArray = JSONArray().apply {
        launchable().forEach { put(JSONObject().put("label", it.label).put("pkg", it.pkg)) }
    }

    fun openApp(name: String): JSONObject {
        val want = norm(name)
        val all = launchable()
        val hit = all.firstOrNull { norm(it.label) == want }
            ?: all.firstOrNull { norm(it.label).startsWith(want) }
            ?: all.firstOrNull { norm(it.label).contains(want) }
            ?: all.firstOrNull { want.contains(norm(it.label)) && norm(it.label).length >= 3 }
            ?: all.firstOrNull { it.pkg.lowercase().contains(want.replace(" ", "")) }
            ?: return JSONObject().put("ok", false)
        val i = ctx.packageManager.getLaunchIntentForPackage(hit.pkg) ?: return JSONObject().put("ok", false)
        return JSONObject().put("ok", start(i)).put("label", hit.label).put("pkg", hit.pkg)
    }

    // ---------------------------------------------------------------- Wecker, Timer
    fun alarm(a: JSONObject): Boolean {
        val i = Intent(AlarmClock.ACTION_SET_ALARM)
            .putExtra(AlarmClock.EXTRA_HOUR, a.getInt("hour"))
            .putExtra(AlarmClock.EXTRA_MINUTES, a.optInt("minute"))
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        a.optString("label").takeIf { it.isNotEmpty() }?.let { i.putExtra(AlarmClock.EXTRA_MESSAGE, it) }
        a.optJSONArray("days")?.let { d ->
            val list = ArrayList<Int>()
            for (k in 0 until d.length()) list.add(d.getInt(k))   // 1=So … 7=Sa (java.util.Calendar)
            if (list.isNotEmpty()) i.putExtra(AlarmClock.EXTRA_DAYS, list)
        }
        return start(i)
    }

    fun timer(seconds: Int, label: String): Boolean {
        val i = Intent(AlarmClock.ACTION_SET_TIMER)
            .putExtra(AlarmClock.EXTRA_LENGTH, seconds.coerceIn(1, 86399))
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true)
        if (label.isNotEmpty()) i.putExtra(AlarmClock.EXTRA_MESSAGE, label)
        return start(i)
    }

    // ---------------------------------------------------------------- Taschenlampe, Lautstärke, Musik
    fun torch(on: Boolean): Boolean {
        val cm = ctx.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val id = cm.cameraIdList.firstOrNull {
            val c = cm.getCameraCharacteristics(it)
            c.get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true &&
                c.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
        } ?: cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
        ?: return false
        cm.setTorchMode(id, on)
        return true
    }

    fun volume(a: JSONObject): JSONObject {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val stream = when (a.optString("stream")) {
            "ring" -> AudioManager.STREAM_RING
            "alarm" -> AudioManager.STREAM_ALARM
            else -> AudioManager.STREAM_MUSIC
        }
        val max = am.getStreamMaxVolume(stream)
        when {
            a.has("percent") -> am.setStreamVolume(stream, (a.getInt("percent").coerceIn(0, 100) * max + 50) / 100, AudioManager.FLAG_SHOW_UI)
            a.optString("step") == "up" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_RAISE, AudioManager.FLAG_SHOW_UI)
            a.optString("step") == "down" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_LOWER, AudioManager.FLAG_SHOW_UI)
            a.optString("step") == "mute" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_MUTE, AudioManager.FLAG_SHOW_UI)
            a.optString("step") == "unmute" -> am.adjustStreamVolume(stream, AudioManager.ADJUST_UNMUTE, AudioManager.FLAG_SHOW_UI)
        }
        return JSONObject().put("percent", am.getStreamVolume(stream) * 100 / max.coerceAtLeast(1))
    }

    fun media(action: String): Boolean {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val code = when (action) {
            "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            "pause" -> KeyEvent.KEYCODE_MEDIA_PAUSE
            "next" -> KeyEvent.KEYCODE_MEDIA_NEXT
            "previous" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            "stop" -> KeyEvent.KEYCODE_MEDIA_STOP
            else -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
        }
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        am.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code))
        return true
    }

    fun battery(): JSONObject {
        val bm = ctx.getSystemService(Context.BATTERY_SERVICE) as BatteryManager
        val st = ctx.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val status = st?.getIntExtra(BatteryManager.EXTRA_STATUS, -1) ?: -1
        val charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
        val temp = (st?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) ?: 0) / 10.0
        return JSONObject().put("percent", bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY))
            .put("charging", charging).put("temp", temp)
    }

    // ---------------------------------------------------------------- Telefon, SMS, Einstellungen, Links
    /** Öffnet nur die Wähltastatur – anrufen tust du selbst. */
    fun dial(number: String) = start(Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + number.filter { it.isDigit() || it == '+' })))

    /** Öffnet eine fertige SMS – senden tust du selbst. */
    fun sms(number: String, text: String) =
        start(Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:" + number.filter { it.isDigit() || it == '+' })).putExtra("sms_body", text))

    fun settings(page: String): Boolean {
        val action = when (page) {
            "wifi" -> Settings.ACTION_WIFI_SETTINGS
            "bluetooth" -> Settings.ACTION_BLUETOOTH_SETTINGS
            "display" -> Settings.ACTION_DISPLAY_SETTINGS
            "sound" -> Settings.ACTION_SOUND_SETTINGS
            "battery" -> Intent.ACTION_POWER_USAGE_SUMMARY
            "location" -> Settings.ACTION_LOCATION_SOURCE_SETTINGS
            "apps" -> Settings.ACTION_APPLICATION_SETTINGS
            "accessibility" -> Settings.ACTION_ACCESSIBILITY_SETTINGS
            "data" -> Settings.ACTION_DATA_ROAMING_SETTINGS
            "airplane" -> Settings.ACTION_AIRPLANE_MODE_SETTINGS
            "date" -> Settings.ACTION_DATE_SETTINGS
            "storage" -> Settings.ACTION_INTERNAL_STORAGE_SETTINGS
            "nfc" -> Settings.ACTION_NFC_SETTINGS
            "hotspot" -> "android.settings.TETHER_SETTINGS"
            "dnd" -> Settings.ACTION_ZEN_MODE_PRIORITY_SETTINGS
            "vision" -> Settings.ACTION_APPLICATION_DETAILS_SETTINGS
            "install" -> Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES
            "assistant" -> Settings.ACTION_VOICE_INPUT_SETTINGS
            else -> Settings.ACTION_SETTINGS
        }
        val i = Intent(action)
        if (page == "vision" || page == "install") i.data = Uri.parse("package:" + ctx.packageName)
        return start(i) || start(Intent(Settings.ACTION_SETTINGS))
    }

    fun view(url: String) = start(Intent(Intent.ACTION_VIEW, Uri.parse(url)))

    fun share(text: String) = start(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null))

    fun clipboard(a: JSONObject): String {
        val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        if (a.has("text")) {
            cm.setPrimaryClip(ClipData.newPlainText("Vision", a.getString("text")))
            return a.getString("text")
        }
        return cm.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString() ?: ""
    }

    companion object {
        fun norm(s: String): String = Normalizer.normalize(s.lowercase(), Normalizer.Form.NFD)
            .replace(Regex("\\p{M}+"), "").replace(Regex("[^a-z0-9 ]"), " ").replace(Regex("\\s+"), " ").trim()
    }
}
