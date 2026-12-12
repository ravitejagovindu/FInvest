package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import com.finvest.app.net.ApiClient
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.Routes
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.MarketDropdown
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.RoundIconButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.components.ValidationIcon
import com.finvest.app.ui.open
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import kotlinx.coroutines.launch

/**
 * Strategies, opened from Profile: the strategy rows, inactive ones greyed at the end; tap one for its
 * strategy page. The refresh icon asks the server to register the strategies, then reloads the list.
 */
@Composable
fun StrategiesPage(vm: AppViewModel, nav: NavHostController) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    var refreshing by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    // The dropdown starts on the home market (India); the list comes from GET /markets.
    var chosen by rememberSaveable { mutableStateOf<String?>(null) }
    val market = Markets.selected(data.markets, chosen)
    PageFrame(
        "Strategies",
        onBack = { nav.popBackStack() },
        action = {
            RoundIconButton(
                FIcons.REFRESH,
                if (refreshing) "Refreshing the strategies" else "Refresh the strategies",
                {
                    if (!refreshing && market != null) {
                        refreshing = true
                        problem = null
                        scope.launch {
                            vm.refreshStrategies(market.name).onFailure { problem = ApiClient.failureOf(it).message }
                            refreshing = false
                        }
                    }
                },
                tint = c.accent,
                dimmed = refreshing,
            )
        },
    ) {
        MarketDropdown(data.markets, market?.name, { chosen = it })
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        problem?.let { StatusBanner("Not refreshed.", it, c.loss, Modifier.fillMaxWidth()) }
        if (refreshing) {
            Text("Refreshing the strategies…", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(horizontal = 4.dp))
        }
        StrategyWords.ordered(data.strategiesOf(market?.name.orEmpty())).forEach { s ->
            FCard(Modifier.fillMaxWidth().alpha(if (s.active) 1f else 0.55f), onClick = { nav.open(Routes.strategy(s.strategyId, market?.name)) }, padding = 0.dp) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Monogram(s.name.split(' ').filter { it.isNotEmpty() }.joinToString("") { it.take(1) }.take(2).uppercase())
                    Column(Modifier.weight(1f)) {
                        Text(s.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                        Text(
                            "${s.frequency} · Used by ${s.accountsUsing} ${if (s.accountsUsing == 1) "account" else "accounts"}",
                            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
                        )
                    }
                    if (s.active) {
                        ValidationIcon(s.validation)
                    } else {
                        StatusChip(StrategyWords.INACTIVE, c.muted)
                    }
                    FIcon(FIcons.NEXT, c.muted, 18.dp)
                }
            }
        }
    }
}
