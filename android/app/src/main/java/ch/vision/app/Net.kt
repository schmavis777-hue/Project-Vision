package ch.vision.app

import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.cert.X509Certificate
import java.util.concurrent.ConcurrentHashMap
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager

/**
 * HTTP für die Seite – ohne CORS-Grenzen, mit Zeilen-Streaming (für KI-Antworten) und
 * Zertifikat-Pinning für den eigenen PC/Server (selbst signiertes Zertifikat, Fingerabdruck aus dem QR-Code).
 */
class Net(private val bridge: Bridge) {
    private val open = ConcurrentHashMap<String, HttpURLConnection>()

    fun request(id: String, a: JSONObject) {
        val conn = URL(a.getString("url")).openConnection() as HttpURLConnection
        val rid = a.optString("rid", id)
        open[rid] = conn
        try {
            val pin = a.optString("pin")
            if (pin.isNotEmpty() && conn is HttpsURLConnection) pinTo(conn, pin)
            conn.requestMethod = a.optString("method", "GET")
            conn.connectTimeout = a.optInt("connectTimeout", 12000)
            conn.readTimeout = a.optInt("timeout", 90000)
            conn.instanceFollowRedirects = true
            conn.setRequestProperty("User-Agent", "Vision-Android/${BuildConfig.VERSION_NAME}")
            a.optJSONObject("headers")?.let { h -> h.keys().forEach { k -> conn.setRequestProperty(k, h.getString(k)) } }
            val body = if (a.has("body") && !a.isNull("body")) a.getString("body") else null
            if (body != null) {
                conn.doOutput = true
                conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            }
            val status = conn.responseCode
            val stream = (if (status >= 400) conn.errorStream else conn.inputStream)
            val res = JSONObject().put("status", status).put("type", conn.contentType ?: "")
            if (a.optBoolean("stream") && status < 400 && stream != null) {
                BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { r ->
                    while (true) {
                        val line = r.readLine() ?: break
                        if (line.isNotEmpty()) bridge.emit("http", JSONObject().put("rid", rid).put("line", line))
                    }
                }
                bridge.resolve(id, res.put("body", ""))
            } else {
                val text = stream?.use { s -> s.readBytes().take(4_000_000).toByteArray().toString(Charsets.UTF_8) } ?: ""
                bridge.resolve(id, res.put("body", text))
            }
        } catch (e: Exception) {
            bridge.reject(id, if (open.containsKey(rid)) (e.message ?: e.javaClass.simpleName) else "aborted")
        } finally {
            open.remove(rid)
            conn.disconnect()
        }
    }

    fun abort(rid: String) {
        open.remove(rid)?.let { c -> Thread { try { c.disconnect() } catch (_: Exception) {} }.start() }
    }

    /** Vertraut genau EINEM Zertifikat (SHA-256 des DER), der Hostname zählt nicht (IP kann sich ändern). */
    private fun pinTo(conn: HttpsURLConnection, fingerprint: String) {
        val want = fingerprint.lowercase().replace(":", "")
        val tm = object : X509TrustManager {
            override fun checkClientTrusted(chain: Array<out X509Certificate>?, authType: String?) {}
            override fun checkServerTrusted(chain: Array<out X509Certificate>?, authType: String?) {
                val leaf = chain?.firstOrNull() ?: throw java.security.cert.CertificateException("kein Zertifikat")
                val got = MessageDigest.getInstance("SHA-256").digest(leaf.encoded).joinToString("") { "%02x".format(it) }
                if (got != want) throw java.security.cert.CertificateException("Fingerabdruck stimmt nicht")
            }
            override fun getAcceptedIssuers(): Array<X509Certificate> = arrayOf()
        }
        val sc = SSLContext.getInstance("TLS")
        sc.init(null, arrayOf(tm), null)
        conn.sslSocketFactory = sc.socketFactory
        conn.hostnameVerifier = HostnameVerifier { _, _ -> true }
    }
}
