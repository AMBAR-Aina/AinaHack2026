package com.ainahack.app

import android.net.Uri
import android.util.Base64
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.security.MessageDigest
import java.time.OffsetDateTime
import java.util.concurrent.TimeUnit

class ApiError(
    val status: Int,
    body: String,
) : IOException("HTTP $status: $body")

data class Session(
    val accessToken: String,
    val refreshToken: String,
    val expiresAtEpochSeconds: Long,
)

sealed interface GoogleRedirect {
    data class Approved(
        val authCode: String,
    ) : GoogleRedirect

    object Rejected : GoogleRedirect
}

object Api {
    private const val API_URL = "https://ainahack2026-iota.vercel.app/v1"
    private const val GOOGLE_REDIRECT_URL = "fals://auth"
    private const val HISTORY_LIMIT = 100
    private const val CONNECT_TIMEOUT_SECONDS = 15L
    private const val READ_TIMEOUT_SECONDS = 60L
    private val jsonType = "application/json".toMediaType()
    private val client =
        OkHttpClient
            .Builder()
            .connectTimeout(CONNECT_TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .readTimeout(READ_TIMEOUT_SECONDS, TimeUnit.SECONDS)
            .build()

    fun googleSignInUri(codeVerifier: String): Uri =
        Uri
            .parse("$API_URL/auth/google")
            .buildUpon()
            .appendQueryParameter("redirect_to", GOOGLE_REDIRECT_URL)
            .appendQueryParameter("code_challenge", codeChallenge(codeVerifier))
            .build()

    fun parseGoogleRedirect(redirect: Uri): GoogleRedirect {
        val authCode = redirect.getQueryParameter("code")
        return if (authCode.isNullOrBlank()) GoogleRedirect.Rejected else GoogleRedirect.Approved(authCode)
    }

    fun exchangeGoogleCode(
        authCode: String,
        codeVerifier: String,
    ): Session =
        parseSession(
            send(post("auth/google/session", JSONObject().put("auth_code", authCode).put("code_verifier", codeVerifier))),
        )

    private fun codeChallenge(codeVerifier: String): String =
        Base64.encodeToString(
            MessageDigest.getInstance("SHA-256").digest(codeVerifier.toByteArray()),
            Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP,
        )

    fun refresh(refreshToken: String): Session = parseSession(send(post("auth/refresh", JSONObject().put("refresh_token", refreshToken))))

    fun transcribe(wav: ByteArray): String {
        val body =
            MultipartBody
                .Builder()
                .setType(MultipartBody.FORM)
                .addFormDataPart("audio", "phrase.wav", wav.toRequestBody("audio/wav".toMediaType()))
                .build()
        return JSONObject(send(Request.Builder().url("$API_URL/transcriptions").post(body))).getString("text")
    }

    fun checkText(
        text: String,
        accessToken: String,
    ): List<Claim> {
        val request = post("fact-checks", JSONObject().put("text", text).put("fast", true).put("fast_gate", true))
        return parseClaims(JSONObject(send(request.header("Authorization", "Bearer $accessToken"))).getJSONArray("claims"))
    }

    fun history(accessToken: String): List<StoredFactCheck> {
        val url =
            "$API_URL/fact-checks"
                .toHttpUrl()
                .newBuilder()
                .addQueryParameter("limit", HISTORY_LIMIT.toString())
                .build()
        val checks =
            JSONObject(send(Request.Builder().url(url).header("Authorization", "Bearer $accessToken")))
                .getJSONArray("checks")
        return (0 until checks.length()).map { index ->
            val check = checks.getJSONObject(index)
            StoredFactCheck(
                inputText = check.getString("input_text"),
                createdAt = OffsetDateTime.parse(check.getString("created_at")),
                claims = parseClaims(check.getJSONArray("claims")),
            )
        }
    }

    private fun post(
        path: String,
        body: JSONObject,
    ): Request.Builder = Request.Builder().url("$API_URL/$path").post(body.toString().toRequestBody(jsonType))

    private fun send(request: Request.Builder): String =
        client.newCall(request.build()).execute().use { response ->
            val text = checkNotNull(response.body).string()
            if (response.isSuccessful) text else throw ApiError(response.code, text)
        }

    private fun parseSession(json: String): Session {
        val session = JSONObject(json)
        return Session(
            accessToken = session.getString("access_token"),
            refreshToken = session.getString("refresh_token"),
            expiresAtEpochSeconds = OffsetDateTime.parse(session.getString("expires_at")).toEpochSecond(),
        )
    }

    private fun parseClaims(claims: JSONArray): List<Claim> =
        (0 until claims.length()).map { index ->
            val claim = claims.getJSONObject(index)
            Claim(
                text = claim.getString("text"),
                verdict = Verdict.parse(claim.getString("verdict")),
                reason = claim.getString("reason"),
                sources = parseWebSources(claim.getJSONArray("sources")),
            )
        }
}

fun parseWebSources(sources: JSONArray): List<Source> =
    (0 until sources.length()).mapNotNull { index ->
        val source = sources.getJSONObject(index)
        val url = Uri.parse(source.getString("url"))
        val host = url.host
        if (url.scheme in WEB_SCHEMES &&
            host != null
        ) {
            Source(source.getString("title"), url.toString(), host, source.optString("quote"))
        } else {
            null
        }
    }

private val WEB_SCHEMES = setOf("http", "https")
