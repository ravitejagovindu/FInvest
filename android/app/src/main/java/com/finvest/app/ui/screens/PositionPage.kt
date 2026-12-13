package com.finvest.app.ui.screens

import com.finvest.app.ui.components.LocalCurrency
import com.finvest.app.ui.components.LocalMarket
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FactTile
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.NoticeCard
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PriceMeter
import com.finvest.app.ui.components.SurveillanceChip
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Figures
import com.finvest.app.util.Format
import com.finvest.app.util.SurveillanceWords

/** The position page: value and P&L, the price meter, the facts and a short history. */
@Composable
fun PositionPage(vm: AppViewModel, positionId: String, onBack: () -> Unit) {
    val cur = LocalCurrency.current
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    val p = data.positions.firstOrNull { it.positionId == positionId }
    PageFrame(p?.symbol ?: "Position", onBack) {
        if (p == null) {
            NoticeCard(FIcons.POSITIONS, "This position is closed", "It is no longer open in this account.")
            return@PageFrame
        }
        val value = data.account?.value
        val pnl = p.pnlAmount
        HeroCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Monogram(Format.mono(p.symbol), 46.dp)
                Column {
                    Text(listOfNotNull(p.sector, data.strategyName(p.strategyId)).joinToString(" · "), style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.heroInk2)
                    FoilText(Format.money(Figures.valueNow(p), cur), FType.cardNumber)
                }
            }
            Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                val style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold)
                Text(pnl?.let { Format.signedMoney(it, cur) } ?: Format.DASH, style = style, color = c.accentInk, modifier = Modifier.goldPill().padding(horizontal = 12.dp, vertical = 6.dp))
                Text(p.pnlPct?.let(Format::pct) ?: Format.DASH, style = style, color = c.heroInk, modifier = Modifier.pill(c.heroInk.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 6.dp))
            }
        }

        FCard(Modifier.fillMaxWidth()) {
            Row(Modifier.fillMaxWidth().padding(bottom = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Stop, entry and last close", style = FType.label, color = c.muted, modifier = Modifier.weight(1f))
                if (SurveillanceWords.showChip(p)) SurveillanceChip(LocalMarket.current?.restrictionLabel.orEmpty())
            }
            PriceMeter(p.currentStop, p.entryPrice, p.lastClose, showEntryTick = false)
            Row(Modifier.fillMaxWidth().padding(top = 14.dp)) {
                MeterLabel("Stop", Format.price(p.currentStop, cur), c.loss, Modifier.weight(1f), TextAlign.Start)
                MeterLabel("Entry", Format.price(p.entryPrice, cur), c.text, Modifier.weight(1f), TextAlign.Center)
                MeterLabel("Last", p.lastClose?.let { Format.price(it, cur) } ?: Format.DASH, lastColor(p), Modifier.weight(1f), TextAlign.End)
            }
        }

        val change = Figures.changeIfStopped(p)
        val riskPct = Figures.riskPct(p, value)
        val facts = listOf(
            Triple("Shares", p.sharesRemaining.toString(), c.text),
            Triple("Days held", p.daysHeld.toString(), c.text),
            Triple("Buy price", Format.price(p.entryPrice, cur), c.text),
            Triple("Latest price", p.lastClose?.let { Format.price(it, cur) } ?: Format.DASH, c.text),
            Triple("Invested", Format.money(p.invested ?: (p.entryPrice * p.sharesRemaining), cur), c.text),
            Triple("Current value", p.currentValue?.let { Format.money(it, cur) } ?: Format.DASH, c.text),
            Triple("Stop price", Format.price(p.currentStop, cur), c.text),
            Triple("Value if stop hit", Format.money(Figures.valueIfStopped(p), cur), c.text),
            Triple("Change if stop hit", Format.signedMoney(change, cur), if (change >= 0) c.gain else c.loss),
            Triple("Risk from today", riskPct?.let { "${Format.plainPct(it)} of account" } ?: Format.DASH, c.text),
        )
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            facts.chunked(2).forEach { pair ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    pair.forEach { (k, v, col) -> FactTile(k, v, col, Modifier.weight(1f)) }
                }
            }
        }

        val raised = p.stopIncrement ?: (p.currentStop - p.firstStop)
        val events = buildList {
            add(Triple("Bought ${Format.shares(p.sharesInitial)} at ${Format.price(p.entryPrice, cur)}", Format.shortDate(p.entryDate), c.accent))
            add(Triple("First stop ${Format.price(p.firstStop, cur)}", Format.shortDate(p.entryDate), c.accent))
            add(
                Triple(
                    if (raised > 0.0) "Current stop ${Format.price(p.currentStop, cur)}, raised by ${Format.price(raised, cur)}"
                    else "Current stop ${Format.price(p.currentStop, cur)}, not raised",
                    "",
                    c.accent,
                ),
            )
            p.lastClose?.let {
                val date = data.values.lastOrNull()?.date ?: data.account?.latestDaily?.date
                add(Triple("Latest close ${Format.price(it, cur)}", date?.let(Format::shortDate).orEmpty(), c.muted))
            }
        }
        FCard(Modifier.fillMaxWidth()) {
            Text("History", style = FType.label, color = c.muted, modifier = Modifier.padding(bottom = 6.dp))
            Column(
                Modifier.drawBehind {
                    drawLine(c.line, Offset(7.dp.toPx(), 12.dp.toPx()), Offset(7.dp.toPx(), size.height - 12.dp.toPx()), 2.dp.toPx())
                },
            ) {
                events.forEach { (t, s, col) -> HistoryLine(t, s, col) }
            }
        }
    }
}

@Composable
private fun HistoryLine(title: String, sub: String, dot: Color) {
    val c = FTheme.colors
    Row(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Box(Modifier.padding(start = 1.dp, top = 4.dp).size(12.dp).clip(CircleShape).background(dot).border(2.dp, c.card, CircleShape))
        Column(Modifier.padding(start = 11.dp)) {
            Text(title, style = FType.value.copy(fontSize = FType.value.fontSize * 0.97f), color = c.text)
            if (sub.isNotEmpty()) Text(sub, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
        }
    }
}

@Composable
private fun MeterLabel(label: String, value: String, color: Color, modifier: Modifier, align: TextAlign) {
    val c = FTheme.colors
    Column(modifier, horizontalAlignment = when (align) {
        TextAlign.Center -> Alignment.CenterHorizontally
        TextAlign.End -> Alignment.End
        else -> Alignment.Start
    }) {
        Text(label, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
        Text(value, style = FType.value.copy(fontSize = FType.value.fontSize * 0.93f), color = color)
    }
}
