package com.finvest.app.ui.screens

import com.finvest.app.net.Currency
import com.finvest.app.ui.components.LocalCurrency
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
import androidx.compose.runtime.mutableIntStateOf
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
import com.finvest.app.ui.components.DeckHeader
import com.finvest.app.ui.components.DetailLine
import com.finvest.app.ui.components.StubFact
import com.finvest.app.ui.components.TicketCardShell
import com.finvest.app.ui.components.TicketDeck
import com.finvest.app.util.DeckLoop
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
import com.finvest.app.util.Reasons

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
    var cards by rememberSaveable { mutableStateOf(true) }
    var index by rememberSaveable(data.currentId, filter) { mutableIntStateOf(0) }
    val all = data.suggestions
    val counts = all.groupingBy(Figures::state).eachCount()
    val pending = counts[TicketState.PENDING] ?: 0
    val strategyNames = (data.account?.strategyIds ?: emptyList()).map(data::strategyName)

    TabBody(refreshing = data.loading, onRefresh = vm::refresh) {
        ScreenHeader(strategyNames.joinToString(" Â· ").ifEmpty { "No strategy" }, "Suggestions")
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
        val visible = Figures.shownSuggestions(all, active)
        if (visible.isEmpty()) {
            NoticeCard(FIcons.SUGGESTIONS, "No suggestions yet", "${strategyNames.firstOrNull() ?: "The strategy"} looks for trades on its own rhythm.")
        } else {
            val i = DeckLoop.wrap(index, visible.size)
            Box(Modifier.rise(100)) {
                DeckHeader(DeckLoop.counter(i, visible.size), if (active == null) "All suggestions" else "${active.word} suggestions", cards) { cards = !cards }
            }
            if (cards) {
                Box(Modifier.rise(140)) {
                    TicketDeck(visible, i, { index = it }, 262.dp, onOpen = { open = it.ticketId }, hint = HINT_OPEN) { SuggestionCard(it) }
                }
            }
        }
        // List view: grouped by signal date; the API already orders newest first, then rank
        if (!cards) visible.groupBy { it.signalDate }.forEach { (date, items) ->
            val group = all.filter { it.signalDate == date }
            val names = group.map { data.strategyName(it.strategyId) }.distinct().joinToString(" Â· ")
            val fill = group.firstNotNullOfOrNull { it.fillDate }
            val sub = if (fill != null) "$names Â· filled ${Format.shortDate(fill)}" else "$names Â· waiting for the next open"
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

/** The ticket's stored reason in plain words, or null when it has none. */
private fun reasonWords(t: Suggestion): String? = Reasons.words(t.reason).ifEmpty { null }

/** The plain words as a sentence for the banner. */
private fun sentence(words: String?): String? = words?.let { if (it.endsWith('.')) it else "$it." }

/** The shares line, the same on rows and cards. */
private fun sharesLine(t: Suggestion, cur: Currency): String {
    val planned = t.sharesPlanned ?: 0
    val bought = t.sharesBought ?: 0
    return when (Figures.state(t)) {
        TicketState.BLOCKED -> reasonWords(t) ?: "Not bought"
        TicketState.CANCELLED -> reasonWords(t) ?: "Not bought"
        TicketState.REDUCED -> "$bought of $planned shares bought"
        TicketState.FILLED -> "${Format.shares(bought)} at ${t.fillPrice?.let { Format.price(it, cur) } ?: Format.DASH}"
        TicketState.PENDING -> "${Format.shares(planned)} at the open"
    }
}

private fun notBought(t: Suggestion) = Figures.state(t).let { it == TicketState.BLOCKED || it == TicketState.CANCELLED }

private fun amountText(t: Suggestion, cur: Currency): String =
    if (notBought(t)) Format.DASH else Figures.ticketAmount(t)?.let { Format.money(it, cur) } ?: Format.DASH

private fun amountCaption(t: Suggestion): String = when (Figures.state(t)) {
    TicketState.BLOCKED, TicketState.CANCELLED -> "nothing bought"
    TicketState.PENDING -> "to invest"
    else -> "invested"
}

/** One suggestion as a ticket card: the story above the cut, signal price, stop and risk in the stub. */
@Composable
private fun SuggestionCard(t: Suggestion) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val state = Figures.state(t)
    val col = stateColor(c, state)
    TicketCardShell(
        262.dp,
        story = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Monogram(Format.mono(t.symbol), 46.dp)
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(t.symbol, style = FType.symbol.copy(fontSize = FType.sectionTitle.fontSize), color = c.text, maxLines = 1)
                        SideTag("BUY", c.gain)
                    }
                    StatusChip(state.word, col)
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom) {
                Column(Modifier.weight(1f)) {
                    Text(amountText(t, cur), style = FType.cardNumber, color = if (notBought(t)) c.muted else c.text, maxLines = 1)
                    Text(amountCaption(t), style = FType.label, color = c.muted)
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.weight(1f)) { DetailLine(sharesLine(t, cur)) }
                DetailLine("Signal ${Format.shortDate(t.signalDate)}")
            }
        },
        stub = {
            StubFact("Signal price", t.referencePrice?.let { Format.price(it, cur) } ?: Format.DASH)
            StubFact("Stop price", t.stop?.let { Format.price(it, cur) } ?: Format.DASH)
            StubFact("Risk", Figures.ticketRisk(t)?.let { Format.money(it, cur) } ?: Format.DASH, end = true)
        },
    )
}

@Composable
private fun SuggestionRow(t: Suggestion, modifier: Modifier, onClick: () -> Unit) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val state = Figures.state(t)
    val col = stateColor(c, state)
    val line = sharesLine(t, cur)
    TicketRow(
        barColor = col,
        stubFigure = amountText(t, cur),
        stubCaption = amountCaption(t),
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
    val cur = LocalCurrency.current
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
                Text(listOfNotNull(t.sector, strategy).joinToString(" Â· "), style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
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
            add(Triple("Signal price", t.referencePrice?.let { Format.price(it, cur) } ?: Format.DASH, c.text))
            t.fillPrice?.let { add(Triple("Fill price", Format.price(it, cur), c.text)) }
            add(Triple("Stop price", t.stop?.let { Format.price(it, cur) } ?: Format.DASH, c.text))
            add(Triple("Amount", Figures.ticketAmount(t)?.let { Format.money(it, cur) } ?: Format.DASH, c.text))
            val risk = Figures.ticketRisk(t)
            val riskText = when {
                risk == null -> Format.DASH
                value != null && value > 0 -> "${Format.money(risk, cur)} Â· ${Format.plainPct(risk / value * 100)}"
                else -> Format.money(risk, cur)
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
        val reason = sentence(reasonWords(t))
        val note = when (state) {
            TicketState.PENDING -> reason ?: "Waiting for the next open."
            TicketState.FILLED -> reason ?: "Bought as planned."
            TicketState.REDUCED -> listOfNotNull(reason, t.reducedReason).joinToString(" ").ifEmpty {
                "Bought ${t.sharesBought ?: 0} of ${t.sharesPlanned ?: 0} shares."
            }
            TicketState.BLOCKED -> reason ?: "Not bought."
            TicketState.CANCELLED -> reason ?: "Not bought."
        }
        val banner = if (state != TicketState.REDUCED && t.reducedReason != null) "$note ${t.reducedReason}" else note
        StatusBanner("${state.word}.", banner, col)
    }
}
