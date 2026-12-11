package com.ainahack.app

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.time.OffsetDateTime

data class Session(
    val accessToken: String,
    val refreshToken: String,
    val expiresAtEpochSeconds: Long,
    val email: String,
)

object AuthClient {
    private const val BACKEND_URL = "https://ainahack2026.vercel.app"
    private const val CONNECT_TIMEOUT_MILLISECONDS = 15_000
    private const val READ_TIMEOUT_MILLISECONDS = 20_000

    fun signIn(
        email: String,
        password: String,
    ): Session = postForSession("/v1/auth/sign-in", JSONObject().put("email", email).put("password", password))

    fun refresh(refreshToken: String): Session = postForSession("/v1/auth/refresh", JSONObject().put("refresh_token", refreshToken))

    private fun postForSession(
        path: String,
        body: JSONObject,
    ): Session {
        val connection = URL("$BACKEND_URL$path").openConnection() as HttpURLConnection
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.connectTimeout = CONNECT_TIMEOUT_MILLISECONDS
        connection.readTimeout = READ_TIMEOUT_MILLISECONDS
        connection.setRequestProperty("Content-Type", "application/json")
        connection.outputStream.use { it.write(body.toString().toByteArray()) }
        val statusCode = connection.responseCode
        check(statusCode == HttpURLConnection.HTTP_OK) {
            errorDetail(statusCode, connection.errorStream.bufferedReader().readText())
        }
        return parseSession(connection.inputStream.bufferedReader().readText())
    }

    private fun errorDetail(
        statusCode: Int,
        body: String,
    ): String = JSONObject(body).optString("detail").ifEmpty { "HTTP $statusCode" }

    private fun parseSession(json: String): Session {
        val session = JSONObject(json)
        return Session(
            accessToken = session.getString("access_token"),
            refreshToken = session.getString("refresh_token"),
            expiresAtEpochSeconds = OffsetDateTime.parse(session.getString("expires_at")).toEpochSecond(),
            email = session.getJSONObject("user").getString("email"),
        )
    }
}
