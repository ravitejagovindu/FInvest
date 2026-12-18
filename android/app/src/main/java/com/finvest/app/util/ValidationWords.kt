package com.finvest.app.util

import com.finvest.app.net.Currency
import com.finvest.app.net.ValidationAccount
import com.finvest.app.net.ValidationBaseline
import com.finvest.app.net.ValidationGate
import com.finvest.app.net.Validation
import kotlin.math.ceil

/** Where a strategy stands with its latest validation (statistics design, section 10). */
enum class ValidationState(val word: String) {
    /** Passed for the current settings: a tick in a circle, gain. */
    PASSED("Passed"),

    /** Not passed for the current settings: a cross in a circle, loss. */
    NOT_PASSED("Not passed"),

    /** Passed or not, but for older settings: a clock, warn. */
    OLDER("Validated for older settings"),

    /** Nothing saved: a dash, muted. */
    NONE("Not validated"),
}

/** The words of the Validation card and the strategy status icon. Plain JVM code. */
object ValidationWords {
    const val PASSED = "Passed"

    /** The icon rule: older settings win over the verdict; no validation is NONE. */
    fun state(validation: Validation?): ValidationState = when {
        validation == null -> ValidationState.NONE
        !validation.current -> ValidationState.OLDER
        validation.verdict == PASSED -> ValidationState.PASSED
        else -> ValidationState.NOT_PASSED
    }

    const val JUDGED_ON = "Judged on"
    const val BASELINE_NOT_RUN = "Random baseline · not run"

    /** True when the owner recorded the result by hand (statistics design, section 10a). */
    fun overridden(validation: Validation?): Boolean = validation?.figures?.overridden == true

    /** The chip's words: the verdict, with " · overridden" for a result recorded by hand. */
    fun chip(validation: Validation): String =
        if (overridden(validation)) "${validation.verdict} · overridden" else validation.verdict

    /** An overridden result with no random baseline gate stored shows the muted "not run" row. */
    fun baselineNotRun(validation: Validation): Boolean =
        overridden(validation) && validation.figures?.gates.orEmpty().none { it.gate == "random_baseline" }

    /** The gate's name in plain words; benchmark is the market's benchmark name as written in a sentence ("Nifty"). */
    fun gateName(gate: String, benchmark: String): String = when (gate) {
        "enough_trades" -> "Enough trades"
        "expectancy" -> "Expectancy"
        "profit_factor" -> "Profit factor"
        "max_drawdown" -> "Max drawdown"
        "alpha" -> "Beat $benchmark"
        "random_baseline" -> "Random baseline"
        else -> Format.words(gate)
    }

    /** "<figure> · <mark>": "25 · needs 30", "1.62 · at least 1.3", "beat 93 of 100 · needs 90". */
    fun gateLine(g: ValidationGate, baseline: ValidationBaseline?, currency: Currency, benchmark: String): String {
        val f = g.figure
        return when (g.gate) {
            "enough_trades" -> "${whole(f ?: 0.0)} · needs ${whole(g.mark)}"
            "expectancy" ->
                "${if (f == null) "no trades" else Format.signedMoney(f, currency) + " a trade"} · above ${Format.money(g.mark, currency)}"
            "profit_factor" ->
                "${if (f == null) "no losing trade" else Format.ratio(f)} · at least ${Format.number(g.mark)}"
            "max_drawdown" ->
                "${if (f == null) Format.DASH else Format.plainPct(f)} · no worse than ${Format.limitPct(g.mark)}"
            "alpha" ->
                "${if (f == null) "no $benchmark figure" else Format.pct(f) + " vs $benchmark"} · above ${Format.limitPct(g.mark)}"
            "random_baseline" -> {
                val runs = baseline?.runs ?: 0
                if (baseline == null || runs == 0) {
                    "no random runs · needs ${Format.limitPct(g.mark)}"
                } else {
                    "beat ${baseline.beaten} of $runs · needs ${needed(g.mark, runs)}"
                }
            }
            else -> "${if (f == null) Format.DASH else Format.number(f)} · ${Format.number(g.mark)}"
        }
    }

    /** Runs to beat for a mark in percent: 90% of 100 runs is 90, of 7 runs is 7. */
    fun needed(markPct: Double, runs: Int): Int = ceil(markPct * runs / 100.0 - 1e-9).toInt()

    /** "Validated 10 Dec 2026 · 14:32", or just the date when the time cannot be read. */
    fun validatedAt(at: String?): String {
        if (at.isNullOrBlank()) return "Validated"
        val time = Format.time(at)
        return "Validated ${Format.fullDate(at)}" + if (time != null) " · $time" else ""
    }

    /** A window's dates, "1 Jan 2024 → 3 Dec 2026"; "None" when there is none. */
    fun window(dates: List<String>?): String {
        if (dates.isNullOrEmpty()) return "None"
        val start = Format.fullDate(dates.first())
        val end = Format.fullDate(dates.last())
        return if (start == end) start else "$start → $end"
    }

    /** The reason with its first letter capitalised: "No out-of-sample sessions". */
    fun reason(reason: String?): String? =
        reason?.trim()?.takeIf { it.isNotEmpty() }?.replaceFirstChar { it.uppercaseChar() }

    /** What the validation's accounts had, "Tested with $10,000 · 15 positions · risk per trade 1% · total risk 100% · sector 100%"; null when it was not saved. */
    fun testedWith(account: ValidationAccount?, currency: Currency): String? {
        if (account == null) return null
        return "Tested with ${Format.money(account.startCapital, currency)} · " +
            "${account.maxPositions} ${if (account.maxPositions == 1) "position" else "positions"} · " +
            "risk per trade ${Format.number(account.riskPerTradePct)}% · " +
            "total risk ${Format.number(account.maxTotalRiskPct)}% · " +
            "sector ${Format.number(account.maxSectorPct)}%"
    }

    /** A form number as text, without a trailing ".0": 1000000.0 is "1000000", 0.5 is "0.5". */
    fun plain(value: Double): String = java.math.BigDecimal.valueOf(value).stripTrailingZeros().toPlainString()

    /** The form's fields as the numbers to send, with the new-account form's ranges (numbers above 0, positions 1 or more); null while one is not valid. */
    fun form(capital: String, risk: String, positions: String, totalRisk: String, sector: String): ValidationAccount? {
        fun num(s: String) = s.trim().replace(",", "").toDoubleOrNull()?.takeIf { it.isFinite() && it > 0 }
        val hold = positions.trim().toIntOrNull()?.takeIf { it >= 1 }
        return ValidationAccount(
            startCapital = num(capital) ?: return null,
            riskPerTradePct = num(risk) ?: return null,
            maxPositions = hold ?: return null,
            maxTotalRiskPct = num(totalRisk) ?: return null,
            maxSectorPct = num(sector) ?: return null,
        )
    }

    /** The in-sample figures in one line, for reference. */
    fun inSample(figures: Map<String, Double?>?, currency: Currency, benchmark: String): String {
        if (figures.isNullOrEmpty()) return "In sample, for reference: none"
        val parts = mutableListOf<String>()
        figures["enough_trades"]?.let { parts += "${whole(it)} ${if (whole(it) == "1") "trade" else "trades"}" }
        if ("expectancy" in figures) parts += (figures["expectancy"]?.let { Format.signedMoney(it, currency) + " a trade" } ?: "no trades")
        if ("profit_factor" in figures) parts += "profit factor " + (figures["profit_factor"]?.let { Format.ratio(it) } ?: "with no losing trade")
        figures["max_drawdown"]?.let { parts += "max drawdown " + Format.plainPct(it) }
        if ("alpha" in figures) parts += (figures["alpha"]?.let { Format.pct(it) + " vs $benchmark" } ?: "no $benchmark figure")
        return "In sample, for reference: " + parts.joinToString(" · ")
    }

    private fun whole(value: Double): String = Format.group(Math.round(value).toString())
}
