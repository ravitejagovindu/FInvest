package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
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
import androidx.compose.runtime.Stable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.net.ApiClient
import com.finvest.app.net.Currency
import com.finvest.app.net.StrategyDetail
import com.finvest.app.net.Market
import com.finvest.app.net.Validation
import com.finvest.app.net.ValidationAccount
import com.finvest.app.net.ValidationStatus
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.ChoiceChip
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.LimitBar
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FactTile
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.NotSetUpCard
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.MarketDropdown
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
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import com.finvest.app.util.ValidationWords
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The strategy page: name, rhythm, backtest and paper status, description, accounts using it; for the
 * owner also Backtest and validate (with its progress) and Set status.
 */
@Composable
fun StrategyPage(vm: AppViewModel, strategyId: String, startMarket: String?, onBack: () -> Unit, onAccount: (String) -> Unit, onMarketSetup: () -> Unit) {
    val c = FTheme.colors
    val me by vm.me.collectAsStateWithLifecycle()
    val data by vm.data.collectAsStateWithLifecycle()
    var detail by remember { mutableStateOf<StrategyDetail?>(null) }
    var failure by remember { mutableStateOf<ApiClient.Failure?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    // The dropdown starts on the market the Strategies page had open, else the home market (India).
    var chosen by rememberSaveable { mutableStateOf(startMarket) }
    val market = Markets.selected(data.markets, chosen)
    LaunchedEffect(strategyId, market?.name, attempt) {
        val name = market?.name ?: return@LaunchedEffect
        vm.strategy(strategyId, name)
            .onSuccess { detail = it; failure = null }
            .onFailure { failure = ApiClient.failureOf(it) }
    }
    PageFrame("Strategy", onBack) {
        MarketDropdown(data.markets, market?.name, { chosen = it; detail = null })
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
                if (!s.active) {
                    Text(StrategyWords.INACTIVE, style = style, color = c.heroInk2, modifier = Modifier.pill(c.heroInk.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 6.dp))
                }
            }
        }
        if (s.settingsChanged) {
            StatusBanner("Settings changed.", "The strategy's settings differ from the ones that were approved.", c.warn)
        }
        FCard(Modifier.fillMaxWidth()) {
            Text("How it works", style = FType.label, color = c.muted)
            Text(s.description ?: Format.DASH, style = FType.body.copy(fontSize = FType.value.fontSize, fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.padding(top = 3.dp))
        }
        if (!s.active) {
            StatusBanner("Inactive.", "This strategy is no longer in the code. It cannot be validated or have its status set.", c.muted, Modifier.fillMaxWidth())
        }
        ValidationCard(s.validation, market?.currency ?: Markets.NO_CURRENCY, Markets.shortBenchmark(market?.benchmark?.name.orEmpty()))
        if (me?.isOwner == true && s.active && market != null) {
            OwnerActions(vm, s, market, onChanged = { attempt++ }, onMarketSetup = onMarketSetup)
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

/** The strategy's latest validation: verdict, whether it is for the current settings, the gates, the windows. */
@Composable
private fun ValidationCard(v: Validation?, currency: Currency, benchmark: String) {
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
                        Text(ValidationWords.gateName(g.gate, benchmark), style = FType.body.copy(fontWeight = FontWeight.SemiBold), color = c.text, modifier = Modifier.weight(1f))
                        Text(ValidationWords.gateLine(g, f.baseline, currency, benchmark), style = muted, color = c.muted, textAlign = TextAlign.End)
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
        Text(ValidationWords.inSample(f?.inSample, currency, benchmark), style = muted, color = c.muted, modifier = Modifier.padding(top = 10.dp))
        ValidationWords.testedWith(f?.account, currency)?.let {
            Text(it, style = muted, color = c.muted, modifier = Modifier.padding(top = 6.dp))
        }
    }
}

/** GET /strategies/{id}/validation for the page, the start, and refreshing every few seconds while it runs. */
@Stable
class ValidationHolder(
    private val vm: AppViewModel,
    private val strategyId: String,
    private val market: String,
    private val scope: CoroutineScope,
    private val onChanged: () -> Unit,
) {
    var status by mutableStateOf<ValidationStatus?>(null)
        private set
    /** True from a start (or from opening the page during a run) until the run has ended. */
    var watching by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    /** The backend's message when the start was refused. */
    var actionError by mutableStateOf<String?>(null)
        private set
    /** True when the start was refused because the market has no data folder yet (market_not_set_up). */
    var notSetUp by mutableStateOf(false)
        private set
    private var watcher: Job? = null

    /** A validation runs (any strategy's), or one was just started and has not ended yet. */
    val running: Boolean get() = watching || status?.running == true

    suspend fun load(): ValidationStatus? {
        val result = vm.validation(strategyId, market)
        result.onSuccess { status = it }
        return result.getOrNull()
    }

    /** POST validate with the account numbers; on success, refresh every few seconds until the run ends. */
    fun start(account: ValidationAccount) {
        if (busy || running) return
        busy = true
        actionError = null
        notSetUp = false
        scope.launch {
            vm.validate(strategyId, market, account)
                .onSuccess { watch() }
                .onFailure {
                    val failure = ApiClient.failureOf(it)
                    notSetUp = failure.marketNotSetUp
                    actionError = failure.message
                    load()
                }
            busy = false
        }
    }

    fun watch() {
        watcher?.cancel()
        watching = true
        watcher = scope.launch {
            var seen = false
            var polls = 0
            try {
                while (true) {
                    delay(StrategyWords.POLL_SECONDS * 1000)
                    polls++
                    val now = load() ?: continue
                    if (now.running && !seen) {
                        seen = true
                        onChanged() // the backtest status is now Testing
                    }
                    if (!StrategyWords.keepPolling(now.running, seen, polls)) break
                }
            } finally {
                watching = false
            }
            onChanged()
            vm.refresh()
        }
    }
}

@Composable
private fun rememberValidation(vm: AppViewModel, strategyId: String, market: String, onChanged: () -> Unit): ValidationHolder {
    val scope = rememberCoroutineScope()
    val holder = remember(strategyId, market) { ValidationHolder(vm, strategyId, market, scope, onChanged) }
    LaunchedEffect(strategyId, market) {
        if (holder.load()?.running == true) holder.watch()
    }
    return holder
}

/** Owner only: Backtest and validate with its progress, and Set status. */
@Composable
private fun OwnerActions(vm: AppViewModel, s: StrategyDetail, inMarket: Market, onChanged: () -> Unit, onMarketSetup: () -> Unit) {
    val c = FTheme.colors
    val scope = rememberCoroutineScope()
    val market = inMarket.name
    val h = rememberValidation(vm, s.strategyId, market, onChanged)
    var confirmRun by remember { mutableStateOf(false) }
    // The validation's account numbers: the market's start capital and the standard 1 / 12 / 15 / 15, each one changeable.
    var capital by remember(market) { mutableStateOf(inMarket.backtestStartCapital?.let(ValidationWords::plain).orEmpty()) }
    var risk by remember(market) { mutableStateOf("1") }
    var hold by remember(market) { mutableStateOf("12") }
    var total by remember(market) { mutableStateOf("15") }
    var sector by remember(market) { mutableStateOf("15") }
    val chosenAccount = ValidationWords.form(capital, risk, hold, total, sector)
    var approving by remember { mutableStateOf(false) }
    var statusBusy by remember { mutableStateOf(false) }
    var statusError by remember { mutableStateOf<String?>(null) }
    val muted = FType.label.copy(fontWeight = FontWeight.Medium)

    fun send(backtest: String?, paper: String?) {
        if (statusBusy) return
        statusBusy = true
        statusError = null
        scope.launch {
            vm.setStatus(s.strategyId, market, backtest, paper)
                .onSuccess { onChanged() }
                .onFailure { statusError = ApiClient.failureOf(it).message }
            statusBusy = false
        }
    }

    SectionHeader("Backtest and validate", "Owner only")
    FCard(Modifier.fillMaxWidth()) {
        val p = h.status?.progress
        val ours = p != null && (h.running && !StrategyWords.ended(p))
        when {
            ours -> {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    LiveDot(c.accent, 10.dp)
                    Text(p.step ?: "Starting", style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text, modifier = Modifier.weight(1f))
                    StatusChip("Running", c.accent)
                }
                StrategyWords.fraction(p)?.let { LimitBar(it, c.accent, Modifier.padding(top = 12.dp)) }
                StrategyWords.started(p)?.let { Text(it, style = muted, color = c.muted, modifier = Modifier.padding(top = 8.dp)) }
                Text("Refreshing every few seconds until it ends.", style = muted, color = c.muted, modifier = Modifier.padding(top = 4.dp))
            }
            h.running -> {
                Text(
                    if (h.watching && h.status?.running != true) "Starting the validation…" else "A validation of another strategy is running.",
                    style = muted, color = c.muted,
                )
            }
            !s.canValidate -> {
                Text("Approved for the current settings", style = muted, color = c.muted)
            }
            else -> {
                Text(
                    "Runs the backtest on the years it was tuned on and the years after, then the random runs, and checks the gates. The result shows in the Validation card.",
                    style = muted, color = c.muted,
                )
                if (p != null && StrategyWords.ended(p)) {
                    val failed = StrategyWords.failed(p)
                    StatusBanner(
                        if (failed) "Failed." else "Finished.",
                        StrategyWords.endLine(p) + (StrategyWords.started(p)?.let { " $it." } ?: ""),
                        if (failed) c.loss else c.gain,
                        Modifier.fillMaxWidth().padding(top = 10.dp),
                    )
                }
            }
        }
    }
    if (h.notSetUp) NotSetUpCard(true, onMarketSetup)
    else h.actionError?.let { StatusBanner("Not started.", it, c.loss, Modifier.fillMaxWidth()) }
    if (s.canValidate) {
        PrimaryButton(
            if (h.running) "Validation running…" else "Backtest and validate",
            { confirmRun = true },
            enabled = !h.running && !h.busy,
        )
    }

    SectionHeader("Set status", "Owner only")
    FCard(Modifier.fillMaxWidth()) {
        StatusPicker("Backtest", s.backtestStatus, statusBusy) { chosen ->
            if (chosen == StrategyWords.APPROVED) approving = true else send(chosen, null)
        }
        Box(Modifier.fillMaxWidth().padding(vertical = 12.dp).height(1.dp).background(c.line))
        StatusPicker("Paper", s.paperStatus, statusBusy) { chosen -> send(null, chosen) }
    }
    statusError?.let { StatusBanner("Not set.", it, c.loss, Modifier.fillMaxWidth()) }

    if (confirmRun) {
        FSheet({ confirmRun = false }) {
            Text("Backtest and validate?", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text)
            Text(
                "This can take a long time: two backtests and the random runs. The page shows its progress, and you can leave it meanwhile. The backtest status becomes Testing until it is approved again.",
                style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted,
            )
            Text("The accounts of the validation get these numbers; the result shows them.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
            LabeledField("Starting money", capital, { capital = it }, unit = inMarket.currency.symbol, keyboard = KeyboardType.Decimal)
            LabeledField("Risk per trade (from entry)", risk, { risk = it }, unit = "%", keyboard = KeyboardType.Decimal)
            LabeledField("Maximum holdings", hold, { hold = it }, unit = "stocks", keyboard = KeyboardType.Number)
            LabeledField("Maximum total risk (from entry)", total, { total = it }, unit = "%", keyboard = KeyboardType.Decimal)
            LabeledField("Maximum in one sector", sector, { sector = it }, unit = "%", keyboard = KeyboardType.Decimal)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                SecondaryButton("Cancel", { confirmRun = false }, Modifier.weight(1f))
                PrimaryButton("Start", { confirmRun = false; chosenAccount?.let { h.start(it) } }, Modifier.weight(1f), enabled = chosenAccount != null && !h.running && !h.busy)
            }
        }
    }
    if (approving) {
        val v = s.validation
        FSheet({ approving = false }) {
            Text("Approve the backtest?", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text)
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                if (v != null) {
                    StatusChip(ValidationWords.chip(v), if (v.verdict == ValidationWords.PASSED) c.gain else c.loss)
                    Text(ValidationWords.validatedAt(v.at), style = muted, color = c.muted)
                } else {
                    StatusChip("Not validated", c.muted)
                }
            }
            Text(
                StrategyWords.approveVerdict(v),
                style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f, fontWeight = FontWeight.SemiBold),
                color = if (StrategyWords.approvable(v)) c.text else c.warn,
            )
            Text("New paper accounts can use it once approved.", style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                SecondaryButton("Cancel", { approving = false }, Modifier.weight(1f))
                PrimaryButton("Approve", { approving = false; send(StrategyWords.APPROVED, null) }, Modifier.weight(1f), enabled = !statusBusy)
            }
        }
    }
}

/** One status picker: its label and the three statuses as choice chips, the current one selected. */
@Composable
private fun StatusPicker(label: String, current: String?, busy: Boolean, onPick: (String) -> Unit) {
    val c = FTheme.colors
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, style = FType.label, color = c.muted)
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StrategyWords.STATUSES.forEach { status ->
                ChoiceChip(status, status == current, { if (status != current) onPick(status) }, enabled = !busy)
            }
        }
    }
}
