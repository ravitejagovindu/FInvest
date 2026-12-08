package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.finvest.app.net.ApiClient
import com.finvest.app.net.StrategyDetail
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format

/** The strategy page: name, rhythm, backtest and paper status, description, accounts using it. */
@Composable
fun StrategyPage(vm: AppViewModel, strategyId: String, onBack: () -> Unit, onAccount: (String) -> Unit) {
    val c = FTheme.colors
    var detail by remember { mutableStateOf<StrategyDetail?>(null) }
    var failure by remember { mutableStateOf<ApiClient.Failure?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(strategyId, attempt) {
        vm.strategy(strategyId)
            .onSuccess { detail = it; failure = null }
            .onFailure { failure = ApiClient.failureOf(it) }
    }
    PageFrame("Strategy", onBack) {
        failure?.let { FailureCard(it.message, it.network) { attempt++ } }
        val s = detail ?: return@PageFrame
        HeroCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                LiveDot(if (s.backtestStatus == "Approved") c.gain else c.warn)
                Text("BACKTEST · ${(s.backtestStatus ?: Format.DASH).uppercase()}", style = FType.overline, color = c.heroInk2)
            }
            FoilText(s.name ?: s.strategyId, FType.screenTitle, Modifier.padding(top = 10.dp))
            Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold)
                s.frequency?.let { Text(it, style = style, color = c.accentInk, modifier = Modifier.goldPill().padding(horizontal = 12.dp, vertical = 6.dp)) }
                Text("Paper · ${s.paperStatus ?: Format.DASH}", style = style, color = c.heroInk, modifier = Modifier.pill(c.heroInk.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 6.dp))
            }
        }
        if (s.settingsChanged) {
            StatusBanner("Settings changed.", "The strategy's settings differ from the ones that were approved.", c.warn)
        }
        FCard(Modifier.fillMaxWidth()) {
            Text("How it works", style = FType.label, color = c.muted)
            Text(s.description ?: Format.DASH, style = FType.body.copy(fontSize = FType.value.fontSize, fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.padding(top = 3.dp))
        }
        SectionHeader("Used by", if (s.accountsUsing.isEmpty()) null else "Tap to open the account")
        if (s.accountsUsing.isEmpty()) {
            Text("No account uses it yet.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(horizontal = 4.dp))
        }
        s.accountsUsing.forEach { u ->
            FCard(Modifier.fillMaxWidth(), onClick = { onAccount(u.accountId) }, padding = 0.dp) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(u.name, style = FType.symbol, color = c.text)
                    ModeBadge(u.mode)
                    Text("Since ${Format.fullDate(u.startDate)}", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.weight(1f), textAlign = TextAlign.End)
                    FIcon(FIcons.NEXT, c.muted, 16.dp)
                }
            }
        }
        Text("Detailed performance figures come in a later stage.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
    }
}
