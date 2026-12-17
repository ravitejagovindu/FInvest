package com.finvest.app.util

/**
 * Block and exit reasons in plain words (phase 9e design, section 8). Codes are matched on their
 * start; anything else reads as the code with underscores as spaces, first letter capitalised.
 * Plain JVM code.
 */
object Reasons {
    private const val RISK = "BLOCKED_BY_RISK"
    private const val SECTOR = "BLOCKED_BY_RISK(sector_"

    /** Codes with fixed words, checked in order on the start of the stored reason. */
    private val FIXED = listOf(
        "BLOCKED_BY_RISK(positions:" to "Maximum holdings reached",
        "BLOCKED_BY_RISK(total_risk:" to "Total risk limit reached",
        "SIZE_ZERO" to "Not enough cash for one share",
        "GAP_UP_TOO_LARGE" to "Opened too far above the signal price",
        "GAP_THROUGH_STOP" to "Opened below the stop",
        "NONPOSITIVE_RISK" to "Price at or below the stop",
        "CORP_ACTION_ON_EXEC_DATE" to "Corporate action on the buy day",
        // The old codes (NOT_EQ_SERIES, NOT_EQ_SERIES_AT_FILL) stay for tickets stored before the rename.
        "NOT_EQ_SERIES" to "Not trading in the normal segment", // also NOT_EQ_SERIES_AT_FILL
        "RESTRICTED_SERIES" to "Not trading in the normal segment", // also RESTRICTED_SERIES_AT_FILL
        "NO_BAR_OR_ALREADY_HELD" to "No price that day, or already held",
        "STOP_HIT" to "Stop hit",
        "NOT_PICKED" to "Not picked at review",
        "SYMBOL_NO_BARS" to "No prices for a long time",
    )

    /** The stored reason in plain words; "" for none. */
    fun words(stored: String?): String {
        val code = stored?.trim().orEmpty()
        if (code.isEmpty()) return ""
        if (code.startsWith(SECTOR)) return "Sector limit reached (${sector(code)})"
        FIXED.firstOrNull { code.startsWith(it.first) }?.let { return it.second }
        if (code.startsWith(RISK)) return "Risk limit reached"
        return Format.words(code)
    }

    /**
     * The sector name as stored, from BLOCKED_BY_RISK(sector_<S>:<figures>). The name itself may
     * hold a colon (UNMAPPED:<symbol>), so the figures start after the last colon.
     */
    private fun sector(code: String): String {
        val rest = code.removePrefix(SECTOR).removeSuffix(")")
        return if (':' in rest) rest.substringBeforeLast(':') else rest
    }
}
