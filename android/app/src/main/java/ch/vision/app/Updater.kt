package ch.vision.app

import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import androidx.core.content.FileProvider
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** Neue Testversion von GitHub holen. Android fragt vor dem Installieren immer selbst nach. */
class Updater(private val bridge: Bridge) {
    private val ctx: Context get() = bridge.ctx

    fun check(): JSONObject {
        val c = URL(RELEASES).openConnection() as HttpURLConnection
        c.setRequestProperty("Accept", "application/vnd.github+json")
        c.setRequestProperty("User-Agent", "Vision-Android")
        c.connectTimeout = 10000; c.readTimeout = 15000
        val list = JSONArray(c.inputStream.use { it.readBytes().toString(Charsets.UTF_8) })
        for (i in 0 until list.length()) {
            val r = list.getJSONObject(i)
            val tag = r.optString("tag_name")
            if (!tag.startsWith("android-v") || r.optBoolean("draft")) continue
            val assets = r.optJSONArray("assets") ?: continue
            for (k in 0 until assets.length()) {
                val a = assets.getJSONObject(k)
                if (!a.optString("name").endsWith(".apk")) continue
                val version = tag.removePrefix("android-v")
                return JSONObject().put("version", version).put("current", BuildConfig.VERSION_NAME)
                    .put("newer", newer(version, BuildConfig.VERSION_NAME))
                    .put("url", a.optString("browser_download_url")).put("size", a.optLong("size"))
                    .put("notes", r.optString("body").take(1500)).put("page", r.optString("html_url"))
            }
        }
        return JSONObject().put("newer", false).put("current", BuildConfig.VERSION_NAME)
    }

    private fun newer(a: String, b: String): Boolean {
        val x = a.split(".").map { it.toIntOrNull() ?: 0 }
        val y = b.split(".").map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(x.size, y.size)) {
            val d = x.getOrElse(i) { 0 } - y.getOrElse(i) { 0 }
            if (d != 0) return d > 0
        }
        return false
    }

    fun install(id: String, url: String) {
        if (!url.startsWith("https://github.com/schmavis777-hue/Project-Vision/releases/download/"))
            return bridge.reject(id, "url")
        val dir = File(ctx.getExternalFilesDir(null), "updates").apply { mkdirs(); listFiles()?.forEach { it.delete() } }
        val file = File(dir, "Vision-update.apk")
        val dm = ctx.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        val did = dm.enqueue(DownloadManager.Request(Uri.parse(url)).setTitle("Vision Update").setDestinationUri(Uri.fromFile(file)))
        val rx = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                if (i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1) != did) return
                try { ctx.unregisterReceiver(this) } catch (_: Exception) {}
                if (!file.exists() || file.length() < 1_000_000) return bridge.reject(id, "download")
                val uri = FileProvider.getUriForFile(ctx, ctx.packageName + ".files", file)
                val open = Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
                try { (MainActivity.current ?: ctx).startActivity(open); bridge.resolve(id, true) } catch (e: Exception) { bridge.reject(id, e.message ?: "install") }
            }
        }
        val filter = IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE)
        androidx.core.content.ContextCompat.registerReceiver(ctx, rx, filter, androidx.core.content.ContextCompat.RECEIVER_EXPORTED)
    }

    companion object {
        const val RELEASES = "https://api.github.com/repos/schmavis777-hue/Project-Vision/releases?per_page=15"
    }
}
