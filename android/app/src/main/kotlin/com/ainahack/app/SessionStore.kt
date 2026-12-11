package com.ainahack.app

import android.content.Context
import android.content.SharedPreferences

object SessionStore {
    private const val PREFERENCES_NAME = "session"
    private const val REFRESH_MARGIN_SECONDS = 60
    private const val ACCESS_TOKEN = "access_token"
    private const val REFRESH_TOKEN = "refresh_token"
    private const val EXPIRES_AT = "expires_at"
    private const val EMAIL = "email"

    fun load(context: Context): Session? {
        val preferences = preferences(context)
        val accessToken = preferences.getString(ACCESS_TOKEN, null)
        val refreshToken = preferences.getString(REFRESH_TOKEN, null)
        val email = preferences.getString(EMAIL, null)
        return if (accessToken != null && refreshToken != null && email != null) {
            Session(accessToken, refreshToken, preferences.getLong(EXPIRES_AT, 0), email)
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
            .putString(EMAIL, session.email)
            .apply()
    }

    fun clear(context: Context) {
        preferences(context).edit().clear().apply()
    }

    // Blocks on the network when the token is about to expire: call it off the main thread.
    @Synchronized
    fun freshAccessToken(context: Context): String {
        val session = checkNotNull(load(context)) { "Not signed in" }
        val isExpiring = session.expiresAtEpochSeconds - System.currentTimeMillis() / 1000 < REFRESH_MARGIN_SECONDS
        return if (isExpiring) {
            AuthClient.refresh(session.refreshToken).also { save(context, it) }.accessToken
        } else {
            session.accessToken
        }
    }

    private fun preferences(context: Context): SharedPreferences = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)
}
