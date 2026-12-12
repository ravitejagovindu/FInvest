package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.net.ApiClient
import com.finvest.app.net.JobAccount
import com.finvest.app.net.JobRun
import com.finvest.app.net.Jobs
import com.finvest.app.net.Started
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.MarketDropdown
import com.finvest.app.ui.components.NotSetUpCard
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.theme.FColors
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import com.finvest.app.util.SurveillanceWords
import com.finvest.app.util.SyncWords
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** GET /jobs for a page, the starts (Sync now, Catch up, Fix stuck sync), and refreshing until a pass ends. */
@Stable
class JobsHolder(private val vm: AppViewModel, private val scope: CoroutineScope) {
    /** The market whose job is read and started; null until a market is known (nothing loads before that). */
    var market by mutableStateOf<String?>(null)
    var jobs by mutableStateOf<Jobs?>(null)
        private set
    var failure by mutableStateOf<ApiClient.Failure?>(null)
        private set
    /** True from a start until the pass has ended. */
    var watching by mutableStateOf(false)
        private set
    var busy by mutableStateOf(false)
        private set
    /** The backend's message when a start or a clear was refused. */
    var actionError by mutableStateOf<String?>(null)
        private set
    /** The rows the last clear changed. */
    var cleared by mutableStateOf<List<JobRun>?>(null)
        private set
    private var watcher: Job? = null

    /** Forget what was loaded (another market was chosen). */
    fun forget() {
        watcher?.cancel()
        watching = false
        jobs = null
        failure = null
        actionError = null
        cleared = null
    }

    /** A pass runs, or one was just started and has not ended yet. */
    val running: Boolean get() = watching || jobs?.running == true

    suspend fun load(): Jobs? {
        val market = market ?: return null
        val result = vm.jobs(market)
        result.onSuccess { jobs = it; failure = null }
            .onFailure { failure = ApiClient.failureOf(it) }
        return result.getOrNull()
    }

    fun reload() {
        scope.launch { load() }
    }

    /** Start a pass (Sync now or Catch up); on success, refresh every few seconds until it ends. */
    fun start(action: suspend () -> Result<Started>) {
        if (busy || running) return
        busy = true
        actionError = null
        cleared = null
        scope.launch {
            action()
                .onSuccess { watch() }
                .onFailure { actionError = ApiClient.failureOf(it).message; load() }
            busy = false
        }
    }

    /** POST /jobs/clear-stuck; the page then shows which status each row got. */
    fun clearStuck(onDone: () -> Unit) {
        val market = market
        if (busy || market == null) return
        busy = true
        actionError = null
        cleared = null
        scope.launch {
            vm.clearStuck(market)
                .onSuccess { cleared = it; vm.refresh() }
                .onFailure { actionError = ApiClient.failureOf(it).message }
            load()
            busy = false
            onDone()
        }
    }

    private fun watch() {
        watcher?.cancel()
        watching = true
        watcher = scope.launch {
            var seen = false
            var polls = 0
            try {
                while (true) {
                    delay(SyncWords.POLL_SECONDS * 1000)
                    polls++
                    val now = load() ?: continue
                    if (now.running) seen = true
                    if (!SyncWords.keepPolling(now.running, seen, polls)) break
                }
            } finally {
                watching = false
            }
            vm.refresh()
        }
    }
}

@Composable
fun rememberJobs(vm: AppViewModel, market: String?, key: Any? = Unit): JobsHolder {
    val scope = rememberCoroutineScope()
    val holder = remember { JobsHolder(vm, scope) }
    if (holder.market != market) {
        // another market: forget the old market's job until the new one loads
        holder.market = market
        holder.forget()
    }
    LaunchedEffect(market, key) { holder.load() }
    return holder
}

fun kindColor(c: FColors, kind: SyncWords.Kind): Color = when (kind) {
    SyncWords.Kind.RUNNING -> c.accent
    SyncWords.Kind.STUCK -> c.warn
    SyncWords.Kind.DONE -> c.gain
    SyncWords.Kind.FAILED -> c.loss
    SyncWords.Kind.HOLIDAY, SyncWords.Kind.NONE -> c.muted
}

/**
 * The Market sync page: state, prices up to, the user's accounts, recent syncs, and for the owner only
 * Sync now and Fix stuck sync.
 */
@Composable
fun MarketSyncPage(vm: AppViewModel, onBack: () -> Unit, onMarketSetup: () -> Unit) {
    val c = FTheme.colors
    val me by vm.me.collectAsStateWithLifecycle()
    val data by vm.data.collectAsStateWithLifecycle()
    // The dropdown starts on the home market (India); the list comes from GET /markets.
    var chosen by rememberSaveable { mutableStateOf<String?>(null) }
    val market = Markets.selected(data.markets, chosen)
    val h = rememberJobs(vm, market?.name)
    var confirming by remember { mutableStateOf(false) }
    val jobs = h.jobs
    val running = h.running
    val owner = me?.isOwner == true
    val footer: (@Composable () -> Unit)? = if (jobs == null || !owner) null else {
        {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                if (jobs.stuck && !running) {
                    SecondaryButton("Fix stuck sync", { confirming = true }, enabled = !h.busy)
                }
                PrimaryButton("Sync now", { market?.let { m -> h.start { vm.runPass(m.name) } } }, enabled = !running && !h.busy)
            }
        }
    }
    PageFrame("Market sync", onBack, footer = footer) {
        MarketDropdown(data.markets, market?.name, { chosen = it })
        h.failure?.let {
            if (it.marketNotSetUp) NotSetUpCard(owner, onMarketSetup) else FailureCard(it.message, it.network) { h.reload() }
        }
        if (jobs == null) {
            if (h.failure == null) Text("Loading the market sync…", style = FType.label, color = c.muted)
            return@PageFrame
        }
        val kind = if (h.watching) SyncWords.Kind.RUNNING else SyncWords.state(jobs)
        val color = kindColor(c, kind)
        FCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Box(Modifier.padding(horizontal = 6.dp)) { LiveDot(color, 10.dp) }
                Column(Modifier.weight(1f)) {
                    Text("Market sync", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                    Text(
                        jobs.loadedThrough?.let { "Prices up to ${Format.shortDate(it)}" } ?: "No prices loaded yet",
                        style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text,
                    )
                }
                StatusChip(SyncWords.word(kind), color)
            }
            SurveillanceWords.warning(jobs, market)?.let {
                Text(
                    it,
                    style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.warn,
                    modifier = Modifier.padding(top = 10.dp),
                )
            }
            if (h.watching) {
                Text(
                    "Refreshing every few seconds until the pass ends.",
                    style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
                    modifier = Modifier.padding(top = 10.dp),
                )
            }
        }
        h.actionError?.let { StatusBanner("Not done.", it, c.loss, Modifier.fillMaxWidth()) }
        h.cleared?.forEach { row ->
            val k = SyncWords.run(row.status, false)
            StatusBanner(
                "${SyncWords.word(k)}.",
                "The sync for ${Format.shortDate(row.runDate)} is now ${SyncWords.word(k).lowercase()}.",
                kindColor(c, k),
                Modifier.fillMaxWidth(),
            )
        }

        SectionHeader("Accounts")
        if (jobs.accounts.isEmpty()) {
            Text("No accounts yet.", style = FType.label, color = c.muted)
        }
        jobs.accounts.forEach { a ->
            FCard(Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Text(
                        "${a.name} · processed through ${processedText(a)}",
                        style = FType.body.copy(fontSize = FType.body.fontSize * 0.95f, fontWeight = FontWeight.Bold),
                        color = if (a.behind) c.warn else c.text,
                        modifier = Modifier.weight(1f),
                    )
                    if (a.behind) StatusChip("Behind", c.warn)
                }
                val inactive = StrategyWords.inactive(data.accounts.firstOrNull { it.accountId == a.accountId })
                AccountJobExtras(a, running, h.busy, catchUp = !inactive) { h.start { vm.catchUp(a.accountId) } }
            }
        }

        SectionHeader("Recent syncs")
        if (jobs.runs.isEmpty()) {
            Text("No syncs yet.", style = FType.label, color = c.muted)
        } else {
            FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
                jobs.runs.forEachIndexed { i, run ->
                    RunRow(run, jobs.running)
                    if (i < jobs.runs.size - 1) Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
                }
            }
        }
    }

    if (confirming && jobs != null && owner) {
        ClearSheet(jobs, h.busy, onDismiss = { confirming = false }, onConfirm = { h.clearStuck { confirming = false } })
    }
}

fun processedText(a: JobAccount): String = a.processedThrough?.let(Format::shortDate) ?: "no day yet"

/**
 * Under an account line: its last failure in loss colour, and Catch up when it is behind (never for an
 * inactive account: catchUp false).
 */
@Composable
fun AccountJobExtras(a: JobAccount, running: Boolean, busy: Boolean, catchUp: Boolean = true, onCatchUp: () -> Unit) {
    val c = FTheme.colors
    a.lastFailure?.let { f ->
        val on = f.session?.let { " on ${Format.shortDate(it)}" }.orEmpty()
        Text(
            "Failed$on: ${f.reason.orEmpty()}".trimEnd(' ', ':'),
            style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Medium),
            color = c.loss,
            modifier = Modifier.padding(top = 6.dp),
        )
    }
    if (a.behind && catchUp) {
        SecondaryButton("Catch up", onCatchUp, Modifier.padding(top = 12.dp), enabled = !running && !busy)
    }
}

@Composable
private fun RunRow(run: JobRun, running: Boolean) {
    val c = FTheme.colors
    val kind = SyncWords.run(run.status, running)
    Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(Format.shortDate(run.runDate), style = FType.value, color = c.text, modifier = Modifier.weight(1f))
            StatusChip(SyncWords.word(kind), kindColor(c, kind))
        }
        val finished = Format.time(run.finished)?.let { " · finished $it" }.orEmpty()
        Text(
            SyncWords.retries(run.retries) + finished,
            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
            modifier = Modifier.padding(top = 3.dp),
        )
        run.message?.takeIf { it.isNotBlank() }?.let {
            Text(it, style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f), color = c.text, modifier = Modifier.padding(top = 4.dp))
        }
    }
}

/** The confirm sheet for Fix stuck sync: what will happen to each stuck row. */
@Composable
private fun ClearSheet(jobs: Jobs, busy: Boolean, onDismiss: () -> Unit, onConfirm: () -> Unit) {
    val c = FTheme.colors
    val stuck = jobs.runs.filter { it.status == "IN_PROGRESS" }
    FSheet(onDismiss) {
        Text("Fix the stuck sync?", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text)
        Text(
            "A sync started and did not finish, and no sync is in progress now.",
            style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted,
        )
        stuck.forEach { row ->
            val day = Format.shortDate(row.runDate)
            val sealed = jobs.loadedThrough != null && row.runDate <= jobs.loadedThrough
            if (sealed) {
                StatusBanner("Done.", "The prices for $day were loaded, so the sync is marked done and the accounts process $day on the next pass.", c.gain, Modifier.fillMaxWidth())
            } else {
                StatusBanner("Failed.", "The prices for $day were not loaded, so the sync is marked failed and the next pass loads $day again.", c.loss, Modifier.fillMaxWidth())
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            SecondaryButton("Cancel", onDismiss, Modifier.weight(1f))
            PrimaryButton("Fix", onConfirm, Modifier.weight(1f), enabled = !busy)
        }
    }
}
