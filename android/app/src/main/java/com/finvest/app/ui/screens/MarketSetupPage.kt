package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.net.ApiClient
import com.finvest.app.net.SetupAction
import com.finvest.app.net.SetupName
import com.finvest.app.net.SetupRequest
import com.finvest.app.net.SetupResult
import com.finvest.app.net.SetupState
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.KeyValueRow
import com.finvest.app.ui.components.LimitBar
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.FilterChips
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.SetupWords
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.ZoneOffset

/**
 * Market setup (owner only): a market's state, and Create data, Fill history and Copy to backtest. The page
 * loads once when it opens, when the market changes and when Refresh is tapped; it never refreshes by itself.
 */
@Composable
fun MarketSetupPage(vm: AppViewModel, onBack: () -> Unit) {
    val c = FTheme.colors
    val me by vm.me.collectAsStateWithLifecycle()
    val data by vm.data.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    // The name shown is the one last shown (home to start with); the text field holds what is being typed.
    var shown by rememberSaveable { mutableStateOf<String?>(null) }
    var typed by rememberSaveable { mutableStateOf<String?>(null) }
    val name = shown ?: Markets.home(data.markets)?.name
    var names by remember { mutableStateOf<List<SetupName>>(emptyList()) }
    var state by remember(name) { mutableStateOf<SetupState?>(null) }
    var failure by remember(name) { mutableStateOf<ApiClient.Failure?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }
    var actionError by remember(name) { mutableStateOf<String?>(null) }
    var from by rememberSaveable(name) { mutableStateOf<String?>(null) }
    var to by rememberSaveable(name) { mutableStateOf<String?>(null) }
    var confirmCopy by remember { mutableStateOf(false) }
    val owner = me?.isOwner == true

    LaunchedEffect(name, attempt, owner) {
        val now = name ?: return@LaunchedEffect
        if (!owner) return@LaunchedEffect
        vm.setupMarkets().onSuccess { names = it }
        vm.marketSetup(now)
            .onSuccess { state = it; failure = null }
            .onFailure { state = null; failure = ApiClient.failureOf(it) }
    }

    fun start(request: SetupRequest) {
        val now = name ?: return
        if (busy) return
        busy = true
        actionError = null
        scope.launch {
            vm.startMarketSetup(now, request)
                .onFailure { actionError = ApiClient.failureOf(it).message }
            busy = false
            attempt++ // one reload to show the started job; the page does not poll
        }
    }

    PageFrame(
        "Market setup",
        onBack,
        footer = { SecondaryButton("Refresh", { attempt++ }, Modifier.fillMaxWidth(), enabled = !busy) },
    ) {
        if (me != null && !owner) {
            Text("Only the owner can set up a market.", style = FType.label, color = c.muted)
            return@PageFrame
        }
        LabeledField("Market name", typed ?: name.orEmpty(), { typed = it }, placeholder = "e.g. india")
        SecondaryButton("Show this market", { shown = SetupWords.typedName(typed ?: name.orEmpty()); typed = shown; attempt++ }, Modifier.fillMaxWidth(), enabled = !busy && SetupWords.typedName(typed ?: name.orEmpty()).isNotEmpty())
        if (names.isNotEmpty()) {
            Text("Known markets", style = FType.label, color = c.muted)
            FilterChips(names.map { SetupWords.nameChip(it) to (it.name == name) }, { shown = names[it].name; typed = shown })
        }
        failure?.let { FailureCard(it.message, it.network) { attempt++ } }
        val s = state
        if (s == null) {
            if (failure == null) Text("Loading the market setup…", style = FType.label, color = c.muted)
            return@PageFrame
        }
        StateCard(s)
        val job = s.job
        if (s.running && job != null) {
            FCard(Modifier.fillMaxWidth()) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    LiveDot(c.accent, 10.dp)
                    Column(Modifier.weight(1f)) {
                        Text(SetupWords.title(job.action), style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        Text(job.step ?: "Starting", style = FType.value.copy(fontSize = FType.body.fontSize), color = c.text)
                    }
                    StatusChip("Running", c.accent)
                }
                SetupWords.share(job)?.let { LimitBar(it, c.accent, Modifier.padding(top = 12.dp)) }
                val line = listOf(SetupWords.fraction(job), job.currentDay?.let { Format.shortDate(it) }.orEmpty())
                    .filter { it.isNotBlank() }.joinToString(" · ")
                if (line.isNotEmpty()) Text(line, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 8.dp))
                Text("Tap Refresh to see how far it has got.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 4.dp))
            }
        }
        actionError?.let { StatusBanner("Not started.", it, c.loss, Modifier.fillMaxWidth()) }

        val idle = !s.running && !busy
        SectionHeader("Actions")
        FCard(Modifier.fillMaxWidth()) {
            Text("Create data", style = FType.value, color = c.text)
            Text(
                "Makes the market's empty database, reference lists and backtest folder.",
                style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
            )
            PrimaryButton(SetupWords.title(SetupWords.CREATE), { start(SetupRequest(SetupWords.CREATE)) }, Modifier.fillMaxWidth(), enabled = idle && s.actions.create.allowed)
            WhyNot(s.actions.create)
        }
        FCard(Modifier.fillMaxWidth()) {
            Text("Fill history", style = FType.value, color = c.text)
            Text(
                "Loads each trading day of the range through the market's feed.",
                style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                DateField("From", from, { from = it }, Modifier.weight(1f))
                DateField("To", to, { to = it }, Modifier.weight(1f))
            }
            PrimaryButton(
                SetupWords.title(SetupWords.FILL),
                { start(SetupRequest(SetupWords.FILL, from, to)) },
                Modifier.fillMaxWidth().padding(top = 12.dp),
                enabled = idle && s.actions.fill.allowed && SetupWords.datesOk(from, to),
            )
            WhyNot(s.actions.fill)
        }
        FCard(Modifier.fillMaxWidth()) {
            Text("Copy to backtest", style = FType.value, color = c.text)
            Text(
                "Copies the live price data and reference lists into the backtest folder.",
                style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
            )
            SecondaryButton(SetupWords.title(SetupWords.COPY), { confirmCopy = true }, Modifier.fillMaxWidth(), enabled = idle && s.actions.copy.allowed)
            WhyNot(s.actions.copy)
        }

        s.lastResult?.let { ResultCard(it) }
    }

    if (confirmCopy) {
        val label = state?.label ?: name.orEmpty()
        FSheet({ confirmCopy = false }) {
            Text("Copy to backtest?", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.25f), color = c.text)
            Text(SetupWords.copyWarning(label), style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                SecondaryButton("Cancel", { confirmCopy = false }, Modifier.weight(1f))
                PrimaryButton("Copy", { confirmCopy = false; start(SetupRequest(SetupWords.COPY)) }, Modifier.weight(1f))
            }
        }
    }
}

/** The core's words under a disabled button (nothing when the action is allowed). */
@Composable
private fun WhyNot(action: SetupAction) {
    val text = SetupWords.whyNot(action) ?: return
    Text(text, style = FType.label.copy(fontWeight = FontWeight.Medium), color = FTheme.colors.muted, modifier = Modifier.padding(top = 8.dp))
}

@Composable
private fun StateCard(s: SetupState) {
    val c = FTheme.colors
    FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) {
            Row(Modifier.fillMaxWidth().padding(top = 13.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(s.label, style = FType.sectionTitle, color = c.text, modifier = Modifier.weight(1f))
                StatusChip(if (s.dataCreated) "Data created" else "No data", if (s.dataCreated) c.gain else c.warn)
            }
            KeyValueRow("Enabled", if (s.enabled) "Yes" else "No")
            KeyValueRow("Market source", if (s.hasSource) "Yes" else "Missing")
            KeyValueRow(
                "History",
                if (s.firstDay != null && s.lastDay != null) "${Format.shortDate(s.firstDay)} to ${Format.shortDate(s.lastDay)}" else Format.DASH,
            )
            KeyValueRow("Prices up to", s.sealedThrough?.let { Format.shortDate(it) } ?: Format.DASH)
            KeyValueRow("Backtest copy written", if (s.backtestCopiedAt != null) SetupWords.stamp(s.backtestCopiedAt) else "Never", divider = false)
        }
    }
}

@Composable
private fun ResultCard(r: SetupResult) {
    val c = FTheme.colors
    SectionHeader("Last result")
    FCard(Modifier.fillMaxWidth()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(SetupWords.heading(r), style = FType.value, color = c.text, modifier = Modifier.weight(1f))
            StatusChip(if (SetupWords.ok(r)) "Done" else if (r.finished == null) "Stopped" else "Failed", if (SetupWords.ok(r)) c.gain else c.loss)
        }
        Text(
            "Started ${SetupWords.stamp(r.started)}" + (r.finished?.let { " · finished ${SetupWords.stamp(it)}" }.orEmpty()),
            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 4.dp),
        )
        r.message?.takeIf { it.isNotBlank() }?.let {
            Text(it, style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f), color = c.text, modifier = Modifier.padding(top = 8.dp))
        }
        if (r.action == SetupWords.FILL) {
            DayList("Loaded days", r.loaded)
            DayList("Skipped as not published", r.skipped)
            DayList("Failed days", r.failed)
        }
    }
}

@Composable
private fun DayList(title: String, days: List<String>) {
    val c = FTheme.colors
    Text(title + " (${days.size})", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.muted, modifier = Modifier.padding(top = 10.dp))
    Text(SetupWords.days(days), style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.text, modifier = Modifier.padding(top = 2.dp))
}

/** A date field that opens a date picker; the value is an ISO date (YYYY-MM-DD) or null. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DateField(label: String, value: String?, onPick: (String) -> Unit, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    var open by remember { mutableStateOf(false) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(label, style = FType.label, color = c.muted)
        SecondaryButton(value?.let { Format.shortDate(it) } ?: "Pick a date", { open = true }, Modifier.fillMaxWidth())
    }
    if (open) {
        val initial = Format.date(value)?.atStartOfDay(ZoneOffset.UTC)?.toInstant()?.toEpochMilli()
        val picker = rememberDatePickerState(initialSelectedDateMillis = initial)
        DatePickerDialog(
            onDismissRequest = { open = false },
            confirmButton = {
                TextButton(onClick = {
                    picker.selectedDateMillis?.let { ms ->
                        onPick(Instant.ofEpochMilli(ms).atZone(ZoneOffset.UTC).toLocalDate().toString())
                    }
                    open = false
                }) { Text("OK") }
            },
            dismissButton = { TextButton(onClick = { open = false }) { Text("Cancel") } },
        ) { DatePicker(state = picker) }
    }
}
