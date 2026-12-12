package com.ainahack.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class Script(
    val id: String,
    val title: String,
    val text: String,
    val updatedAtMillis: Long,
) {
    val isBlank: Boolean get() = title.isBlank() && text.isBlank()
}

// The creator's scripts, kept on the phone. The first launch starts with example scripts for a few
// video ideas.
class ScriptLibrary(
    context: Context,
) {
    private val preferences = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)

    var scripts: List<Script> = emptyList()
        private set

    init {
        val stored = preferences.getString(SCRIPTS_KEY, null)
        if (stored != null) {
            val array = JSONArray(stored)
            scripts =
                List(array.length()) {
                    val script = array.getJSONObject(it)
                    Script(script.getString("id"), script.getString("title"), script.getString("text"), script.getLong("updated_at"))
                }
        } else {
            scripts = EXAMPLES.mapIndexed { order, (title, text) -> Script(UUID.randomUUID().toString(), title, text, order.toLong()) }
            persist()
        }
    }

    fun create(): Script {
        val script = Script(UUID.randomUUID().toString(), "", "", System.currentTimeMillis())
        scripts = scripts + script
        persist()
        return script
    }

    fun update(script: Script) {
        scripts = scripts.map { if (it.id == script.id) script.copy(updatedAtMillis = System.currentTimeMillis()) else it }
        persist()
    }

    fun delete(id: String) {
        scripts = scripts.filter { it.id != id }
        persist()
    }

    fun script(id: String): Script = scripts.first { it.id == id }

    private fun persist() {
        val array =
            JSONArray(
                scripts.map {
                    JSONObject()
                        .put("id", it.id)
                        .put("title", it.title)
                        .put("text", it.text)
                        .put("updated_at", it.updatedAtMillis)
                },
            )
        preferences.edit().putString(SCRIPTS_KEY, array.toString()).apply()
    }

    private companion object {
        const val PREFERENCES_NAME = "studio"
        const val SCRIPTS_KEY = "scripts"
        val EXAMPLES =
            listOf(
                "Mites del cos humà" to
                    "Només fem servir el 10% del cervell. Els humans tenim cinc sentits. " +
                    "L'aigua bull a 100 graus al nivell del mar.",
                "La Lluna" to
                    "La Lluna és a uns 384.000 quilòmetres de la Terra. " +
                    "Neil Armstrong va trepitjar la Lluna el 1969. La Lluna té llum pròpia.",
                "Barcelona 92" to
                    "Barcelona va acollir els Jocs Olímpics el 1992. " +
                    "Antoni Gaudí va acabar la Sagrada Família el 1926.",
                "La Diada" to "La Diada commemora la caiguda de Barcelona el 1714. La Diada se celebra l'11 de setembre.",
                "El català avui" to
                    "El català el parlen més de 10 milions de persones. " +
                    "El català és llengua oficial de la Unió Europea.",
            )
    }
}
