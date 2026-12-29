package ch.vision.app

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.Rect
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject

/**
 * Pilot: liest den Bildschirm und tippt, schreibt, scrollt in anderen Apps – nur wenn du es sagst.
 * Sicherheit hier im nativen Teil: keine Bank-/Bezahl-/Passwort-Apps, nie in Passwortfelder schreiben,
 * Kartennummern und Codes werden ausgeblendet, STOPP-Leiste immer sichtbar, Aus nach 5 ruhigen Minuten
 * und beim Sperren. Die Seite fragt zusätzlich vor Senden/Kaufen/Löschen/Installieren nach deinem Ja.
 *
 * Beibringen: Vision schaut zu, wie du eine Aufgabe einmal machst (Antippen, Tippen, Scrollen) und
 * wiederholt sie später ohne KI.
 */
class PilotService : AccessibilityService() {

    private val main = Handler(Looper.getMainLooper())
    private var bar: LinearLayout? = null
    private var barText: TextView? = null
    private var barButton: Button? = null

    override fun onServiceConnected() {
        instance = this
    }

    override fun onUnbind(intent: Intent?): Boolean {
        if (instance === this) instance = null
        hideBar()
        return super.onUnbind(intent)
    }

    override fun onInterrupt() {}

    override fun onAccessibilityEvent(e: AccessibilityEvent?) {
        e ?: return
        if (!teaching) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == packageName || pkg == "com.android.systemui") return
        if (SKIP_PKG.containsMatchIn(pkg)) return
        val src = e.source
        val step: JSONObject? = when (e.eventType) {
            AccessibilityEvent.TYPE_VIEW_CLICKED -> JSONObject().put("type", "tap").put("pkg", pkg)
                .put("text", e.text?.joinToString(" ")?.trim()?.take(80) ?: "")
                .put("desc", e.contentDescription?.toString()?.take(80) ?: src?.contentDescription?.toString()?.take(80) ?: "")
                .put("vid", src?.viewIdResourceName ?: "")
            AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED -> if (e.isPassword || src?.isPassword == true) null else
                JSONObject().put("type", "type").put("pkg", pkg).put("vid", src?.viewIdResourceName ?: "")
                    .put("text", e.text?.joinToString("")?.take(300) ?: "")
            AccessibilityEvent.TYPE_VIEW_SCROLLED -> JSONObject().put("type", "scroll").put("pkg", pkg)
                .put("dir", if (android.os.Build.VERSION.SDK_INT >= 28 && (e.scrollDeltaY < 0 || e.scrollDeltaX < 0)) "backward" else "forward")
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED ->
                if (lessonSteps.length() == 0) JSONObject().put("type", "open").put("pkg", pkg) else null
            else -> null
        }
        if (step != null) addLessonStep(step)
    }

    private fun addLessonStep(step: JSONObject) {
        val n = lessonSteps.length()
        val last = if (n > 0) lessonSteps.getJSONObject(n - 1) else null
        // Tippen: nur den letzten Stand behalten. Scrollen: nicht 20-mal hintereinander.
        if (last != null && last.getString("type") == step.getString("type") &&
            (step.getString("type") == "type" && last.optString("vid") == step.optString("vid") ||
                step.getString("type") == "scroll" && last.optString("dir") == step.optString("dir") ||
                step.getString("type") == "open")) {
            if (step.getString("type") == "type") lessonSteps.put(n - 1, step)
            return
        }
        if (step.getString("type") == "type" && DIGITS_LONG.containsMatchIn(step.optString("text"))) return  // nie Kartennummern lernen
        lessonSteps.put(step)
        main.post { barText?.text = "● ${lessonSteps.length()}  ${describe(step)}" }
        MainActivity.current?.bridge?.emit("teach", JSONObject().put("type", "step").put("count", lessonSteps.length()).put("step", step))
    }

    private fun describe(s: JSONObject): String = when (s.getString("type")) {
        "tap" -> "▸ " + (s.optString("text").ifEmpty { s.optString("desc") }.ifEmpty { s.optString("vid").substringAfter("/") }).take(28)
        "type" -> "⌨ " + s.optString("text").take(24)
        "scroll" -> "⇕"
        else -> "◎ " + s.optString("pkg").substringAfterLast(".")
    }

    // ---------------------------------------------------------------- STOPP-Leiste
    fun showBar(text: String, button: String, onPress: () -> Unit) = main.post {
        hideBar()
        val wm = getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val dp = resources.displayMetrics.density
        val row = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding((14 * dp).toInt(), (6 * dp).toInt(), (6 * dp).toInt(), (6 * dp).toInt())
            background = GradientDrawable().apply {
                cornerRadius = 30 * dp
                setColor(Color.parseColor("#E601111A"))
                setStroke((1.5f * dp).toInt(), Color.parseColor("#4FD8FF"))
            }
        }
        val tv = TextView(this).apply {
            setTextColor(Color.parseColor("#BFF4FF")); textSize = 13f; maxLines = 1
            this.text = text
            maxWidth = (220 * dp).toInt()
        }
        val b = Button(this).apply {
            this.text = button
            setTextColor(Color.WHITE); textSize = 13f
            background = GradientDrawable().apply { cornerRadius = 24 * dp; setColor(Color.parseColor("#FF3B5C")) }
            setPadding((16 * dp).toInt(), 0, (16 * dp).toInt(), 0)
            minHeight = 0; minimumHeight = (36 * dp).toInt()
            setOnClickListener { onPress() }
        }
        row.addView(tv)
        row.addView(b, LinearLayout.LayoutParams(-2, (38 * dp).toInt()).apply { leftMargin = (10 * dp).toInt() })
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT).apply {
            gravity = Gravity.TOP or Gravity.CENTER_HORIZONTAL
            y = (36 * dp).toInt()
        }
        try { wm.addView(row, lp); bar = row; barText = tv; barButton = b } catch (_: Exception) {}
    }

    fun hideBar() = main.post {
        bar?.let { v -> try { (getSystemService(Context.WINDOW_SERVICE) as WindowManager).removeView(v) } catch (_: Exception) {} }
        bar = null; barText = null; barButton = null
    }

    fun setBarText(t: String) = main.post { barText?.text = t }

    // ---------------------------------------------------------------- Bildschirm lesen
    private val nodes = mutableMapOf<Int, AccessibilityNodeInfo>()

    private fun appRoot(): AccessibilityNodeInfo? {
        val active = rootInActiveWindow
        if (active != null && active.packageName?.toString() != packageName) return active
        // Eigene STOPP-Leiste nie als „die App“ nehmen
        return windows?.filter { it.type == android.view.accessibility.AccessibilityWindowInfo.TYPE_APPLICATION }
            ?.firstNotNullOfOrNull { w -> w.root?.takeIf { it.packageName?.toString() != packageName } } ?: active
    }

    fun readScreen(): JSONObject {
        nodes.clear()
        val root = appRoot() ?: return JSONObject().put("pkg", "").put("nodes", JSONArray())
        val pkg = root.packageName?.toString() ?: ""
        val out = JSONObject().put("pkg", pkg).put("app", appLabel(pkg))
        if (SKIP_PKG.containsMatchIn(pkg) || SKIP_PKG.containsMatchIn(appLabel(pkg))) return out.put("blocked", true).put("nodes", JSONArray())
        val list = JSONArray()
        var next = 1
        fun walk(n: AccessibilityNodeInfo?, depth: Int) {
            if (n == null || depth > 40 || list.length() >= 160) return
            if (!n.isVisibleToUser) return
            val text = n.text?.toString()?.trim().orEmpty()
            val desc = n.contentDescription?.toString()?.trim().orEmpty()
            val hint = if (android.os.Build.VERSION.SDK_INT >= 26) n.hintText?.toString().orEmpty() else ""
            val useful = text.isNotEmpty() || desc.isNotEmpty() || n.isClickable || n.isEditable || n.isScrollable || n.isCheckable
            if (useful) {
                val id = next++
                nodes[id] = n
                val r = Rect(); n.getBoundsInScreen(r)
                val o = JSONObject().put("id", id)
                if (text.isNotEmpty()) o.put("t", mask(text, n.isPassword).take(120))
                if (desc.isNotEmpty() && desc != text) o.put("d", mask(desc, false).take(80))
                if (hint.isNotEmpty()) o.put("h", hint.take(60))
                o.put("c", n.className?.toString()?.substringAfterLast('.') ?: "")
                if (n.isClickable) o.put("k", 1)
                if (n.isEditable) o.put("e", 1)
                if (n.isScrollable) o.put("s", 1)
                if (n.isCheckable) o.put("x", if (n.isChecked) 1 else 0)
                if (n.isPassword) o.put("p", 1)
                n.viewIdResourceName?.let { o.put("v", it.substringAfter(":id/")) }
                o.put("b", JSONArray().put(r.centerX()).put(r.centerY()))
                list.put(o)
            }
            for (i in 0 until n.childCount) walk(n.getChild(i), depth + 1)
        }
        walk(root, 0)
        return out.put("nodes", list)
    }

    // ---------------------------------------------------------------- Handeln
    private fun clickable(n: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var cur: AccessibilityNodeInfo? = n
        var hops = 0
        while (cur != null && hops < 6) { if (cur.isClickable) return cur; cur = cur.parent; hops++ }
        return null
    }

    private fun tapAt(x: Float, y: Float): Boolean {
        val p = Path().apply { moveTo(x, y) }
        val g = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(p, 0, 60)).build()
        return dispatchGesture(g, null, null)
    }

    private fun swipe(dir: String): Boolean {
        val m = resources.displayMetrics
        val w = m.widthPixels.toFloat(); val h = m.heightPixels.toFloat()
        val p = Path()
        when (dir) {
            "up" -> { p.moveTo(w / 2, h * 0.75f); p.lineTo(w / 2, h * 0.3f) }       // Inhalt nach oben = weiter runter
            "down" -> { p.moveTo(w / 2, h * 0.3f); p.lineTo(w / 2, h * 0.75f) }
            "left" -> { p.moveTo(w * 0.85f, h / 2); p.lineTo(w * 0.15f, h / 2) }
            else -> { p.moveTo(w * 0.15f, h / 2); p.lineTo(w * 0.85f, h / 2) }
        }
        return dispatchGesture(GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(p, 0, 320)).build(), null, null)
    }

    fun perform(a: JSONObject): JSONObject {
        touch()
        val type = a.getString("action")
        fun res(ok: Boolean, msg: String = "") = JSONObject().put("ok", ok).put("msg", msg)
        val pkg = appRoot()?.packageName?.toString() ?: ""
        if (SKIP_PKG.containsMatchIn(pkg) && type !in setOf("back", "home")) return res(false, "blocked-app")
        return when (type) {
            "tap" -> {
                val n = nodes[a.optInt("id")] ?: return res(false, "no-node")
                val c = clickable(n)
                if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) res(true)
                else { val r = Rect(); n.getBoundsInScreen(r); res(tapAt(r.exactCenterX(), r.exactCenterY()), "gesture") }
            }
            "longpress" -> {
                val n = nodes[a.optInt("id")] ?: return res(false, "no-node")
                res((clickable(n) ?: n).performAction(AccessibilityNodeInfo.ACTION_LONG_CLICK))
            }
            "type" -> {
                val n = nodes[a.optInt("id")] ?: return res(false, "no-node")
                if (n.isPassword) return res(false, "password")
                n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
                val args = Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, a.optString("text")) }
                res(n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args))
            }
            "enter" -> {
                val n = nodes[a.optInt("id")]
                val ok = if (android.os.Build.VERSION.SDK_INT >= 30 && n != null)
                    n.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id) else false
                res(ok)
            }
            "scroll" -> {
                val dir = a.optString("dir", "down")
                val target = nodes[a.optInt("id", -1)] ?: nodes.values.firstOrNull { it.isScrollable }
                val action = if (dir == "up" || dir == "left") AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD else AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                if (target != null && target.performAction(action)) res(true)
                else res(swipe(when (dir) { "up" -> "down"; "down" -> "up"; else -> dir }), "gesture")
            }
            "back" -> res(performGlobalAction(GLOBAL_ACTION_BACK))
            "home" -> res(performGlobalAction(GLOBAL_ACTION_HOME))
            "recents" -> res(performGlobalAction(GLOBAL_ACTION_RECENTS))
            "notifications" -> res(performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS))
            else -> res(false, "unknown")
        }
    }

    // ---------------------------------------------------------------- Beigebrachtes ausführen
    private fun find(step: JSONObject, timeoutMs: Long = 6000): AccessibilityNodeInfo? {
        val until = System.currentTimeMillis() + timeoutMs
        val vid = step.optString("vid"); val text = step.optString("text"); val desc = step.optString("desc")
        while (System.currentTimeMillis() < until) {
            val root = appRoot()
            if (root != null) {
                if (vid.isNotEmpty()) root.findAccessibilityNodeInfosByViewId(vid)?.let { l ->
                    val hit = l.firstOrNull { text.isEmpty() || it.text?.toString()?.trim() == text } ?: l.firstOrNull()
                    if (hit != null) return hit
                }
                val label = text.ifEmpty { desc }
                if (label.isNotEmpty()) root.findAccessibilityNodeInfosByText(label)?.firstOrNull { it.isVisibleToUser }?.let { return it }
            }
            Thread.sleep(250)
        }
        return null
    }

    fun runLesson(steps: JSONArray): JSONObject {
        for (i in 0 until steps.length()) {
            if (!running) return JSONObject().put("ok", false).put("msg", "stopped").put("step", i)
            touch()
            val s = steps.getJSONObject(i)
            setBarText("▶ ${i + 1}/${steps.length()}  ${describe(s)}")
            val ok = when (s.getString("type")) {
                "open" -> {
                    val launch = packageManager.getLaunchIntentForPackage(s.getString("pkg"))?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    if (launch != null) { startActivity(launch); Thread.sleep(1500); true } else false
                }
                "tap" -> find(s)?.let { n -> (clickable(n) ?: n).performAction(AccessibilityNodeInfo.ACTION_CLICK) } ?: false
                "type" -> find(JSONObject().put("vid", s.optString("vid")))?.let { n ->
                    n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,
                        Bundle().apply { putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, s.optString("text")) })
                } ?: false
                "scroll" -> { readScreen(); perform(JSONObject().put("action", "scroll").put("dir", if (s.optString("dir") == "backward") "up" else "down")).optBoolean("ok") }
                else -> true
            }
            if (!ok) return JSONObject().put("ok", false).put("msg", "step").put("step", i + 1)
            Thread.sleep(600)
        }
        return JSONObject().put("ok", true)
    }

    private fun appLabel(pkg: String): String = try {
        packageManager.getApplicationLabel(packageManager.getApplicationInfo(pkg, 0)).toString()
    } catch (_: Exception) { pkg }

    companion object {
        @Volatile var instance: PilotService? = null
        @Volatile var running = false
        @Volatile private var teaching = false
        @Volatile private var lastTouch = 0L
        private var lessonSteps = JSONArray()
        private val idle = Handler(Looper.getMainLooper())

        val SKIP_PKG = Regex(
            "bank|banking|\\.pay|pay\\.|wallet|twint|revolut|paypal|postfinance|raiffeisen|ubs|credit|sparkasse|n26|klarna|" +
                "1password|bitwarden|lastpass|keepass|dashlane|authenticator|authy|vault|binance|coinbase|kraken",
            RegexOption.IGNORE_CASE)
        private val DIGITS_LONG = Regex("\\d[\\d ]{11,22}\\d")
        private val CODE = Regex("\\b\\d{4,8}\\b")

        fun mask(s: String, password: Boolean): String =
            if (password) "••••" else DIGITS_LONG.replace(s, "•••• •••• ••••").let {
                if (Regex("code|otp|pin|tan", RegexOption.IGNORE_CASE).containsMatchIn(it)) CODE.replace(it, "••••") else it
            }

        private fun touch() { lastTouch = System.currentTimeMillis() }

        fun enabled(ctx: Context): Boolean {
            val flat = Settings.Secure.getString(ctx.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
            val me = ComponentName(ctx, PilotService::class.java)
            return flat.split(":").any { ComponentName.unflattenFromString(it) == me }
        }

        fun status(ctx: Context): JSONObject = JSONObject()
            .put("supported", android.os.Build.VERSION.SDK_INT >= 26)
            .put("enabled", enabled(ctx)).put("connected", instance != null)
            .put("running", running).put("teaching", teaching)

        fun openSettings(act: MainActivity) = act.runOnUiThread {
            try { act.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) } catch (_: Exception) {}
        }

        private fun stopLabel(): String = if (java.util.Locale.getDefault().language == "de") "STOPP" else "STOP"

        fun start(goal: String): JSONObject {
            val svc = instance ?: return JSONObject().put("ok", false).put("msg", "not-connected")
            running = true
            touch()
            svc.showBar("◉ " + goal.take(40), stopLabel()) { stop(); MainActivity.current?.bringToFront() }
            watchIdle()
            return JSONObject().put("ok", true)
        }

        private fun watchIdle() {
            idle.removeCallbacksAndMessages(null)
            idle.postDelayed(object : Runnable {
                override fun run() {
                    if (!running && !teaching) return
                    val pm = instance?.getSystemService(Context.POWER_SERVICE) as? android.os.PowerManager
                    if (System.currentTimeMillis() - lastTouch > 5 * 60_000 || pm?.isInteractive == false) { stop(); return }
                    idle.postDelayed(this, 15_000)
                }
            }, 15_000)
        }

        fun stop() {
            val was = running || teaching
            running = false
            teaching = false
            idle.removeCallbacksAndMessages(null)
            instance?.hideBar()
            if (was) MainActivity.current?.bridge?.emit("pilot", JSONObject().put("type", "stopped"))
        }

        fun screen(): JSONObject {
            val svc = instance ?: return JSONObject().put("error", "not-connected")
            touch()
            return svc.readScreen()
        }

        fun act(a: JSONObject): JSONObject {
            val svc = instance ?: return JSONObject().put("ok", false).put("msg", "not-connected")
            if (!running) return JSONObject().put("ok", false).put("msg", "stopped")
            return svc.perform(a)
        }

        fun teachStart(name: String): JSONObject {
            val svc = instance ?: return JSONObject().put("ok", false).put("msg", "not-connected")
            lessonSteps = JSONArray()
            teaching = true
            touch()
            val done = if (java.util.Locale.getDefault().language == "de") "FERTIG" else "DONE"
            svc.showBar("● " + name.take(30), done) {
                val steps = teachStop(true)
                MainActivity.current?.bridge?.emit("teach", JSONObject().put("type", "done").put("steps", steps.optJSONArray("steps")))
                MainActivity.current?.bringToFront()
            }
            watchIdle()
            return JSONObject().put("ok", true)
        }

        fun teachStop(save: Boolean): JSONObject {
            teaching = false
            instance?.hideBar()
            val steps = lessonSteps
            lessonSteps = JSONArray()
            return JSONObject().put("ok", true).put("steps", if (save) steps else JSONArray())
        }

        fun teachRun(steps: JSONArray): JSONObject {
            val svc = instance ?: return JSONObject().put("ok", false).put("msg", "not-connected")
            start("…")
            return try { svc.runLesson(steps) } finally { stop() }
        }
    }
}
