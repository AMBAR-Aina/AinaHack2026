package com.ainahack.app

import android.content.Context
import android.content.SharedPreferences
import android.util.Base64
import java.security.SecureRandom

object SessionStore {
    private const val PREFERENCES_NAME = "session"
    private const val REFRESH_MARGIN_SECONDS = 60
    private const val ACCESS_TOKEN = "access_token"
    private const val REFRESH_TOKEN = "refresh_token"
    private const val EXPIRES_AT = "expires_at"
    private const val GOOGLE_CODE_VERIFIER = "google_code_verifier"
    private const val CODE_VERIFIER_BYTES = 32
    private const val UNAUTHORIZED = 401

    fun load(context: Context): Session? {
        val preferences = preferences(context)
        val accessToken = preferences.getString(ACCESS_TOKEN, null)
        val refreshToken = preferences.getString(REFRESH_TOKEN, null)
        return if (accessToken != null && refreshToken != null) {
            Session(accessToken, refreshToken, preferences.getLong(EXPIRES_AT, 0))
        } else {
            null
        }
    }

    fun save(
        context: Context,
        session: Session,
    ) {
        preferences(context)
            .edit()
            .putString(ACCESS_TOKEN, session.accessToken)
            .putString(REFRESH_TOKEN, session.refreshToken)
            .putLong(EXPIRES_AT, session.expiresAtEpochSeconds)
            .apply()
    }

    fun newGoogleCodeVerifier(context: Context): String {
        val bytes = ByteArray(CODE_VERIFIER_BYTES).also { SecureRandom().nextBytes(it) }
        val codeVerifier = Base64.encodeToString(bytes, Base64.URL_SAFE or Base64.NO_PADDING or Base64.NO_WRAP)
        preferences(context).edit().putString(GOOGLE_CODE_VERIFIER, codeVerifier).apply()
        return codeVerifier
    }

    fun takeGoogleCodeVerifier(context: Context): String? {
        val preferences = preferences(context)
        val codeVerifier = preferences.getString(GOOGLE_CODE_VERIFIER, null)
        preferences.edit().remove(GOOGLE_CODE_VERIFIER).apply()
        return codeVerifier
    }

    @Synchronized
    fun freshAccessToken(context: Context): String {
        val session = checkNotNull(load(context)) { "Not signed in" }
        val isExpiring = session.expiresAtEpochSeconds - System.currentTimeMillis() / 1000 < REFRESH_MARGIN_SECONDS
        return if (isExpiring) refreshed(context, session).accessToken else session.accessToken
    }

    private fun refreshed(
        context: Context,
        session: Session,
    ): Session =
        try {
            Api.refresh(session.refreshToken).also { save(context, it) }
        } catch (error: ApiError) {
            if (error.status == UNAUTHORIZED) signOut(context)
            throw error
        }

    fun signOut(context: Context) {
        preferences(context).edit().clear().apply()
    }

    private fun preferences(context: Context): SharedPreferences = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)
}
