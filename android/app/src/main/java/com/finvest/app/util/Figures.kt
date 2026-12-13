package com.finvest.app.util

import com.finvest.app.net.Account
import com.finvest.app.net.ClosedTrade
import com.finvest.app.net.Currency
import com.finvest.app.net.Position
import com.finvest.app.net.Suggestion
import kotlin.math.max

/**
 * The figures the app works out from API fields, as plain display arithmetic
 * (phase 9c design, section 6). Plain JVM code.
 */
object Figures {

    /** Value if the stop is hit: shares remaining times the current stop. */
    fun valueIfStopped(p: Position): Double = p.sharesRemaining * p.currentStop

    /** Change if the stop is hit: that value minus the invested amount. */
    fun changeIfStopped(p: Position): Double = valueIfStopped(p) - (p.invested ?: (p.entryPrice * p.sharesRemaining))

    /** "Locked if stopped" (>= 0) or "If stopped": (current stop - entry price) * shares. */
    fun lockedIfStopped(p: Position): Double = (p.currentStop - p.entryPrice) * p.sharesRemaining

    /** Risk in rupees: (last close - current stop), floored at zero, times shares. Null without a last close. */
    fun riskAmount(p: Position): Double? = p.lastClose?.let { max(0.0, it - p.currentStop) * p.sharesRemaining }

    /** Risk as a percentage of the account value. */
    fun riskPct(p: Position, accountValue: Double?): Double? {
        val risk = riskAmount(p) ?: return null
        if (accountValue == null || accountValue == 0.0) return null
        return risk / accountValue * 100
    }

    /** The position's value now, or what was paid when there is no last close. */
    fun valueNow(p: Position): Double = p.currentValue ?: (p.invested ?: (p.entryPrice * p.sharesRemaining))

    // ---------- the Portfolio card ----------

    data class OpenSummary(
        val count: Int,
        val valueNow: Double,
        val invested: Double,
        val pnl: Double,
        val pnlPct: Double?,
        val valueIfStopsHit: Double,
    )

    fun openSummary(positions: List<Position>): OpenSummary {
        val value = positions.sumOf { valueNow(it) }
        val invested = positions.sumOf { it.invested ?: (it.entryPrice * it.sharesRemaining) }
        val pnl = positions.sumOf { it.pnlAmount ?: 0.0 }
        return OpenSummary(
            count = positions.size,
            valueNow = value,
            invested = invested,
            pnl = pnl,
            pnlPct = if (invested == 0.0) null else pnl / invested * 100,
            valueIfStopsHit = positions.sumOf { valueIfStopped(it) },
        )
    }

    fun isWin(t: ClosedTrade): Boolean = t.netPnl > 0

    data class ClosedSummary(val count: Int, val net: Double, val wins: Int, val losses: Int, val winRate: Double)

    fun closedSummary(trades: List<ClosedTrade>): ClosedSummary {
        val wins = trades.count(::isWin)
        return ClosedSummary(
            count = trades.size,
            net = trades.sumOf { it.netPnl },
            wins = wins,
            losses = trades.size - wins,
            winRate = if (trades.isEmpty()) 0.0 else wins.toDouble() / trades.size,
        )
    }

    /**
     * Profit factor: gross profit of the winning trades over gross loss of the losing trades, by
     * net_pnl. Null when there is no trade or no losing trade.
     */
    fun profitFactor(trades: List<ClosedTrade>): Double? {
        val profit = trades.filter { it.netPnl > 0 }.sumOf { it.netPnl }
        val loss = trades.filter { it.netPnl < 0 }.sumOf { -it.netPnl }
        return if (trades.isEmpty() || loss == 0.0) null else profit / loss
    }

    // ---------- drawdown ----------

    /** The drawdown bar's full width, in percent: a fixed scale, not a limit. */
    const val DRAWDOWN_SCALE_PCT = 35.0

    /** Where a drawdown sits on the bar, 0..1. */
    fun drawdownFill(pct: Double): Double = (pct / DRAWDOWN_SCALE_PCT).coerceIn(0.0, 1.0)

    /** Whether to show the Prices behind banner: expected is set and later than the latest prices date. */
    fun pricesBehind(expected: String?, latest: String?): Boolean {
        val e = Format.date(expected) ?: return false
        val l = Format.date(latest) ?: return false
        return e.isAfter(l)
    }

    // ---------- the account page limits ----------

    data class Limit(
        val label: String,
        val used: String,
        val max: String,
        /** used / max, 0..1, for the bar. */
        val fill: Double,
        val note: String,
    )

    fun limits(account: Account, positions: List<Position>, currency: Currency): List<Limit> {
        val value = account.value
        val risks = positions.mapNotNull { riskPct(it, value) }
        val largestRisk = risks.maxOrNull() ?: 0.0

        val sectors = positions.groupBy { it.sector ?: "Unknown" }
            .mapValues { (_, list) -> list.sumOf { valueNow(it) } }
        val top = sectors.maxByOrNull { it.value }
        val topPct = if (top == null || value == null || value == 0.0) 0.0 else top.value / value * 100
        val riskUsed = account.riskUsedPct ?: 0.0
        val open = positions.size

        fun ratio(used: Double, limit: Double) = if (limit <= 0) 0.0 else (used / limit).coerceIn(0.0, 1.0)

        return listOf(
            Limit(
                "Risk per trade (from entry)",
                Format.plainPct(largestRisk),
                Format.limitPct(account.riskPerTradePct),
                ratio(largestRisk, account.riskPerTradePct),
                if (value == null) "Largest risk from today on one position"
                else "Largest from today on one position · at most ${Format.money(value * account.riskPerTradePct / 100, currency)} a trade",
            ),
            Limit(
                "Maximum holdings",
                open.toString(),
                account.maxPositions.toString(),
                ratio(open.toDouble(), account.maxPositions.toDouble()),
                "${max(0, account.maxPositions - open)} free",
            ),
            Limit(
                "Maximum total risk (from entry)",
                Format.plainPct(riskUsed),
                Format.limitPct(account.maxTotalRiskPct),
                ratio(riskUsed, account.maxTotalRiskPct),
                "If every stop is hit",
            ),
            Limit(
                "Maximum in one sector",
                Format.plainPct(topPct),
                Format.limitPct(account.maxSectorPct),
                ratio(topPct, account.maxSectorPct),
                top?.key ?: "No holdings yet",
            ),
        )
    }

    // ---------- suggestions ----------

    enum class TicketState(val word: String) {
        PENDING("Pending"), FILLED("Filled"), REDUCED("Reduced"), BLOCKED("Blocked"), CANCELLED("Cancelled")
    }

    fun state(s: Suggestion): TicketState = when (s.status) {
        "pending" -> TicketState.PENDING
        "blocked" -> TicketState.BLOCKED
        "cancelled" -> TicketState.CANCELLED
        else -> if (s.reduced) TicketState.REDUCED else TicketState.FILLED
    }

    /** The tickets a filter chip shows, in the API's order; a null filter is All. The deck counts these. */
    fun shownSuggestions(all: List<Suggestion>, filter: TicketState?): List<Suggestion> =
        if (filter == null) all else all.filter { state(it) == filter }

    /** Shares that count for the amount: bought when filled, otherwise planned. */
    fun ticketShares(s: Suggestion): Int = s.sharesBought ?: s.sharesPlanned ?: 0

    /** Price that counts for the amount: the fill price when filled, otherwise the signal price. */
    fun ticketPrice(s: Suggestion): Double? = s.fillPrice ?: s.referencePrice

    fun ticketAmount(s: Suggestion): Double? = ticketPrice(s)?.let { it * ticketShares(s) }

    /** (price - stop) * shares, floored at zero. */
    fun ticketRisk(s: Suggestion): Double? {
        val price = ticketPrice(s) ?: return null
        val stop = s.stop ?: return null
        return max(0.0, price - stop) * ticketShares(s)
    }
}
