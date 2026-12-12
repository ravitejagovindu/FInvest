package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.Routes
import com.finvest.app.ui.components.DashedAddButton
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.MarketTag
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.Perforation
import com.finvest.app.ui.open
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.Markets

/** Accounts, opened from Profile: the account cards (tap one for its account page) and + New account. */
@Composable
fun AccountsPage(vm: AppViewModel, nav: NavHostController) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    PageFrame("Accounts", onBack = { nav.popBackStack() }) {
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            data.accounts.forEach { a ->
                val current = a.accountId == data.currentId
                FCard(
                    Modifier.fillMaxWidth(),
                    borderColor = if (current) c.accent else c.line,
                    borderWidth = 1.5.dp,
                    onClick = { nav.open(Routes.account(a.accountId)) },
                    padding = 0.dp,
                ) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Monogram(Format.accountMono(a.name))
                        Column(Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(a.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                                ModeBadge(a.mode)
                                data.marketOf(a)?.let { MarketTag(it.label) }
                            }
                            Text("${a.openPositionCount} open · ${a.closedTradeCount} closed", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 3.dp))
                        }
                        AccountFigures(a, data.marketOf(a)?.currency ?: Markets.NO_CURRENCY)
                    }
                    if (current) {
                        Perforation()
                        Text("VIEWING NOW", style = FType.tag.copy(fontSize = FType.overline.fontSize), color = c.accent, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
                    }
                }
            }
        }
        DashedAddButton("+ New account", { nav.open(Routes.NEW) })
    }
}
