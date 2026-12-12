package com.finvest.app.ui.components

import androidx.compose.runtime.compositionLocalOf
import com.finvest.app.net.Currency
import com.finvest.app.net.Market
import com.finvest.app.util.Markets

/** The market of the account on screen: its currency formats the money, its benchmark and restriction label name things. */
val LocalMarket = compositionLocalOf<Market?> { null }

/** The currency of the account on screen (set with [LocalMarket]). */
val LocalCurrency = compositionLocalOf<Currency> { Markets.NO_CURRENCY }
