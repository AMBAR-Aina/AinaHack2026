package com.ainahack.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class Script(
    val id: String,
    val folder: String,
    val text: String,
    val updatedAtMillis: Long,
) {
    val title: String get() = text.trim().lineSequence().first()

    val preview: String get() = text.trim().substringAfter('\n', "").trim()
}

// The creator's folders and scripts, kept on the phone. The first launch starts with example
// folders and scripts for a few video ideas.
class ScriptLibrary(
    context: Context,
) {
    private val preferences = context.getSharedPreferences(PREFERENCES_NAME, Context.MODE_PRIVATE)

    var folders: List<String> = emptyList()
        private set

    var scripts: List<Script> = emptyList()
        private set

    init {
        val stored = preferences.getString(LIBRARY_KEY, null)
        if (stored != null) {
            val library = JSONObject(stored)
            folders = library.getJSONArray("folders").let { array -> List(array.length()) { array.getString(it) } }
            scripts =
                library.getJSONArray("scripts").let { array ->
                    List(array.length()) {
                        val script = array.getJSONObject(it)
                        Script(script.getString("id"), script.getString("folder"), script.getString("text"), script.getLong("updated_at"))
                    }
                }
        } else {
            folders = EXAMPLES.map { it.first }.distinct()
            scripts = EXAMPLES.mapIndexed { order, (folder, text) -> Script(UUID.randomUUID().toString(), folder, text, order.toLong()) }
            persist()
        }
    }

    fun create(folder: String): Script {
        val script = Script(UUID.randomUUID().toString(), folder, "", System.currentTimeMillis())
        scripts = scripts + script
        persist()
        return script
    }

    fun update(
        id: String,
        text: String,
    ) {
        scripts = scripts.map { if (it.id == id) it.copy(text = text, updatedAtMillis = System.currentTimeMillis()) else it }
        persist()
    }

    fun delete(id: String) {
        scripts = scripts.filter { it.id != id }
        persist()
    }

    fun addFolder(name: String) {
        if (name !in folders) {
            folders = folders + name
            persist()
        }
    }

    fun script(id: String): Script = scripts.first { it.id == id }

    private fun persist() {
        val library =
            JSONObject()
                .put("folders", JSONArray(folders))
                .put(
                    "scripts",
                    JSONArray(
                        scripts.map {
                            JSONObject()
                                .put(
                                    "id",
                                    it.id,
                                ).put("folder", it.folder)
                                .put("text", it.text)
                                .put("updated_at", it.updatedAtMillis)
                        },
                    ),
                )
        preferences.edit().putString(LIBRARY_KEY, library.toString()).apply()
    }

    private companion object {
        const val PREFERENCES_NAME = "studio"
        const val LIBRARY_KEY = "library"
        val EXAMPLES =
            listOf(
                "Ciència" to
                    "Mites del cos humà\nNomés fem servir el 10% del cervell. Els humans tenim cinc sentits. " +
                    "L'aigua bull a 100 graus al nivell del mar.",
                "Ciència" to
                    "La Lluna\nLa Lluna és a uns 384.000 quilòmetres de la Terra. " +
                    "Neil Armstrong va trepitjar la Lluna el 1969. La Lluna té llum pròpia.",
                "Història" to
                    "Barcelona 92\nBarcelona va acollir els Jocs Olímpics el 1992. " +
                    "Antoni Gaudí va acabar la Sagrada Família el 1926.",
                "Història" to "La Diada\nLa Diada commemora la caiguda de Barcelona el 1714. La Diada se celebra l'11 de setembre.",
                "Actualitat" to
                    "El català avui\nEl català el parlen més de 10 milions de persones. " +
                    "El català és llengua oficial de la Unió Europea.",
            )
    }
}
