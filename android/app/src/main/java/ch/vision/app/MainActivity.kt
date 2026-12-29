package ch.vision.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.view.WindowManager
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.webkit.WebViewAssetLoader

/**
 * Vision für Android: eine Seite (HUD) in einer WebView, dazu die Bridge zu Androids Fähigkeiten.
 * Die WebView lädt NUR die eingebauten Dateien – fremde Seiten öffnen sich im Browser.
 */
class MainActivity : ComponentActivity() {

    lateinit var web: WebView
        private set
    lateinit var bridge: Bridge
        private set

    private val origin = "https://appassets.androidplatform.net"
    private var pendingPerm: ((Boolean) -> Unit)? = null
    private val permLauncher = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { res ->
        val cb = pendingPerm
        pendingPerm = null
        cb?.invoke(res.values.all { it })
    }

    /** Laufzeit-Berechtigung fragen (falls nötig) und Ergebnis melden. */
    fun ensurePermissions(perms: List<String>, cb: (Boolean) -> Unit) {
        runOnUiThread {
            val missing = perms.filter { ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED }
            if (missing.isEmpty()) return@runOnUiThread cb(true)
            if (pendingPerm != null) return@runOnUiThread cb(false)
            pendingPerm = cb
            permLauncher.launch(missing.toTypedArray())
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        current = this
        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.statusBarColor = Color.parseColor("#01070C")
        window.navigationBarColor = Color.parseColor("#01070C")

        val root = FrameLayout(this)
        root.setBackgroundColor(Color.parseColor("#01070C"))
        web = WebView(this)
        web.setBackgroundColor(Color.parseColor("#01070C"))
        root.addView(web, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)

        // Statusleiste, Navigationsleiste und Tastatur nicht überdecken
        ViewCompat.setOnApplyWindowInsetsListener(root) { v, insets ->
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.ime())
            v.setPadding(bars.left, bars.top, bars.right, bars.bottom)
            WindowInsetsCompat.CONSUMED
        }

        val loader = WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", WebViewAssetLoader.AssetsPathHandler(this))
            .build()

        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(false)
            textZoom = 100
        }
        web.overScrollMode = View.OVER_SCROLL_NEVER

        web.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? =
                loader.shouldInterceptRequest(request.url)

            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val url = request.url
                if (url.toString().startsWith(origin)) return false
                // Links aus Antworten: im Browser öffnen, nie in Visions eigener Seite
                try { startActivity(Intent(Intent.ACTION_VIEW, url)) } catch (_: Exception) {}
                return true
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                if (!request.origin.toString().startsWith(origin)) return request.deny()
                val wanted = mutableListOf<String>()
                if (PermissionRequest.RESOURCE_VIDEO_CAPTURE in request.resources) wanted += Manifest.permission.CAMERA
                if (PermissionRequest.RESOURCE_AUDIO_CAPTURE in request.resources) wanted += Manifest.permission.RECORD_AUDIO
                ensurePermissions(wanted) { ok -> runOnUiThread { if (ok) request.grant(request.resources) else request.deny() } }
            }
        }

        bridge = Bridge(this, web)
        web.addJavascriptInterface(bridge, "VisionNative")

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                web.evaluateJavascript("window.VisionApp ? VisionApp.back() : false") { r ->
                    if (r != "true") moveTaskToBack(true)
                }
            }
        })

        web.loadUrl("$origin/assets/www/index.html")
        handleIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        val text = intent?.getStringExtra("vision_text") ?: return
        bridge.emit("open", org.json.JSONObject().put("text", text))
    }

    override fun onResume() {
        super.onResume()
        current = this
        if (::bridge.isInitialized) bridge.emit("app", org.json.JSONObject().put("state", "resume"))
    }

    override fun onPause() {
        super.onPause()
        if (::bridge.isInitialized) bridge.emit("app", org.json.JSONObject().put("state", "pause"))
    }

    override fun onDestroy() {
        if (::bridge.isInitialized) bridge.shutdown()
        if (current === this) current = null
        super.onDestroy()
    }

    fun keepAwake(on: Boolean) = runOnUiThread {
        if (on) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    /** Vision nach vorne holen (z. B. nach STOPP im Pilot). */
    fun bringToFront() {
        val i = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT or Intent.FLAG_ACTIVITY_NEW_TASK)
        startActivity(i)
    }

    fun openUri(uri: Uri) = runOnUiThread {
        try { startActivity(Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Exception) {}
    }

    companion object {
        @Volatile var current: MainActivity? = null
    }
}
