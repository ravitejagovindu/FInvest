package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.finvest.app.data.AppData
import com.finvest.app.net.Suggestion
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.DetailLine
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FSheet
import com.finvest.app.ui.components.FactTile
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.FilterChips
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.NoticeCard
import com.finvest.app.ui.components.RowStory
import com.finvest.app.ui.components.ScreenHeader
import com.finvest.app.ui.components.SideTag
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.StatusChip
import com.finvest.app.ui.components.TabBody
import com.finvest.app.ui.components.TicketRow
import com.finvest.app.ui.components.rise
import com.finvest.app.ui.theme.FColors
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Figures
import com.finvest.app.util.Figures.TicketState
import com.finvest.app.util.Format

fun stateColor(c: FColors, s: TicketState): Color = when (s) {
    TicketState.PENDING -> c.accent
    TicketState.FILLED -> c.gain
    TicketState.REDUCED -> c.warn
    TicketState.BLOCKED -> c.loss
    TicketState.CANCELLED -> c.muted
}

private val FILTERS = listOf(null, TicketState.PENDING, TicketState.FILLED, TicketState.REDUCED, TicketState.BLOCKED)

/** Suggestions: filter chips with counts, tickets grouped by signal date, newest first. */
@Composable
fun SuggestionsScreen(data: AppData, vm: AppViewModel) {
    val c = FTheme.colors
    var filter by rememberSaveable { mutableStateOf<String?>(null) }
    var open by rememberSaveable { mutableStateOf<String?>(null) }
    val all = data.suggestions
    val counts = all.groupingBy(Figures::state).eachCount()
    val pending = counts[TicketState.PENDING] ?: 0
    val strategyNames = (data.account?.strategyIds ?: emptyList()).map(data::strategyName)

    TabBody(refreshing = data.loading, onRefresh = vm::refresh) {
        ScreenHeader(strategyNames.joinToString(" · ").ifEmpty { "No strategy" }, "Suggestions")
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        if (pending > 0) {
            Row(
                Modifier.fillMaxWidth().rise().clip(FShapes.sm).background(c.chip).padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                FIcon(FIcons.SUGGESTIONS, c.accent, 18.dp)
                Text("$pending waiting for the next open", style = FType.value.copy(fontSize = FType.value.fontSize * 0.97f), color = c.text)
            }
        }
        // A chip with count zero is hidden; All always shows.
        val shown = FILTERS.filter { it == null || (counts[it] ?: 0) > 0 }
        val active = shown.firstOrNull { it?.name == filter }
        FilterChips(
            shown.map { s ->
                val label = if (s == null) "All ${all.size}" else "${s.word} ${counts[s] ?: 0}"
                label to (s == active)
            },
            onSelect = { filter = shown[it]?.name },
            modifier = Modifier.rise(60),
        )
        val visible = all.filter { active == null || Figures.state(it) == active }
        if (visible.isEmpty()) {
            NoticeCard(FIcons.SUGGESTIONS, "No suggestions yet", "${strategyNames.firstOrNull() ?: "The strategy"} looks for trades on its own rhythm.")
        }
        // grouped by signal date; the API already orders newest first, then rank
        visible.groupBy { it.signalDate }.forEach { (date, items) ->
            val group = all.filter { it.signalDate == date }
            val names = group.map { data.strategyName(it.strategyId) }.distinct().joinToString(" · ")
            val fill = group.firstNotNullOfOrNull { it.fillDate }
            val sub = if (fill != null) "$names · filled ${Format.shortDate(fill)}" else "$names · waiting for the next open"
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 2.dp).rise(), verticalAlignment = Alignment.Bottom) {
                    Text(Format.shortDate(date), style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text, modifier = Modifier.padding(end = 10.dp))
                    Text(sub, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, maxLines = 1, modifier = Modifier.weight(1f), textAlign = androidx.compose.ui.text.style.TextAlign.End)
                }
                items.forEachIndexed { j, t -> SuggestionRow(t, Modifier.rise(80 + j * 50)) { open = t.ticketId } }
            }
        }
    }

    val selected = all.firstOrNull { it.ticketId == open }
    if (selected != null) SuggestionSheet(selected, data, onDismiss = { open = null })
}

@Composable
private fun SuggestionRow(t: Suggestion, modifier: Modifier, onClick: () -> Unit) {
    val c = FTheme.colors
    val state = Figures.state(t)
    val col = stateColor(c, state)
    val planned = t.sharesPlanned ?: 0
    val bought = t.sharesBought ?: 0
    val line = when (state) {
        TicketState.BLOCKED -> t.reason ?: "Not bought"
        TicketState.CANCELLED -> t.reason ?: "Not bought"
        TicketState.REDUCED -> "$bought of $planned shares bought"
        TicketState.FILLED -> "${Format.shares(bought)} at ${t.fillPrice?.let(Format::price) ?: Format.DASH}"
        TicketState.PENDING -> "${Format.shares(planned)} at the open"
    }
    val notBought = state == TicketState.BLOCKED || state == TicketState.CANCELLED
    TicketRow(
        barColor = col,
        stubFigure = if (notBought) Format.DASH else Figures.ticketAmount(t)?.let(Format::inr) ?: Format.DASH,
        stubCaption = when (state) {
            TicketState.BLOCKED, TicketState.CANCELLED -> "nothing bought"
            TicketState.PENDING -> "to invest"
            else -> "invested"
        },
        onClick = onClick,
        modifier = modifier,
        stubMinWidth = 92.dp,
    ) {
        Monogram(Format.mono(t.symbol))
        RowStory {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(t.symbol, style = FType.symbol, color = c.text, maxLines = 1)
                SideTag("BUY", c.gain)
            }
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                StatusChip(state.word, col)
                Box(Modifier.weight(1f)) { DetailLine(line) }
            }
        }
    }
}

/** The suggestion sheet: header, fact tiles, one status banner. */
@Composable
private fun SuggestionSheet(t: Suggestion, data: AppData, onDismiss: () -> Unit) {
    val c = FTheme.colors
    val state = Figures.state(t)
    val col = stateColor(c, state)
    val strategy = data.strategyName(t.strategyId)
    val value = data.account?.value
    FSheet(onDismiss) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Monogram(Format.mono(t.symbol), 52.dp)
            Column(Modifier.weight(1f)) {
                Text(t.symbol, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.38f), color = c.text)
                Text(listOfNotNull(t.sector, strategy).joinToString(" · "), style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
            }
            SideTag("BUY", c.gain, large = true)
        }
        val facts = buildList {
            add(Triple("Side", "Buy", c.text))
            add(Triple("Status", state.word, col))
            add(Triple("Shares planned", t.sharesPlanned?.toString() ?: Format.DASH, c.text))
            if (state == TicketState.FILLED || state == TicketState.REDUCED) {
                add(Triple("Shares bought", t.sharesBought?.toString() ?: Format.DASH, if (state == TicketState.REDUCED) c.warn else c.text))
            }
            add(Triple("Signal price", t.referencePrice?.let(Format::price) ?: Format.DASH, c.text))
            t.fillPrice?.let { add(Triple("Fill price", Format.price(it), c.text)) }
            add(Triple("Stop price", t.stop?.let(Format::price) ?: Format.DASH, c.text))
            add(Triple("Amount", Figures.ticketAmount(t)?.let(Format::inr) ?: Format.DASH, c.text))
            val risk = Figures.ticketRisk(t)
            val riskText = when {
                risk == null -> Format.DASH
                value != null && value > 0 -> "${Format.inr(risk)} · ${Format.plainPct(risk / value * 100)}"
                else -> Format.inr(risk)
            }
            add(Triple("Risk", riskText, c.text))
            add(Triple("Strategy", strategy, c.text))
        }
        facts.chunked(2).forEach { pair ->
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                pair.forEach { (k, v, col2) -> FactTile(k, v, col2, Modifier.weight(1f)) }
                if (pair.size == 1) Box(Modifier.weight(1f))
            }
        }
        val note = when (state) {
            TicketState.PENDING -> t.reason ?: "Waiting for the next open."
            TicketState.FILLED -> t.reason ?: "Bought as planned."
            TicketState.REDUCED -> listOfNotNull(t.reason, t.reducedReason).joinToString(" ").ifEmpty {
                "Bought ${t.sharesBought ?: 0} of ${t.sharesPlanned ?: 0} shares."
            }
            TicketState.BLOCKED -> t.reason ?: "Not bought."
            TicketState.CANCELLED -> t.reason ?: "Not bought."
        }
        val banner = if (state != TicketState.REDUCED && t.reducedReason != null) "$note ${t.reducedReason}" else note
        StatusBanner("${state.word}.", banner, col)
    }
}
