package com.finvest.app.util

import com.finvest.app.net.Jobs
import com.finvest.app.net.Position

/** The surveillance chip and the Market sync warning. Plain JVM code. */
object SurveillanceWords {
    /** The information chip on a held position that is on an NSE surveillance list. */
    const val CHIP = "Under surveillance"

    /** Whether a position shows the chip. */
    fun showChip(p: Position): Boolean = p.underSurveillance

    /**
     * The Market sync warning, or null: shown when prices are loaded and the surveillance list
     * is not loaded through that date (null, or an earlier date).
     */
    fun warning(jobs: Jobs): String? {
        val prices = jobs.loadedThrough ?: return null
        val lists = jobs.surveillanceThrough
        if (lists != null && lists >= prices) return null
        return "Surveillance list not loaded for ${Format.shortDate(prices)}: picks that day were not filtered."
    }
}
