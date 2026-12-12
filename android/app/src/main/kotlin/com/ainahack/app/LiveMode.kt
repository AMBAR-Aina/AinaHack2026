package com.ainahack.app

import android.content.Context
import android.content.SharedPreferences

enum class LiveMode(
    val wireName: String,
) {
    TAP("tap"),
    AUTO("auto"),
    ;

    companion object {
        private const val PREFERENCES_NAME = "live_settings"
        private const val MODE_KEY = "mode"

        fun load(context: Context): LiveMode {
            val stored = preferences(context).getString(MODE_KEY, TAP.wireName)
            return entries.first { it.wireName == stored }
        }

        fun save(
            context: Context,
            mode: LiveMode,
        ) {
            preferences(context).edit().putString(MODE_KEY, mode.wireName).apply()
        }

        private fun preferences(context: Context): SharedPreferences = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)
    }
}
