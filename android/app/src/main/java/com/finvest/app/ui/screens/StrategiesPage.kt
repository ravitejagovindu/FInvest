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
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.ValidationIcon
import com.finvest.app.ui.open
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType

/** Strategies, opened from Profile: the strategy rows; tap one for its strategy page. */
@Composable
fun StrategiesPage(vm: AppViewModel, nav: NavHostController) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    PageFrame("Strategies", onBack = { nav.popBackStack() }) {
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        data.strategies.forEach { s ->
            FCard(Modifier.fillMaxWidth(), onClick = { nav.open(Routes.strategy(s.strategyId)) }, padding = 0.dp) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Monogram(s.name.split(' ').filter { it.isNotEmpty() }.joinToString("") { it.take(1) }.take(2).uppercase())
                    Column(Modifier.weight(1f)) {
                        Text(s.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                        Text(
                            "${s.frequency} · Used by ${s.accountsUsing} ${if (s.accountsUsing == 1) "account" else "accounts"}",
                            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
                        )
                    }
                    ValidationIcon(s.validation)
                    FIcon(FIcons.NEXT, c.muted, 18.dp)
                }
            }
        }
    }
}
