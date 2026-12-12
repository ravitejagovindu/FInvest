package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.net.Account
import com.finvest.app.net.ApiClient
import com.finvest.app.net.Position
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.DangerButton
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.LimitBar
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.MarketTag
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.components.ValidationIcon
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.components.pressable
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Figures
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import kotlinx.coroutines.launch

/** The account page: value hero, View this account, locked limits, strategy, last update, Delete. */
@Composable
fun AccountPage(vm: AppViewModel, accountId: String, onBack: () -> Unit, onViewed: () -> Unit, onDeleted: () -> Unit) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    var loaded by remember { mutableStateOf<Pair<Account, List<Position>>?>(null) }
    var failure by remember { mutableStateOf<ApiClient.Failure?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var deleting by remember { mutableStateOf(false) }
    val jobsHolder = rememberJobs(vm, data.accounts.firstOrNull { it.accountId == accountId }?.market, accountId to data.accounts)

    LaunchedEffect(accountId, attempt, data.accounts) {
        vm.accountPage(accountId)
            .onSuccess { loaded = it; failure = null }
            .onFailure { failure = ApiClient.failureOf(it) }
    }

    val account = loaded?.first ?: data.accounts.firstOrNull { it.accountId == accountId }
    val market = data.marketOf(account)
    val cur = market?.currency ?: Markets.NO_CURRENCY
    PageFrame(account?.name ?: "Account", onBack) {
        failure?.let { FailureCard(it.message, it.network) { attempt++ } }
        if (account == null) return@PageFrame
        val positions = loaded?.second ?: emptyList()
        val isCurrent = account.accountId == data.currentId

        HeroCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Row(Modifier.weight(1f), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    LiveDot(c.gain)
                    Text("${statusWord(account.status, account.statusReason)} · since ${Format.fullDate(account.startDate)}".uppercase(), style = FType.overline, color = c.heroInk2)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    market?.let { MarketTag(it.label, onHero = true) }
                    ModeBadge(account.mode, onHero = true)
                }
            }
            FoilText(Format.money(account.value ?: account.startCapital, cur), FType.heroNumber.copy(fontSize = FType.heroNumber.fontSize * 0.9f), Modifier.padding(top = 10.dp))
            Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold)
                if (account.gainAmount != null && account.gainPct != null) {
                    Text("${Format.signedMoney(account.gainAmount, cur)} · ${Format.pct(account.gainPct)}", style = style, color = c.accentInk, modifier = Modifier.goldPill().padding(horizontal = 12.dp, vertical = 6.dp))
                }
                Text("${account.openPositionCount} open · ${account.closedTradeCount} closed", style = style, color = c.heroInk, modifier = Modifier.pill(c.heroInk.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 6.dp))
            }
            Box(Modifier.fillMaxWidth().padding(top = 18.dp).height(1.dp).background(c.heroInk.copy(alpha = 0.16f)))
            Row(Modifier.fillMaxWidth().padding(top = 14.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                HeroStat("Started with", Format.money(account.startCapital, cur), Modifier.weight(1f))
                HeroStat("Cash", Format.money(account.cash ?: account.startCapital, cur), Modifier.weight(1f))
                HeroStat("Invested", Format.money(account.invested ?: 0.0, cur), Modifier.weight(1f))
            }
        }

        val inactive = StrategyWords.inactive(account)
        if (inactive) InactiveAccountBanner()

        if (!isCurrent) {
            PrimaryButton("View this account", { vm.switchAccount(account.accountId); onViewed() })
        }

        FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
            Column(Modifier.padding(start = 16.dp, end = 16.dp, top = 6.dp, bottom = 4.dp)) {
                Row(Modifier.fillMaxWidth().padding(top = 10.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("Risk limits", style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text, modifier = Modifier.weight(1f))
                    FIcon(FIcons.LOCK, c.muted, 14.dp)
                    Text("Locked", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(start = 5.dp))
                }
                if (loaded == null) {
                    Text("Loading the positions…", style = FType.label, color = c.muted, modifier = Modifier.padding(vertical = 12.dp))
                } else {
                    val limits = Figures.limits(account, positions, cur)
                    limits.forEachIndexed { i, m ->
                        Column(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
                            Row(Modifier.fillMaxWidth()) {
                                Text(m.label, style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.text, modifier = Modifier.weight(1f))
                                Text(
                                    androidx.compose.ui.text.buildAnnotatedString {
                                        append(m.used)
                                        pushStyle(androidx.compose.ui.text.SpanStyle(color = c.muted, fontWeight = FontWeight.Medium))
                                        append(" / ${m.max}")
                                        pop()
                                    },
                                    style = FType.value.copy(fontWeight = FontWeight.ExtraBold), color = c.text,
                                )
                            }
                            LimitBar(m.fill.toFloat(), if (m.fill > 0.8) c.warn else c.accent, Modifier.padding(top = 9.dp, bottom = 6.dp))
                            Text(m.note, style = FType.label.copy(fontSize = FType.label.fontSize * 0.96f, fontWeight = FontWeight.Medium), color = c.muted)
                        }
                        if (i < limits.size - 1) Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
                    }
                }
            }
        }

        // strategy: its name and its rhythm
        val strategies = loaded?.first?.strategies.orEmpty()
        val ids = account.strategyIds
        ids.forEach { id ->
            val s = strategies.firstOrNull { it.strategyId == id }
            val summary = data.strategies.firstOrNull { it.strategyId == id }
            FCard(Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Box(Modifier.size(44.dp).clip(CircleShape).background(c.chip), contentAlignment = Alignment.Center) { FIcon(FIcons.STRATEGY, c.accent, 20.dp) }
                    Column(Modifier.weight(1f)) {
                        Text("Strategy", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        Text(s?.name ?: summary?.name ?: id, style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text)
                        (s?.frequency ?: summary?.frequency)?.let { Text(it, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted) }
                    }
                    ValidationIcon(if (s != null) s.validation else summary?.validation)
                }
            }
        }

        // the market sync for this account: its last failure, and Catch up when it is behind
        jobsHolder.jobs?.accounts?.firstOrNull { it.accountId == account.accountId }?.let { a ->
            if (a.behind || a.lastFailure != null) {
                FCard(Modifier.fillMaxWidth()) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Column(Modifier.weight(1f)) {
                            Text("Market sync", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                            Text(
                                "Processed through ${processedText(a)}",
                                style = FType.value.copy(fontSize = FType.body.fontSize), color = if (a.behind) c.warn else c.text,
                            )
                        }
                        if (a.behind) StatusChip("Behind", c.warn)
                    }
                    AccountJobExtras(a, jobsHolder.running, jobsHolder.busy, catchUp = !inactive) { jobsHolder.start { vm.catchUp(a.accountId) } }
                    if (jobsHolder.watching) {
                        Text(
                            "Refreshing every few seconds until the pass ends.",
                            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
                            modifier = Modifier.padding(top = 10.dp),
                        )
                    }
                }
            }
        }
        jobsHolder.actionError?.let { StatusBanner("Not started.", it, c.loss, Modifier.fillMaxWidth()) }

        // last data update
        val status = data.status
        FCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                val latest = status?.latest
                val (word, col) = when (latest?.status) {
                    null -> "None yet" to c.muted
                    "SUCCESS" -> "Done" to c.gain
                    "IN_PROGRESS" -> "Running" to c.warn
                    else -> Format.words(latest.status) to c.loss
                }
                Box(Modifier.padding(horizontal = 6.dp)) { LiveDot(col, 10.dp) }
                Column(Modifier.weight(1f)) {
                    Text("Last data update", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                    val done = status?.lastSuccess
                    Text(
                        if (done == null) "No update yet" else listOfNotNull(Format.shortDate(done.runDate), Format.time(done.finished)).joinToString(" · "),
                        style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text,
                    )
                }
                Text(word, style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.ExtraBold), color = col)
            }
        }

        // An inactive account may be deleted even when it is the last one.
        val onlyOne = data.accounts.size <= 1 && !inactive
        DangerButton("Delete this account", { deleting = true }, enabled = !onlyOne)
        Text(
            if (inactive) "Settings are locked once created. An inactive account can be deleted even when it is the last one."
            else "Settings are locked once created. The last remaining account can’t be deleted.",
            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, textAlign = TextAlign.Center,
            modifier = Modifier.fillMaxWidth(),
        )
    }

    if (deleting && account != null) {
        DeleteSheet(vm, account, onDismiss = { deleting = false }, onDeleted = { deleting = false; onDeleted() })
    }
}

/** The loss-coloured banner of an account whose strategy is no longer supported (phase 13). */
@Composable
fun InactiveAccountBanner(modifier: Modifier = Modifier) {
    val lead = StrategyWords.INACTIVE_ACCOUNT_BANNER.substringBefore(". ") + "."
    val rest = StrategyWords.INACTIVE_ACCOUNT_BANNER.substringAfter(". ")
    StatusBanner(lead, rest, FTheme.colors.loss, modifier.fillMaxWidth())
}

/** Delete: type the account name to confirm. */
@Composable
private fun DeleteSheet(vm: AppViewModel, account: Account, onDismiss: () -> Unit, onDeleted: () -> Unit) {
    val c = FTheme.colors
    val scope = rememberCoroutineScope()
    var typed by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val ok = typed == account.name && !busy
    FSheet(onDismiss) {
        Text("Delete ${account.name}?", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text)
        Text("This can’t be undone. Type the account name to confirm.", style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted)
        LabeledField("", typed, { typed = it; error = null }, placeholder = account.name)
        error?.let { StatusBanner("Not deleted.", it, c.loss) }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SecondaryButton("Cancel", onDismiss, Modifier.weight(1f))
            Box(
                Modifier
                    .weight(1f)
                    .height(52.dp)
                    .pressable(if (ok) {
                        {
                            busy = true
                            scope.launch {
                                vm.deleteAccount(account.accountId)
                                    .onSuccess { onDeleted() }
                                    .onFailure { error = ApiClient.failureOf(it).message; busy = false }
                            }
                        }
                    } else null)
                    .clip(FShapes.pill)
                    .background(if (ok) c.loss else c.chip),
                contentAlignment = Alignment.Center,
            ) {
                Text("Delete", style = FType.button, color = if (ok) c.onSignal else c.muted)
            }
        }
    }
}
