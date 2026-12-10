package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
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
import com.finvest.app.net.Validation
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FactTile
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.ValidationWords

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
        ValidationCard(s.validation)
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

/** The strategy's latest validation: verdict, whether it is for the current settings, the gates, the windows. */
@Composable
private fun ValidationCard(v: Validation?) {
    val c = FTheme.colors
    val muted = FType.label.copy(fontWeight = FontWeight.Medium)
    FCard(Modifier.fillMaxWidth()) {
        Text("Validation", style = FType.label, color = c.muted)
        if (v == null) {
            Text("Not validated yet", style = muted, color = c.muted, modifier = Modifier.padding(top = 6.dp))
            return@FCard
        }
        val passed = v.verdict == ValidationWords.PASSED
        val overridden = ValidationWords.overridden(v)
        val f = v.figures
        Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            StatusChip(ValidationWords.chip(v), if (passed) c.gain else c.loss)
            Text(ValidationWords.validatedAt(v.at), style = muted, color = c.muted)
        }
        if (overridden) {
            ValidationWords.reason(f?.reason)?.let {
                Text(it, style = FType.body.copy(fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.padding(top = 8.dp))
            }
        }
        Row(Modifier.padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (v.current) {
                FIcon(FIcons.CHECK, c.gain, 16.dp)
                Text("For the current settings", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.gain)
            } else {
                FIcon(FIcons.CLOCK, c.warn, 16.dp)
                Text("For older settings: run it again before approving", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.warn)
            }
        }
        val baselineNotRun = ValidationWords.baselineNotRun(v)
        if (f != null && (f.gates.isNotEmpty() || baselineNotRun)) {
            Column(Modifier.padding(top = 10.dp)) {
                f.gates.forEachIndexed { i, g ->
                    if (i > 0) Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
                    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        if (g.passed) {
                            FIcon(FIcons.CHECK, c.gain, 18.dp, description = "Passed")
                        } else {
                            FIcon(FIcons.CLOSE, c.loss, 18.dp, description = "Not passed")
                        }
                        Text(ValidationWords.gateName(g.gate), style = FType.body.copy(fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.weight(1f))
                        Text(ValidationWords.gateLine(g, f.baseline), style = muted, color = c.muted, textAlign = TextAlign.End)
                    }
                }
                if (baselineNotRun) {
                    if (f.gates.isNotEmpty()) Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
                    Row(Modifier.fillMaxWidth().padding(vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        FIcon(FIcons.DASH, c.muted, 18.dp, description = "Not run")
                        Text(ValidationWords.BASELINE_NOT_RUN, style = muted, color = c.muted, modifier = Modifier.weight(1f))
                    }
                }
            }
        }
        if (overridden) {
            FactTile(ValidationWords.JUDGED_ON, ValidationWords.window(f?.windows?.inSample), modifier = Modifier.fillMaxWidth().padding(top = 10.dp))
            return@FCard
        }
        Row(Modifier.fillMaxWidth().padding(top = 10.dp).height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            FactTile("Judged on (out of sample)", ValidationWords.window(f?.windows?.outOfSample), modifier = Modifier.weight(1f).fillMaxHeight())
            FactTile("Tuned on (in sample)", ValidationWords.window(f?.windows?.inSample), modifier = Modifier.weight(1f).fillMaxHeight())
        }
        ValidationWords.reason(f?.reason)?.let {
            Text(it, style = FType.body.copy(fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.padding(top = 10.dp))
        }
        Text(ValidationWords.inSample(f?.inSample), style = muted, color = c.muted, modifier = Modifier.padding(top = 10.dp))
    }
}
