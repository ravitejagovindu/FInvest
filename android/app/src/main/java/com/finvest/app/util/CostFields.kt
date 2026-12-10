package com.finvest.app.util

import com.finvest.app.net.Costs
import java.math.BigDecimal

/** The New account Costs step: the eight cost values as editable text, and back. Plain Kotlin. */
object CostFields {
    data class Field(val label: String, val unit: String, val percent: Boolean)

    /** In the order of the config's [costs] section. */
    val FIELDS = listOf(
        Field("Transaction tax on buys", "%", true),
        Field("Transaction tax on sells", "%", true),
        Field("Stamp duty on buys", "%", true),
        Field("Exchange charge", "%", true),
        Field("SEBI fee", "%", true),
        Field("GST on charges", "%", true),
        Field("Depository charge per sell", Format.RUPEE, false),
        Field("Brokerage per order", Format.RUPEE, false),
    )

    fun values(costs: Costs): List<Double> = listOf(
        costs.sttBuyPct,
        costs.sttSellPct,
        costs.stampDutyBuyPct,
        costs.exchangeTxnPct,
        costs.sebiFeePct,
        costs.gstPct,
        costs.dpChargePerSellInr,
        costs.brokeragePerOrderInr,
    )

    /** A value as typed text, without trailing zeros or an exponent: 0.0001, 18, 15.34. */
    fun text(value: Double): String = BigDecimal(value.toString()).stripTrailingZeros().toPlainString()

    fun texts(costs: Costs): List<String> = values(costs).map(::text)

    /** The typed value, or null when it is not a number of 0 or more (at most 100 for a percentage). */
    fun parse(text: String, field: Field): Double? {
        val v = text.trim().replace(",", "").toDoubleOrNull() ?: return null
        if (v.isNaN() || v.isInfinite() || v < 0 || (field.percent && v > 100)) return null
        return v
    }

    /** The eight typed texts as Costs, or null when any is not valid. */
    fun costs(texts: List<String>): Costs? {
        if (texts.size != FIELDS.size) return null
        val v = texts.mapIndexed { i, t -> parse(t, FIELDS[i]) ?: return null }
        return Costs(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7])
    }

    /** How many values differ from the defaults. */
    fun changed(chosen: Costs, defaults: Costs): Int =
        values(chosen).zip(values(defaults)).count { (a, b) -> a != b }
}
