// SPDX-License-Identifier: GPL-3.0-or-later
package org.libercanticorum.core

/**
 * Mały, ostrożny czytnik JSON (manifest paczki). Bez bibliotek zewnętrznych, żeby rdzeń działał tak samo
 * na Androidzie i na komputerze (testy). Ograniczenia: głębokość, długość tekstu – ochrona przed uszkodzonym plikiem.
 * Wynik: Map<String, Any?>, List<Any?>, String, Long, Double, Boolean albo null.
 */
class JsonException(msg: String) : Exception(msg)

object Json {
    /** Zapis wartości (mapa, lista, tekst, liczba, prawda/fałsz, null) jako JSON. */
    fun pisz(v: Any?): String = StringBuilder().also { pisz(it, v) }.toString()

    private fun pisz(sb: StringBuilder, v: Any?) {
        when (v) {
            null -> sb.append("null")
            is String -> sb.append(Moje.jsonStr(v))
            is Boolean -> sb.append(v)
            is Int, is Long -> sb.append(v)
            is Number -> v.toDouble().let { d -> if (d.isFinite()) { if (d == Math.floor(d) && kotlin.math.abs(d) < 1e15) sb.append(d.toLong()) else sb.append(d) } else sb.append("null") }
            is Map<*, *> -> { sb.append('{'); var first = true
                for ((k, x) in v) { if (!first) sb.append(", "); first = false; sb.append(Moje.jsonStr(k.toString())).append(": "); pisz(sb, x) }
                sb.append('}') }
            is List<*> -> { sb.append('['); v.forEachIndexed { i, x -> if (i > 0) sb.append(", "); pisz(sb, x) }; sb.append(']') }
            else -> sb.append(Moje.jsonStr(v.toString()))
        }
    }

    private const val MAX_DEPTH = 64

    fun parse(text: String): Any? {
        val p = Parser(text)
        p.ws()
        val v = p.value(0)
        p.ws()
        if (p.i != text.length) throw JsonException("Nadmiarowe znaki po końcu danych (pozycja ${p.i})")
        return v
    }

    private class Parser(val s: String) {
        var i = 0

        fun ws() {
            while (i < s.length && (s[i] == ' ' || s[i] == '\n' || s[i] == '\r' || s[i] == '\t')) i++
        }

        fun value(depth: Int): Any? {
            if (depth > MAX_DEPTH) throw JsonException("Za głęboko zagnieżdżone dane")
            if (i >= s.length) throw JsonException("Nieoczekiwany koniec danych")
            return when (s[i]) {
                '{' -> obj(depth)
                '[' -> arr(depth)
                '"' -> str()
                't' -> lit("true", true)
                'f' -> lit("false", false)
                'n' -> lit("null", null)
                else -> num()
            }
        }

        private fun lit(word: String, v: Any?): Any? {
            if (!s.startsWith(word, i)) throw JsonException("Błędna wartość (pozycja $i)")
            i += word.length
            return v
        }

        private fun obj(depth: Int): Map<String, Any?> {
            val out = LinkedHashMap<String, Any?>()
            i++
            ws()
            if (i < s.length && s[i] == '}') { i++; return out }
            while (true) {
                ws()
                if (i >= s.length || s[i] != '"') throw JsonException("Oczekiwano nazwy pola (pozycja $i)")
                val k = str()
                ws()
                if (i >= s.length || s[i] != ':') throw JsonException("Oczekiwano „:” (pozycja $i)")
                i++
                ws()
                out[k] = value(depth + 1)
                ws()
                if (i >= s.length) throw JsonException("Nieoczekiwany koniec obiektu")
                if (s[i] == ',') { i++; continue }
                if (s[i] == '}') { i++; return out }
                throw JsonException("Oczekiwano „,” albo „}” (pozycja $i)")
            }
        }

        private fun arr(depth: Int): List<Any?> {
            val out = ArrayList<Any?>()
            i++
            ws()
            if (i < s.length && s[i] == ']') { i++; return out }
            while (true) {
                ws()
                out.add(value(depth + 1))
                ws()
                if (i >= s.length) throw JsonException("Nieoczekiwany koniec listy")
                if (s[i] == ',') { i++; continue }
                if (s[i] == ']') { i++; return out }
                throw JsonException("Oczekiwano „,” albo „]” (pozycja $i)")
            }
        }

        private fun str(): String {
            val sb = StringBuilder()
            i++
            while (true) {
                if (i >= s.length) throw JsonException("Niezakończony tekst")
                val c = s[i++]
                when (c) {
                    '"' -> return sb.toString()
                    '\\' -> {
                        if (i >= s.length) throw JsonException("Niezakończony tekst")
                        when (val e = s[i++]) {
                            '"' -> sb.append('"')
                            '\\' -> sb.append('\\')
                            '/' -> sb.append('/')
                            'b' -> sb.append('\b')
                            'f' -> sb.append('\u000C')
                            'n' -> sb.append('\n')
                            'r' -> sb.append('\r')
                            't' -> sb.append('\t')
                            'u' -> {
                                if (i + 4 > s.length) throw JsonException("Błędny znak \\u")
                                val code = s.substring(i, i + 4).toIntOrNull(16) ?: throw JsonException("Błędny znak \\u")
                                sb.append(code.toChar())
                                i += 4
                            }
                            else -> throw JsonException("Błędna sekwencja \\$e")
                        }
                    }
                    else -> sb.append(c)
                }
            }
        }

        private fun num(): Any {
            val start = i
            if (i < s.length && (s[i] == '-' || s[i] == '+')) i++
            while (i < s.length && (s[i].isDigit() || s[i] == '.' || s[i] == 'e' || s[i] == 'E' || s[i] == '-' || s[i] == '+')) i++
            val t = s.substring(start, i)
            if (t.isEmpty()) throw JsonException("Błędna wartość (pozycja $start)")
            return t.toLongOrNull() ?: t.toDoubleOrNull() ?: throw JsonException("Błędna liczba „$t”")
        }
    }
}

// wygodne odczyty z Map/List (manifest z obcego źródła – zawsze z domyślną wartością)
@Suppress("UNCHECKED_CAST")
fun Any?.obj(): Map<String, Any?> = this as? Map<String, Any?> ?: emptyMap()
fun Any?.list(): List<Any?> = this as? List<Any?> ?: emptyList()
fun Any?.text(max: Int = 2_000_000): String = ((this as? String) ?: "").take(max)
fun Any?.int(): Int? = when (this) {
    is Long -> if (this in Int.MIN_VALUE..Int.MAX_VALUE) this.toInt() else null
    is Double -> if (this % 1.0 == 0.0 && this >= Int.MIN_VALUE && this <= Int.MAX_VALUE) this.toInt() else null
    else -> null
}
