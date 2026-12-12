package com.finvest.app.util

import com.finvest.app.net.Jobs
import com.finvest.app.net.Market
import com.finvest.app.net.Position

/** The restricted chip and the Market sync warning. Plain JVM code. */
object SurveillanceWords {
    /** The information chip on a held position that is on one of its market's restriction lists. */
    const val CHIP = "Under surveillance"

    /** What the chip says to a screen reader: the chip, then the market's own name for its lists (India: "ASM/GSM"). */
    fun chipDescription(restrictionLabel: String): String = "$CHIP, $restrictionLabel"

    /** Whether a position shows the chip. */
    fun showChip(p: Position): Boolean = p.restricted

    /**
     * The Market sync warning, or null: shown when the market has restriction lists, prices are loaded
     * and the list is not loaded through that date (null, or an earlier date).
     */
    fun warning(jobs: Jobs, market: Market?): String? {
        if (market != null && !market.hasLists) return null
        val prices = jobs.loadedThrough ?: return null
        val lists = jobs.surveillanceThrough
        if (lists != null && lists >= prices) return null
        return "Surveillance list not loaded for ${Format.shortDate(prices)}: picks that day were not filtered."
    }
}
