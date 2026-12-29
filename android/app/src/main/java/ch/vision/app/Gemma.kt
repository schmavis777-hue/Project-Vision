package ch.vision.app

import android.app.DownloadManager
import android.content.Context
import android.net.Uri
import android.util.Base64
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Content
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.Message
import com.google.ai.edge.litertlm.SamplerConfig
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.Executors

/**
 * Gemma 4 E2B direkt auf dem Handy (LiteRT-LM): privat, ohne Internet, sieht auch Bilder.
 * Einmal 2,5 GB im WLAN laden. Gleiches Modell wie in OpenUltron.
 */
class Gemma(private val bridge: Bridge) {
    private val ctx: Context get() = bridge.ctx
    private val prefs = ctx.getSharedPreferences("gemma", Context.MODE_PRIVATE)
    private val downloads = ctx.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    private val work = Executors.newSingleThreadExecutor()
    private val lock = Any()
    private var engine: Engine? = null
    private var onGpu = false
    @Volatile private var stopNow: () -> Unit = {}

    private val dir: File? get() = ctx.getExternalFilesDir(null)
    private val model: File? get() = dir?.let { File(it, "gemma.litertlm") }
    private val partial: File? get() = dir?.let { File(it, "gemma.download") }

    fun status(): JSONObject {
        val o = JSONObject().put("ready", model?.exists() == true).put("size", SIZE)
        val id = prefs.getLong(ID, -1)
        if (id >= 0) {
            downloads.query(DownloadManager.Query().setFilterById(id))?.use { c ->
                if (c.moveToFirst()) {
                    val st = c.getInt(c.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                    val got = c.getLong(c.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
                    o.put("downloading", st == DownloadManager.STATUS_RUNNING || st == DownloadManager.STATUS_PENDING || st == DownloadManager.STATUS_PAUSED)
                    o.put("progress", got.toDouble() / SIZE)
                    if (st == DownloadManager.STATUS_PAUSED) o.put("paused", true)
                    if (st == DownloadManager.STATUS_FAILED) { o.put("failed", true); prefs.edit().remove(ID).apply() }
                    if (st == DownloadManager.STATUS_SUCCESSFUL) finish(o)
                }
            }
        }
        if (checking) o.put("checking", true)
        return o.put("gpuFailed", prefs.getInt(GPU_STRIKES, 0) >= 2)
    }

    @Volatile private var checking = false

    /** Fertig geladen: Prüfsumme kontrollieren, dann umbenennen. */
    private fun finish(o: JSONObject) {
        if (checking) return
        checking = true
        o.put("checking", true)
        work.execute {
            try {
                val f = partial ?: return@execute
                val ok = f.exists() && f.length() == SIZE && sha256(f) == SHA256
                if (ok) f.renameTo(model!!) else f.delete()
                prefs.edit().remove(ID).apply()
                bridge.emit("gemma", JSONObject().put("type", if (ok) "ready" else "failed"))
            } finally { checking = false }
        }
    }

    private fun sha256(f: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        f.inputStream().use { s -> val buf = ByteArray(1 shl 20); while (true) { val n = s.read(buf); if (n < 0) break; md.update(buf, 0, n) } }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    fun download(): JSONObject {
        val d = dir ?: return JSONObject().put("ok", false).put("msg", "no-storage")
        if (model?.exists() == true) return JSONObject().put("ok", true).put("ready", true)
        if (d.usableSpace < SIZE + 500_000_000) return JSONObject().put("ok", false).put("msg", "space")
        downloads.remove(prefs.getLong(ID, -1))
        partial?.delete()
        val r = DownloadManager.Request(Uri.parse(MODEL_URL))
            .setTitle("Vision · Gemma")
            .setDescription("2.5 GB")
            .setDestinationUri(Uri.fromFile(partial))
            .setAllowedOverMetered(false)
            .setAllowedOverRoaming(false)
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
        prefs.edit().putLong(ID, downloads.enqueue(r)).apply()
        return JSONObject().put("ok", true)
    }

    fun cancel(): Boolean {
        downloads.remove(prefs.getLong(ID, -1))
        prefs.edit().remove(ID).apply()
        partial?.delete()
        return true
    }

    fun delete(): Boolean {
        cancel()
        synchronized(lock) { engine?.close(); engine = null }
        return model?.delete() ?: false
    }

    // ---------------------------------------------------------------- Denken
    private fun strike() = prefs.edit().putInt(GPU_STRIKES, prefs.getInt(GPU_STRIKES, 0) + 1).commit()
    private fun clearStrikes() { if (prefs.getInt(GPU_STRIKES, 0) != 0) prefs.edit().putInt(GPU_STRIKES, 0).apply() }

    /** Grafikchip ist schneller, aber ein schlechter Treiber kann abstürzen: nach 2 Fehlschlägen nur noch Prozessor. */
    private fun engine(): Engine {
        engine?.let { return it }
        val path = model!!.path
        fun start(b: Backend) = Engine(EngineConfig(path, b, visionBackend = b, maxNumTokens = 4096, cacheDir = ctx.cacheDir.path))
            .also { it.initialize() }
        if (prefs.getInt(GPU_STRIKES, 0) < 2) {
            strike()
            try {
                return start(Backend.GPU()).also { engine = it; onGpu = true; clearStrikes() }
            } catch (_: Throwable) {
                prefs.edit().putInt(GPU_STRIKES, 2).commit()
            }
        }
        return start(Backend.CPU()).also { engine = it; onGpu = false }
    }

    fun generate(id: String, a: JSONObject) {
        if (model?.exists() != true) return bridge.reject(id, "not-downloaded")
        work.execute {
            var stopped = false
            stopNow = { stopped = true }
            try {
                synchronized(lock) {
                    val turns = a.optJSONArray("turns")
                    val history = mutableListOf<Message>()
                    if (turns != null) for (i in 0 until turns.length()) {
                        val t = turns.getJSONObject(i)
                        history.add(if (t.optString("role") == "assistant") Message.model(t.optString("text")) else Message.user(t.optString("text")))
                    }
                    val cfg = ConversationConfig(
                        systemInstruction = Contents.of(a.optString("system")),
                        initialMessages = history,
                        samplerConfig = SamplerConfig(topK = 40, topP = 0.95, temperature = 0.6),
                    )
                    engine().createConversation(cfg).use { c ->
                        stopNow = { stopped = true; c.cancelProcess() }
                        if (stopped) throw InterruptedException()
                        val ask = buildList {
                            val img = a.optString("image")
                            if (img.isNotEmpty()) add(Content.ImageBytes(Base64.decode(img, Base64.DEFAULT)))
                            add(Content.Text(a.optString("ask")))
                        }
                        var spoke = false
                        if (onGpu) strike()
                        runBlocking {
                            c.sendMessageAsync(Contents.of(ask)).collect {
                                if (!spoke && onGpu) clearStrikes()
                                spoke = true
                                bridge.emit("gemma", JSONObject().put("type", "data").put("rid", id).put("text", it.toString()))
                            }
                        }
                    }
                }
                bridge.resolve(id, true)
            } catch (e: Throwable) {
                if (stopped && onGpu) clearStrikes()
                synchronized(lock) { if (!stopped) { engine?.close(); engine = null } }
                bridge.reject(id, if (stopped) "stopped" else "gemma-failed")
            } finally {
                stopNow = {}
            }
        }
    }

    fun stop() = stopNow()

    companion object {
        const val MODEL_URL = "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/c6a1202a829ddd234650c1adaebfa7215c935c8b/gemma-4-E2B-it.litertlm"
        const val SIZE = 2_481_831_936L
        const val SHA256 = "3bbd6af6e175fec302cf1a0ebbbf13a0dd15a446215e20abec980042d9f27415"
        const val ID = "download"
        const val GPU_STRIKES = "gpu_strikes"
    }
}
