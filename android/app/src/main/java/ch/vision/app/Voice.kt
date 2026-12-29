package ch.vision.app

import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/** Ohren (Androids Spracherkennung) und Stimme (Androids Sprachausgabe). */
class Voice(private val bridge: Bridge) {
    private val main = Handler(Looper.getMainLooper())
    private var rec: SpeechRecognizer? = null
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private val queue = mutableListOf<JSONObject>()

    fun sttAvailable(): Boolean = SpeechRecognizer.isRecognitionAvailable(bridge.ctx)

    private fun stt(type: String, extra: JSONObject.() -> Unit = {}) =
        bridge.emit("stt", JSONObject().put("type", type).apply(extra))

    fun listen(a: JSONObject) = main.post {
        try {
            rec?.destroy()
            if (!SpeechRecognizer.isRecognitionAvailable(bridge.ctx)) {
                stt("error") { put("error", "no-service") }
                return@post
            }
            val r = SpeechRecognizer.createSpeechRecognizer(bridge.ctx)
            rec = r
            r.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) = stt("ready")
                override fun onBeginningOfSpeech() = stt("begin")
                override fun onRmsChanged(rmsdB: Float) = stt("level") { put("db", rmsdB.toDouble()) }
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() = stt("end")
                override fun onError(error: Int) = stt("error") { put("error", errName(error)) }
                override fun onResults(results: Bundle?) {
                    val list = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: arrayListOf()
                    stt("final") { put("text", list.firstOrNull() ?: ""); put("alts", JSONArray(list)) }
                }
                override fun onPartialResults(partial: Bundle?) {
                    val list = partial?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION) ?: return
                    stt("partial") { put("text", list.firstOrNull() ?: "") }
                }
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE, a.optString("lang", Locale.getDefault().toLanguageTag()))
                .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
                .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
                .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, bridge.ctx.packageName)
            if (a.optBoolean("long")) {
                i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1500L)
                i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1200L)
            }
            if (a.optBoolean("offline")) i.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            r.startListening(i)
        } catch (e: Exception) {
            stt("error") { put("error", e.message ?: "start") }
        }
    }

    fun stopListening() = main.post {
        rec?.stopListening()
    }

    private fun errName(e: Int) = when (e) {
        SpeechRecognizer.ERROR_NO_MATCH -> "no-match"
        SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "timeout"
        SpeechRecognizer.ERROR_AUDIO -> "audio"
        SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "network"
        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "no-permission"
        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "busy"
        SpeechRecognizer.ERROR_CLIENT -> "client"
        else -> "error-$e"
    }

    // ---------------------------------------------------------------- Sprachausgabe
    private fun ensureTts() {
        if (tts != null) return
        tts = TextToSpeech(bridge.ctx) { status ->
            ttsReady = status == TextToSpeech.SUCCESS
            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) =
                    bridge.emit("tts", JSONObject().put("type", "start").put("uid", utteranceId ?: ""))
                override fun onDone(utteranceId: String?) =
                    bridge.emit("tts", JSONObject().put("type", "done").put("uid", utteranceId ?: ""))
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) =
                    bridge.emit("tts", JSONObject().put("type", "done").put("uid", utteranceId ?: "").put("error", true))
            })
            main.post { val q = queue.toList(); queue.clear(); q.forEach { speak(it) } }
        }
    }

    fun speak(a: JSONObject) = main.post {
        ensureTts()
        val t = tts ?: return@post
        if (!ttsReady) { queue.add(a); return@post }
        val loc = Locale.forLanguageTag(a.optString("lang", Locale.getDefault().toLanguageTag()))
        t.language = loc
        a.optString("voice").takeIf { it.isNotEmpty() }?.let { name -> t.voices?.firstOrNull { it.name == name }?.let { t.voice = it } }
        t.setSpeechRate(a.optDouble("rate", 1.0).toFloat())
        t.setPitch(a.optDouble("pitch", 1.0).toFloat())
        val mode = if (a.optBoolean("flush")) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
        t.speak(a.optString("text"), mode, Bundle(), a.optString("uid", "u"))
    }

    fun stopSpeaking() = main.post { queue.clear(); tts?.stop() }

    fun voices(lang: String): JSONArray {
        val out = JSONArray()
        val t = tts ?: run { main.post { ensureTts() }; return out }
        if (!ttsReady) return out
        t.voices?.filter { lang.isEmpty() || it.locale.toLanguageTag().startsWith(lang) }
            ?.sortedBy { it.name }
            ?.forEach { v -> out.put(JSONObject().put("name", v.name).put("lang", v.locale.toLanguageTag()).put("net", v.isNetworkConnectionRequired)) }
        return out
    }

    fun release() = main.post {
        rec?.destroy(); rec = null
        tts?.shutdown(); tts = null
    }
}
