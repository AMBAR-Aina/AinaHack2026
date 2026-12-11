package com.ainahack.app

import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

object FactCheckClient {
    private const val AUDIO_FACT_CHECK_URL = "https://ainahack2026.vercel.app/v1/fact-checks/audio"
    private const val CONNECT_TIMEOUT_MILLISECONDS = 15_000
    private const val READ_TIMEOUT_MILLISECONDS = 60_000

    fun checkAudio(wavFile: File): FactCheck {
        val boundary = "AinaHack${System.nanoTime()}"
        val connection = URL(AUDIO_FACT_CHECK_URL).openConnection() as HttpURLConnection
        connection.requestMethod = "POST"
        connection.doOutput = true
        connection.connectTimeout = CONNECT_TIMEOUT_MILLISECONDS
        connection.readTimeout = READ_TIMEOUT_MILLISECONDS
        connection.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        connection.outputStream.use { output ->
            output.write(
                ("--$boundary\r\n" +
                    "Content-Disposition: form-data; name=\"audio\"; filename=\"${wavFile.name}\"\r\n" +
                    "Content-Type: audio/wav\r\n\r\n").toByteArray(),
            )
            wavFile.inputStream().use { it.copyTo(output) }
            output.write("\r\n--$boundary--\r\n".toByteArray())
        }
        val statusCode = connection.responseCode
        check(statusCode == HttpURLConnection.HTTP_OK) {
            "HTTP $statusCode: ${connection.errorStream.bufferedReader().readText()}"
        }
        return parseFactCheck(connection.inputStream.bufferedReader().readText())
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
                )
            },
        )
    }
}
