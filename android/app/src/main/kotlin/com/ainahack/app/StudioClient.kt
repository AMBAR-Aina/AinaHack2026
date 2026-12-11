package com.ainahack.app

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

// Studio's HTTP calls: transcribe one spoken phrase, then fact-check its text.
object StudioClient {
    private const val API_URL = "https://ainahack2026.vercel.app/v1"
    private val client =
        OkHttpClient
            .Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .build()

    fun transcribe(wav: ByteArray): String {
        val body =
            MultipartBody
                .Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("audio", "phrase.wav", wav.toRequestBody("audio/wav".toMediaType()))
                .build()
        return JSONObject(post("$API_URL/transcriptions", body)).getString("text")
    }

    // `fast` and `fast_gate` are what backend asks live screens to send (docs/MESSAGES.md).
    fun checkText(
        text: String,
        accessToken: String,
    ): FactCheck {
        val request = JSONObject().put("text", text).put("fast", true).put("fast_gate", true)
        val body = request.toString().toRequestBody("application/json".toMediaType())
        return parseFactCheck(post("$API_URL/fact-checks", body, accessToken))
    }

    private fun post(
        url: String,
        body: RequestBody,
        accessToken: String? = null,
    ): String {
        val request = Request.Builder().url(url).post(body)
        if (accessToken != null) {
            request.header("Authorization", "Bearer $accessToken")
        }
        return client.newCall(request.build()).execute().use { response ->
            val text = checkNotNull(response.body).string()
            check(response.isSuccessful) { "HTTP ${response.code}: $text" }
            text
        }
    }

    private fun parseFactCheck(json: String): FactCheck {
        val claims = JSONObject(json).getJSONArray("claims")
        return FactCheck(
            (0 until claims.length()).map { index ->
                val claim = claims.getJSONObject(index)
                Claim(
                    text = claim.getString("text"),
                    verdict = Verdict.valueOf(claim.getString("verdict").uppercase()),
                    reason = claim.getString("reason"),
                    suggestedRewrite = claim.getString("suggested_rewrite"),
                    sources = parseSources(claim.getJSONArray("sources")),
                )
            },
        )
    }

    private fun parseSources(sources: JSONArray): List<Source> =
        (0 until sources.length()).map { index ->
            val source = sources.getJSONObject(index)
            Source(title = source.getString("title"), url = source.getString("url"))
        }
}
