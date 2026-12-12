package com.ainahack.app

import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.nio.ByteBuffer
import kotlin.math.min

enum class LiveFrameKind(
    val code: Byte,
) {
    AUDIO(0x01),
    SCREENSHOT(0x02),
}

// One capture session's socket to /v1/live, per docs/LIVE_PROTOCOL.md.
// Pre: connect() and close() are called on the main thread; send() from any thread.
// onDisplay and onError run on the main thread.
class LiveConnection(
    private val accessToken: () -> String,
    private val onDisplay: (Display) -> Unit,
    private val onError: (Throwable) -> Unit,
) {
    private val client = OkHttpClient()
    private val mainThread = Handler(Looper.getMainLooper())
    private val captureStartMilliseconds = SystemClock.elapsedRealtime()
    private val reconnect = Runnable { connect() }
    private val hideAfterSilence = Runnable { show(Display.Hidden) }
    private var reconnectDelaySeconds = INITIAL_RECONNECT_DELAY_SECONDS
    private var isCapturing = true

    @Volatile
    private var socket: WebSocket? = null

    @Volatile
    private var isStreaming = false

    // The token refresh can block on the network, which the main thread must not do.
    fun connect() {
        Thread {
            runCatching { hello(accessToken()) }
                .onSuccess { hello -> mainThread.post { open(hello) } }
                .onFailure { error ->
                    Log.w(TAG, "Could not get an access token for the live socket", error)
                    mainThread.post {
                        if (isCapturing) onError(error)
                        scheduleReconnect()
                    }
                }
        }.start()
    }

    private fun open(hello: String) {
        if (isCapturing) {
            val newSocket = client.newWebSocket(Request.Builder().url(BuildConfig.LIVE_URL).build(), Listener())
            // OkHttp sends in order, so hello goes out before any frame queued after this line.
            newSocket.send(hello)
            socket = newSocket
        }
    }

    private fun hello(token: String): String =
        JSONObject()
            .put("type", "hello")
            .put("protocol", 1)
            .put("platform", "android")
            .put("access_token", token)
            .toString()

    // Streams from the tap until the server answers hidden, per docs/LIVE_PROTOCOL.md.
    fun requestCheck() {
        val currentSocket = socket
        if (currentSocket != null) {
            isStreaming = true
            currentSocket.send(JSONObject().put("type", "check").toString())
        }
    }

    // Ends the check on the server and hides at once, so the next tap starts from nothing.
    fun dismiss() {
        socket?.send(JSONObject().put("type", "dismiss").toString())
        show(Display.Hidden)
    }

    // Frames sent while hidden or disconnected are dropped: the server starts a new session on reconnect.
    // A screenshot that would wait behind unsent data is dropped too: it would arrive stale,
    // and the next one, a second later, is newer. Audio is never dropped, so speech stays whole.
    fun send(
        kind: LiveFrameKind,
        payload: ByteArray,
    ) {
        val currentSocket = socket
        if (currentSocket != null && isStreaming) {
            val unsentBytes = currentSocket.queueSize()
            if (kind == LiveFrameKind.SCREENSHOT && unsentBytes > MAX_UNSENT_BYTES_BEFORE_SCREENSHOT) {
                Log.d(TAG, "Dropped a screenshot: $unsentBytes bytes still unsent")
            } else {
                currentSocket.send(frame(kind, payload))
            }
        }
    }

    private fun frame(
        kind: LiveFrameKind,
        payload: ByteArray,
    ): ByteString {
        val capturedAtMilliseconds = SystemClock.elapsedRealtime() - captureStartMilliseconds
        return ByteBuffer
            .allocate(HEADER_BYTES + payload.size)
            .put(kind.code)
            .putLong(capturedAtMilliseconds)
            .put(payload)
            .array()
            .toByteString()
    }

    fun close() {
        isCapturing = false
        mainThread.removeCallbacks(reconnect)
        mainThread.removeCallbacks(hideAfterSilence)
        socket?.close(NORMAL_CLOSURE_CODE, "Capture stopped")
        socket = null
    }

    // The protocol says to show `hidden` when no display message arrives for 5 s.
    private fun show(display: Display) {
        mainThread.removeCallbacks(hideAfterSilence)
        isStreaming = display != Display.Hidden
        onDisplay(display)
        if (isStreaming) {
            mainThread.postDelayed(hideAfterSilence, SILENCE_TIMEOUT_MILLISECONDS)
        }
    }

    private fun handleDisconnect(closedSocket: WebSocket) {
        if (socket === closedSocket) {
            socket = null
            show(Display.Hidden)
            scheduleReconnect()
        }
    }

    private fun scheduleReconnect() {
        if (isCapturing) {
            mainThread.postDelayed(reconnect, reconnectDelaySeconds * 1_000)
            reconnectDelaySeconds = min(reconnectDelaySeconds * 2, MAX_RECONNECT_DELAY_SECONDS)
        }
    }

    private inner class Listener : WebSocketListener() {
        override fun onOpen(
            webSocket: WebSocket,
            response: Response,
        ) {
            Log.d(TAG, "Connected to ${BuildConfig.LIVE_URL}")
            mainThread.post { reconnectDelaySeconds = INITIAL_RECONNECT_DELAY_SECONDS }
        }

        override fun onMessage(
            webSocket: WebSocket,
            text: String,
        ) {
            val display = Display.parse(text)
            mainThread.post { if (isCapturing) show(display) }
        }

        override fun onClosing(
            webSocket: WebSocket,
            code: Int,
            reason: String,
        ) {
            Log.w(TAG, "Server closed the live socket: $code $reason")
            webSocket.close(NORMAL_CLOSURE_CODE, null)
            mainThread.post { handleDisconnect(webSocket) }
        }

        override fun onFailure(
            webSocket: WebSocket,
            t: Throwable,
            response: Response?,
        ) {
            Log.w(TAG, "Live socket failed", t)
            mainThread.post {
                if (socket === webSocket) onError(t)
                handleDisconnect(webSocket)
            }
        }
    }

    private companion object {
        const val TAG = "LiveConnection"
        const val HEADER_BYTES = 9

        // About half a second of audio: more than this unsent means the network is falling behind.
        const val MAX_UNSENT_BYTES_BEFORE_SCREENSHOT = 16 * 1024L
        const val NORMAL_CLOSURE_CODE = 1000
        const val SILENCE_TIMEOUT_MILLISECONDS = 5_000L
        const val INITIAL_RECONNECT_DELAY_SECONDS = 1L
        const val MAX_RECONNECT_DELAY_SECONDS = 10L
    }
}
