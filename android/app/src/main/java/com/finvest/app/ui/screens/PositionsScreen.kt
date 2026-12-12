package com.finvest.app.ui.screens

import com.finvest.app.ui.components.LocalCurrency
import com.finvest.app.ui.components.LocalMarket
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.finvest.app.data.AppData
import com.finvest.app.net.ClosedTrade
import com.finvest.app.net.Position
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.ChoiceChip
import com.finvest.app.ui.components.DeckHeader
import com.finvest.app.ui.components.DetailLine
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.InfoChip
import com.finvest.app.ui.components.MiniMeter
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.NoticeCard
import com.finvest.app.ui.components.PriceMeter
import com.finvest.app.ui.components.ResultBar
import com.finvest.app.ui.components.RowStory
import com.finvest.app.ui.components.ScreenHeader
import com.finvest.app.ui.components.SegmentedControl
import com.finvest.app.ui.components.StubFact
import com.finvest.app.ui.components.SurveillanceChip
import com.finvest.app.ui.components.TabBody
import com.finvest.app.ui.components.TicketCardShell
import com.finvest.app.ui.components.TicketDeck
import com.finvest.app.ui.components.TicketRow
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.components.rise
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.DeckLoop
import com.finvest.app.util.Figures
import com.finvest.app.util.Format
import com.finvest.app.util.Reasons
import com.finvest.app.util.SurveillanceWords

/** Positions: Open and Closed, as a deck of ticket cards or a list of ticket rows. */
@Composable
fun PositionsScreen(data: AppData, vm: AppViewModel, view: Int, onView: (Int) -> Unit, onOpen: (String) -> Unit) {
    val c = FTheme.colors
    var openIndex by rememberSaveable(data.currentId) { mutableIntStateOf(0) }
    var closedIndex by rememberSaveable(data.currentId) { mutableIntStateOf(0) }
    var openCards by rememberSaveable { mutableStateOf(true) }
    var closedCards by rememberSaveable { mutableStateOf(true) }
    var filter by rememberSaveable { mutableIntStateOf(0) } // 0 all, 1 wins, 2 losses
    val latest = data.values.lastOrNull()?.date ?: data.account?.latestDaily?.date

    TabBody(refreshing = data.loading, onRefresh = vm::refresh) {
        ScreenHeader(if (latest != null) "Prices of ${Format.shortDate(latest)}" else "No prices yet", "Positions")
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        SegmentedControl(
            listOf("Open · ${data.positions.size}", "Closed · ${data.trades.size}"),
            view, onView, Modifier.rise(),
        )
        if (view == 0) {
            val open = data.positions
            if (open.isEmpty()) {
                NoticeCard(FIcons.POSITIONS, "No open positions", "Positions appear here after a buy fills.")
            } else {
                val i = DeckLoop.wrap(openIndex, open.size)
                Box(Modifier.rise(140)) {
                    DeckHeader(DeckLoop.counter(i, open.size), "Open positions", openCards) { openCards = !openCards }
                }
                if (openCards) {
                    Box(Modifier.rise(180)) {
                        TicketDeck(open, i, { openIndex = it }, 262.dp, onOpen = { onOpen(it.positionId) }, hint = HINT_OPEN) { OpenCard(it) }
                    }
                } else {
                    open.forEachIndexed { j, p -> OpenRow(p, Modifier.rise(60 + j * 45)) { onOpen(p.positionId) } }
                }
            }
        } else {
            val all = data.trades
            if (all.isEmpty()) {
                NoticeCard(FIcons.SWAP, "No closed trades yet", "Finished trades are listed here.")
            } else {
                Row(Modifier.rise(100), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("All", "Wins", "Losses").forEachIndexed { k, label ->
                        ChoiceChip(label, filter == k, { filter = k; closedIndex = 0 })
                    }
                }
                val shown = all.filter {
                    when (filter) {
                        1 -> Figures.isWin(it)
                        2 -> !Figures.isWin(it)
                        else -> true
                    }
                }
                val i = DeckLoop.wrap(closedIndex, shown.size)
                Box(Modifier.rise(140)) {
                    DeckHeader(DeckLoop.counter(i, shown.size), "Closed trades · Profit factor ${profitFactorText(all)}", closedCards) { closedCards = !closedCards }
                }
                if (shown.isEmpty()) {
                    Text("No trades match this filter.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth().padding(20.dp))
                } else if (closedCards) {
                    Box(Modifier.rise(180)) {
                        TicketDeck(shown, i, { closedIndex = it }, 248.dp, onOpen = null, hint = HINT_CLOSED) { ClosedCard(it) }
                    }
                } else {
                    shown.forEachIndexed { j, t -> ClosedRow(t, Modifier.rise(60 + j * 45)) }
                }
            }
        }
    }
}

/** The hint below the deck buttons; closed trades have no page to open. */
const val HINT_OPEN = "Swipe the card or use the arrows · tap for details"
private const val HINT_CLOSED = "Swipe the card or use the arrows"

private fun nearStop(p: Position)= (p.distanceToStopPct ?: 100.0) < 6.0

@Composable
private fun OpenCard(p: Position) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val pnl = p.pnlAmount
    val up = (pnl ?: 0.0) >= 0
    val locked = Figures.lockedIfStopped(p)
    TicketCardShell(
        262.dp,
        story = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Monogram(Format.mono(p.symbol), 46.dp)
                Column(Modifier.weight(1f)) {
                    Text(p.symbol, style = FType.symbol.copy(fontSize = FType.sectionTitle.fontSize), color = c.text, maxLines = 1)
                    Row(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                        InfoChip("Since ${Format.dayMonth(p.entryDate)}", if (nearStop(p)) c.warn else c.muted)
                        if (SurveillanceWords.showChip(p)) SurveillanceChip(LocalMarket.current?.restrictionLabel.orEmpty())
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(pnl?.let { Format.signedMoney(it, cur) } ?: Format.DASH, style = FType.cardNumber, color = if (pnl == null) c.muted else if (up) c.gain else c.loss, modifier = Modifier.weight(1f))
                p.pnlPct?.let { PnlPill(it) }
            }
            Column {
                PriceMeter(p.currentStop, p.entryPrice, p.lastClose)
                Row(Modifier.fillMaxWidth().padding(top = 9.dp)) {
                    LabelValue("Stop ", Format.price(p.currentStop, cur), c.text, Modifier.weight(1f))
                    LabelValue("Last ", p.lastClose?.let { Format.price(it, cur) } ?: Format.DASH, lastColor(p))
                }
            }
        },
        stub = {
            StubFact("Shares", p.sharesRemaining.toString())
            StubFact("Entry", Format.price(p.entryPrice, cur))
            StubFact(if (locked >= 0) "Locked if stopped" else "If stopped", Format.signedMoney(locked, cur), if (locked >= 0) c.gain else c.loss, end = true)
        },
    )
}

@Composable
fun lastColor(p: Position) = FTheme.colors.let { c -> if (p.lastClose == null) c.muted else if (p.lastClose >= p.entryPrice) c.gain else c.loss }

@Composable
fun LabelValue(label: String, value: String, valueColor: androidx.compose.ui.graphics.Color, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Text(
        androidx.compose.ui.text.buildAnnotatedString {
            append(label)
            pushStyle(androidx.compose.ui.text.SpanStyle(color = valueColor, fontWeight = FontWeight.Bold))
            append(value)
            pop()
        },
        style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = modifier,
    )
}

@Composable
private fun OpenRow(p: Position, modifier: Modifier, onClick: () -> Unit) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val pnl = p.pnlAmount
    val up = (pnl ?: 0.0) >= 0
    TicketRow(
        barColor = if (up) c.gain else c.loss,
        stubFigure = pnl?.let { Format.signedMoney(it, cur) } ?: Format.DASH,
        stubCaption = p.pnlPct?.let(Format::pct) ?: Format.DASH,
        stubFigureColor = if (pnl == null) c.muted else if (up) c.gain else c.loss,
        onClick = onClick,
        modifier = modifier,
        stubMinWidth = 106.dp,
    ) {
        Monogram(Format.mono(p.symbol))
        RowStory {
            Text(p.symbol, style = FType.symbol, color = c.text, maxLines = 1)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                InfoChip("Since ${Format.dayMonth(p.entryDate)}", if (nearStop(p)) c.warn else c.muted)
                if (SurveillanceWords.showChip(p)) SurveillanceChip(LocalMarket.current?.restrictionLabel.orEmpty())
            }
            MiniMeter(p.currentStop, p.entryPrice, p.lastClose, Modifier.fillMaxWidth(0.8f))
        }
    }
}

@Composable
private fun ClosedCard(t: ClosedTrade) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val win = Figures.isWin(t)
    val col = if (win) c.gain else c.loss
    val held = Format.daysBetween(t.entryDate, t.exitDate)
    TicketCardShell(
        248.dp,
        story = {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Monogram(Format.mono(t.symbol), 46.dp)
                Column(Modifier.weight(1f)) {
                    Text(t.symbol, style = FType.symbol.copy(fontSize = FType.sectionTitle.fontSize), color = c.text, maxLines = 1)
                    val why = Reasons.words(t.exitReason)
                    if (why.isNotEmpty() || t.rMultiple != null) {
                        Row(Modifier.padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            if (why.isNotEmpty()) InfoChip(why, c.muted)
                            t.rMultiple?.let { InfoChip(Format.rMultiple(it), col) }
                        }
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(Format.signedMoney(t.netPnl, cur), style = FType.cardNumber, color = col, modifier = Modifier.weight(1f))
                ResultPill(win)
            }
            Column {
                ResultBar(t.returnPct ?: 0.0, win)
                Row(Modifier.fillMaxWidth().padding(top = 8.dp)) {
                    Text("${Format.dayMonth(t.entryDate)} → ${Format.dayMonth(t.exitDate)}", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.weight(1f))
                    if (held != null) Text("Held ${Format.days(held)}", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                }
            }
        },
        stub = {
            StubFact("Bought", Format.price(t.entryPrice, cur))
            StubFact("Sold", Format.price(t.exitPrice, cur))
            StubFact("Return", t.returnPct?.let(Format::pct) ?: Format.DASH, col, end = true)
        },
    )
}

@Composable
private fun ResultPill(win: Boolean) {
    val c = FTheme.colors
    Text(
        if (win) "Win" else "Loss",
        style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold),
        color = if (win) c.accentInk else c.text,
        modifier = (if (win) Modifier.goldPill() else Modifier.pill(c.chip)).padding(horizontal = 12.dp, vertical = 6.dp),
    )
}

@Composable
private fun ClosedRow(t: ClosedTrade, modifier: Modifier) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val win = Figures.isWin(t)
    val col = if (win) c.gain else c.loss
    val held = Format.daysBetween(t.entryDate, t.exitDate)
    TicketRow(
        barColor = col,
        stubFigure = Format.signedMoney(t.netPnl, cur),
        stubCaption = t.returnPct?.let(Format::pct) ?: Format.DASH,
        stubFigureColor = col,
        stubCaptionColor = col,
        onClick = null,
        modifier = modifier,
        height = 84.dp,
        stubMinWidth = 100.dp,
    ) {
        Monogram(Format.mono(t.symbol))
        RowStory {
            Text(t.symbol, style = FType.symbol, color = c.text, maxLines = 1)
            DetailLine("${Format.dayMonth(t.entryDate)} → ${Format.dayMonth(t.exitDate)}" + (held?.let { " · ${Format.days(it)}" } ?: ""))
            t.rMultiple?.let { DetailLine(Format.rMultiple(it), col) }
        }
    }
}
