package com.finvest.app.util

import com.finvest.app.net.SetupAction
import com.finvest.app.net.SetupJob
import com.finvest.app.net.SetupName
import com.finvest.app.net.SetupResult

/** The Market setup page's words. Plain JVM code. */
object SetupWords {
    const val CREATE = "create"
    const val FILL = "fill"
    const val COPY = "copy"

    /** The button and heading of an action. */
    fun title(action: String?): String = when (action) {
        CREATE -> "Create data"
        FILL -> "Fill history"
        COPY -> "Copy to backtest"
        else -> "Setup"
    }

    /** "3 of 12", or "" while the total is not known. */
    fun fraction(job: SetupJob): String = if (job.total > 0) "${job.done} of ${job.total}" else ""

    /** 0..1 for a bar, or null while the total is not known. */
    fun share(job: SetupJob): Float? =
        if (job.total > 0) (job.done.toFloat() / job.total).coerceIn(0f, 1f) else null

    /** Whether a result ended well: it finished with exit code 0. */
    fun ok(result: SetupResult): Boolean = result.finished != null && result.exitCode == 0

    /** The result's heading, e.g. "Fill history done" or "Copy to backtest failed". */
    fun heading(result: SetupResult): String = when {
        result.finished == null -> "${title(result.action)} stopped"
        ok(result) -> "${title(result.action)} done"
        else -> "${title(result.action)} failed"
    }

    /** A list of days as text: the short dates, or "none". */
    fun days(days: List<String>): String =
        if (days.isEmpty()) "None" else days.joinToString(", ") { Format.shortDate(it) }

    /** A stored timestamp (2026-12-12T14:57:03) as "12 Dec 2026 · 14:57"-style text: the short date and the time; a dash when null. */
    fun stamp(timestamp: String?): String {
        if (timestamp == null) return Format.DASH
        val time = Format.time(timestamp)
        return Format.shortDate(timestamp.take(10)) + (if (time != null) " · $time" else "")
    }

    /** A known name as a chip: the name and what it has, e.g. "india · enabled · source · data". */
    fun nameChip(item: SetupName): String =
        (listOf(item.name) + listOfNotNull(
            "enabled".takeIf { item.enabled },
            "source".takeIf { item.hasSource },
            "data".takeIf { item.hasData },
        )).joinToString(" · ")

    /** What was typed as a market name: trimmed, in lower case. */
    fun typedName(text: String): String = text.trim().lowercase()

    /** The core's words under a disabled button; null when the action is allowed. */
    fun whyNot(action: SetupAction): String? = if (action.allowed) null else action.reason?.text

    /** The confirm text of Copy to backtest. */
    fun copyWarning(marketLabel: String): String =
        "This replaces the $marketLabel backtest price data with a copy of the live price data."

    /** Fill needs both dates, the start not after the end (ISO dates compare as text). */
    fun datesOk(from: String?, to: String?): Boolean = from != null && to != null && from <= to
}
