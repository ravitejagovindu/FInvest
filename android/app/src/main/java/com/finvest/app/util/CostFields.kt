package com.finvest.app.util

import com.finvest.app.net.Market
import java.math.BigDecimal

/** The New account Costs step: a market's cost values as editable text, and back. Plain Kotlin. */
object CostFields {
    /** One cost to edit: its key, label, the unit shown beside the field, and whether it is a percentage. */
    data class Field(val key: String, val label: String, val unit: String, val percent: Boolean)

    /** The market's cost fields, in its order; money fields show the market's currency symbol. */
    fun fields(market: Market): List<Field> = market.costFields.map {
        val percent = it.unit == "pct"
        Field(it.key, it.label, if (percent) "%" else market.currency.symbol, percent)
    }

    /** A value as typed text, without trailing zeros or an exponent: 0.0001, 18, 15.34. */
    fun text(value: Double): String = BigDecimal(value.toString()).stripTrailingZeros().toPlainString()

    /** The defaults as typed texts, one per field; empty for a key the defaults lack. */
    fun texts(defaults: Map<String, Double>, fields: List<Field>): List<String> =
        fields.map { f -> defaults[f.key]?.let(::text).orEmpty() }

    /** The typed value, or null when it is not a number of 0 or more (at most 100 for a percentage). */
    fun parse(text: String, field: Field): Double? {
        val v = text.trim().replace(",", "").toDoubleOrNull() ?: return null
        if (v.isNaN() || v.isInfinite() || v < 0 || (field.percent && v > 100)) return null
        return v
    }

    /** The typed texts as a map of cost key to value, or null when any is not valid. */
    fun costs(texts: List<String>, fields: List<Field>): Map<String, Double>? {
        if (texts.size != fields.size) return null
        val result = LinkedHashMap<String, Double>()
        fields.forEachIndexed { i, f -> result[f.key] = parse(texts[i], f) ?: return null }
        return result
    }

    /** How many values differ from the defaults. */
    fun changed(chosen: Map<String, Double>, defaults: Map<String, Double>, fields: List<Field>): Int =
        fields.count { chosen[it.key] != defaults[it.key] }
}
