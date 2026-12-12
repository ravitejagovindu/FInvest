package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.finvest.app.data.AppData
import com.finvest.app.net.Account
import com.finvest.app.net.Currency
import com.finvest.app.ui.components.DashedAddButton
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.MarketTag
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords

/** The account switcher: every account the API returns, then "+ New account". */
@Composable
fun AccountSwitcherSheet(data: AppData, onPick: (String) -> Unit, onNew: () -> Unit, onDismiss: () -> Unit) {
    val c = FTheme.colors
    FSheet(onDismiss) {
        Text("Accounts", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text, modifier = Modifier.padding(bottom = 4.dp))
        data.accounts.forEach { a ->
            FCard(
                Modifier.fillMaxWidth(),
                borderColor = if (a.accountId == data.currentId) c.accent else c.line,
                borderWidth = 1.5.dp,
                onClick = { onPick(a.accountId) },
                padding = 0.dp,
            ) {
                Row(Modifier.padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text(a.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                            ModeBadge(a.mode)
                            data.marketOf(a)?.let { MarketTag(it.label) }
                        }
                        Text("${statusWord(a.status, a.statusReason)} · ${a.openPositionCount} open", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                    }
                    AccountFigures(a, data.marketOf(a)?.currency ?: Markets.NO_CURRENCY)
                }
            }
        }
        DashedAddButton("+ New account", onNew)
    }
}

/** Value and % since start, right-aligned. */
@Composable
fun AccountFigures(a: Account, currency: Currency) {
    val c = FTheme.colors
    Column(horizontalAlignment = Alignment.End) {
        Text(Format.money(a.value ?: a.startCapital, currency), style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text)
        a.gainPct?.let {
            Text(Format.pct(it), style = FType.label.copy(fontWeight = FontWeight.Bold), color = if (it >= 0) c.gain else c.loss)
        }
    }
}

fun statusWord(status: String, reason: String? = null) = StrategyWords.accountStatus(status, reason)
