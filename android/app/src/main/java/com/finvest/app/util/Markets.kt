package com.finvest.app.util

import com.finvest.app.net.Account
import com.finvest.app.net.Currency
import com.finvest.app.net.Market
import com.finvest.app.net.StrategySummary
import java.time.DateTimeException
import java.time.ZoneId

/**
 * The markets the server lists (GET /markets), kept after sign-in; every market-aware screen reads them
 * through these helpers. The first market is the home market, preselected in every market dropdown.
 * Plain JVM code.
 */
object Markets {
    /** Shown only until the list has loaded; no money is shown before an account is loaded. */
    val NO_CURRENCY = Currency(code = "", symbol = "", grouping = "western", decimals = 2)

    /** The home market: the first of the list. */
    fun home(markets: List<Market>): Market? = markets.firstOrNull()

    /** The market of that name, else null. */
    fun find(markets: List<Market>, name: String?): Market? = markets.firstOrNull { it.name == name }

    /** The market a dropdown shows: the one chosen if it is listed, else the home market. */
    fun selected(markets: List<Market>, name: String?): Market? = find(markets, name) ?: home(markets)

    /** The market of an account; the home market when the account is null or its market is not listed. */
    fun of(markets: List<Market>, account: Account?): Market? =
        if (account == null) home(markets) else selected(markets, account.market)

    /** The currency to show an account's money in. */
    fun currency(markets: List<Market>, account: Account?): Currency = of(markets, account)?.currency ?: NO_CURRENCY

    /**
     * The benchmark's short name: its name without a trailing number, so "Nifty 50" reads "Nifty" in a
     * sentence ("Beat Nifty", "+4.2% vs Nifty"); the full name is used where there is room.
     */
    fun shortBenchmark(name: String): String = name.replace(Regex("""\s+\d+$"""), "").ifBlank { name }

    /**
     * The time zone dates are read in for a market: its own (GET /markets time_zone); the phone's zone
     * while the market is unknown or its zone name cannot be read.
     */
    fun zoneOf(market: Market?): ZoneId =
        try {
            if (market == null) ZoneId.systemDefault() else ZoneId.of(market.timeZone)
        } catch (_: DateTimeException) {
            ZoneId.systemDefault()
        }

    /** The strategies a new account of a market can use: active and Approved in that market. */
    fun usable(byMarket: Map<String, List<StrategySummary>>, market: String): List<StrategySummary> =
        StrategyWords.usable(byMarket[market].orEmpty())
}
