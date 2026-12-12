package com.finvest.app.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.finvest.app.data.AppData
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.AllocationBar
import com.finvest.app.ui.components.DrawdownBar
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.LiveDot
import com.finvest.app.ui.components.Perforation
import com.finvest.app.ui.components.Ring
import com.finvest.app.ui.components.ScreenHeader
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.TabBody
import com.finvest.app.ui.components.ValueChart
import com.finvest.app.ui.components.goldPill
import com.finvest.app.ui.components.pill
import com.finvest.app.ui.components.pressable
import com.finvest.app.ui.components.rise
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.ui.theme.Tokens
import com.finvest.app.util.Figures
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import java.time.LocalDate
import java.time.ZoneId

/** Dashboard: the Value hero and the Portfolio ticket card. */
@Composable
fun DashboardScreen(data: AppData, vm: AppViewModel, onPositions: (Int) -> Unit) {
    val c = FTheme.colors
    val account = data.account
    val cur = data.currency
    val benchmark = data.market?.benchmark?.name
    val today = Format.longDate(LocalDate.now(ZoneId.of("Asia/Kolkata")))
    val latest = data.values.lastOrNull()?.date ?: account?.latestDaily?.date
    TabBody(refreshing = data.loading, onRefresh = vm::refresh) {
        ScreenHeader(if (latest != null) "$today · prices of ${Format.shortDate(latest)}" else "$today · no prices yet", "Dashboard")
        val expected = data.status?.expectedThrough
        if (Figures.pricesBehind(expected, latest)) {
            StatusBanner(
                "Prices behind.",
                "Prices are up to ${Format.shortDate(latest)}; ${Format.shortDate(expected)} is expected.",
                c.warn,
                Modifier.fillMaxWidth().rise(),
            )
        }
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }
        if (account == null) return@TabBody
        if (StrategyWords.inactive(account)) InactiveAccountBanner(Modifier.rise())
        val perf = data.performance

        // ---------- the Value hero ----------
        HeroCard(Modifier.fillMaxWidth().rise(60)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                LiveDot(c.gain)
                Text("ACCOUNT VALUE", style = FType.overline, color = c.heroInk2)
            }
            FoilText(Format.money(account.value ?: account.startCapital, cur), FType.heroNumber.copy(fontSize = FType.heroNumber.fontSize * 0.95f), Modifier.padding(top = 10.dp))
            Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                account.gainPct?.let {
                    Text("${Format.pct(it)} since start", style = pillStyle(), color = c.accentInk, modifier = Modifier.goldPill().padding(horizontal = 12.dp, vertical = 6.dp))
                }
                account.dayPct?.let {
                    Text("${Format.weekday(latest)} ${Format.pct(it)}", style = pillStyle(), color = c.heroInk, modifier = Modifier.pill(c.heroInk.copy(alpha = 0.12f)).padding(horizontal = 12.dp, vertical = 6.dp))
                }
            }
            perf?.benchmarkReturnPct?.let {
                Text("${Markets.shortBenchmark(perf?.benchmarkName ?: benchmark.orEmpty())} ${Format.pct(it)}", style = pillStyle(), color = c.heroInk2, modifier = Modifier.padding(top = 8.dp, start = 2.dp))
            }
            val curve = perf?.curve.orEmpty()
            if (curve.size > 2) {
                val benchmarkCurve = curve.map { it.benchmark }
                ValueChart(curve.map { it.account }, Modifier.padding(top = 14.dp), benchmarkCurve, c.heroInk2)
                if (benchmarkCurve.count { it != null } >= 2) ChartLegend(perf?.benchmarkName ?: benchmark.orEmpty())
            } else if (data.values.size > 2) {
                ValueChart(data.values.map { it.equity }, Modifier.padding(top = 14.dp))
            }
            Box(Modifier.fillMaxWidth().padding(top = 18.dp).height(1.dp).background(c.heroInk.copy(alpha = 0.16f)))
            Row(Modifier.fillMaxWidth().padding(top = 14.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                HeroStat("Cash", Format.money(account.cash ?: account.startCapital, cur), Modifier.weight(1f))
                HeroStat("Invested", Format.money(account.invested ?: 0.0, cur), Modifier.weight(1f))
            }
        }

        // ---------- the Drawdown card ----------
        val now = perf?.drawdownNowPct
        val worst = perf?.drawdownWorstPct
        if (now != null && worst != null && perf.curve.isNotEmpty()) DrawdownCard(now, worst)

        // ---------- the Portfolio card ----------
        Box(Modifier.rise(200)) { SectionHeader("Portfolio", "Tap for details") }
        PortfolioCard(data, onPositions)
    }
}

@Composable
private fun pillStyle() = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold)

/** The chart's legend: a solid accent swatch for the account, a dashed muted one for the market's benchmark. */
@Composable
private fun ChartLegend(benchmarkName: String) {
    val c = FTheme.colors
    Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Canvas(Modifier.width(16.dp).height(8.dp)) {
            drawLine(Tokens.chartLine, Offset(0f, size.height / 2), Offset(size.width, size.height / 2), 2.6.dp.toPx(), StrokeCap.Round)
        }
        Text("Account", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.heroInk2)
        Canvas(Modifier.padding(start = 8.dp).width(16.dp).height(8.dp)) {
            drawLine(
                c.heroInk2, Offset(0f, size.height / 2), Offset(size.width, size.height / 2), 1.6.dp.toPx(),
                pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 3.dp.toPx())),
            )
        }
        Text(benchmarkName, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.heroInk2)
    }
}

/** Drawdown: how far below its peak the account is now and at worst, on a fixed 35% scale. */
@Composable
private fun DrawdownCard(now: Double, worst: Double) {
    val c = FTheme.colors
    FCard(Modifier.fillMaxWidth().rise(150), padding = 18.dp) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom) {
            Text("Drawdown", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.muted, modifier = Modifier.weight(1f))
            LabelValue("Now ", Format.plainPct(now), if (now > 0) c.loss else c.text)
            LabelValue("Worst ", Format.plainPct(worst), c.text, Modifier.padding(start = 14.dp))
        }
        DrawdownBar(now, worst, Modifier.padding(top = 12.dp))
    }
}

@Composable
fun HeroStat(label: String, value: String, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Column(modifier) {
        Text(label, style = FType.label.copy(fontSize = FType.label.fontSize * 0.96f, fontWeight = FontWeight.Medium), color = c.heroInk2)
        Text(value, style = FType.value.copy(fontSize = FType.body.fontSize), color = c.heroInk, modifier = Modifier.padding(top = 2.dp))
    }
}

@Composable
private fun PortfolioCard(data: AppData, onPositions: (Int) -> Unit) {
    val c = FTheme.colors
    val account = data.account ?: return
    val cur = data.currency
    val open = Figures.openSummary(data.positions)
    val closed = Figures.closedSummary(data.trades)
    val total = account.value
    FCard(Modifier.fillMaxWidth().rise(240), shape = FShapes.lg, padding = 0.dp) {
        // open positions
        Column(Modifier.fillMaxWidth().pressable({ onPositions(0) }).padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("Open positions · ${open.count} of ${account.maxPositions}", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.muted, modifier = Modifier.weight(1f))
                FIcon(FIcons.NEXT, c.muted, 18.dp)
            }
            if (open.count == 0) {
                Text("No open positions yet.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
            } else {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text(Format.signedMoney(open.pnl, cur), style = FType.cardNumber.copy(fontSize = FType.cardNumber.fontSize * 0.93f), color = if (open.pnl >= 0) c.gain else c.loss, modifier = Modifier.weight(1f))
                    open.pnlPct?.let { PnlPill(it) }
                }
                if (total != null && total > 0) {
                    AllocationBar(data.positions.map { (Figures.valueNow(it) / total).toFloat() })
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SmallStat("Value now", Format.money(open.valueNow, cur), Modifier.weight(1f))
                    SmallStat("If stops hit", Format.money(open.valueIfStopsHit, cur), Modifier.weight(1f))
                    SmallStat("Risk", account.riskUsedPct?.let(Format::plainPct) ?: Format.DASH, Modifier.weight(1f))
                }
            }
        }
        Perforation()
        // closed trades
        Row(
            Modifier.fillMaxWidth().pressable({ onPositions(1) }).padding(start = 18.dp, end = 18.dp, top = 16.dp, bottom = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(14.dp),
        ) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Closed trades · ${closed.count}", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.muted)
                if (closed.count == 0) {
                    Text("No closed trades yet.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                } else {
                    Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Text(Format.signedMoney(closed.net, cur), style = FType.cardNumber.copy(fontSize = 22.sp), color = if (closed.net >= 0) c.gain else c.loss)
                        Text(
                            "${closed.wins} ${if (closed.wins == 1) "win" else "wins"} · ${closed.losses} ${if (closed.losses == 1) "loss" else "losses"}",
                            style = FType.label, color = c.muted, modifier = Modifier.padding(bottom = 3.dp),
                        )
                    }
                    LabelValue("Profit factor ", profitFactorText(data.trades), c.text)
                }
            }
            if (closed.count > 0) Ring(closed.winRate.toFloat(), "${Math.round(closed.winRate * 100)}%")
            FIcon(FIcons.NEXT, c.muted, 18.dp)
        }
    }
}


@Composable
fun SmallStat(label: String, value: String, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Column(modifier) {
        Text(label, style = FType.label.copy(fontSize = FType.label.fontSize * 0.92f, fontWeight = FontWeight.Medium), color = c.muted)
        Text(value, style = FType.value.copy(fontSize = FType.value.fontSize * 0.93f), color = c.text, modifier = Modifier.padding(top = 2.dp))
    }
}

/** Profit factor to two decimals, or "—" with no trade or no losing trade. */
fun profitFactorText(trades: List<com.finvest.app.net.ClosedTrade>): String =
    Figures.profitFactor(trades)?.let(Format::ratio) ?: Format.DASH

/** The % pill: gold when positive, chip otherwise. */
@Composable
fun PnlPill(pct: Double) {
    val c = FTheme.colors
    val up = pct >= 0
    Text(
        Format.pct(pct),
        style = FType.label.copy(fontSize = FType.label.fontSize * 1.04f, fontWeight = FontWeight.Bold),
        color = if (up) c.accentInk else c.text,
        modifier = (if (up) Modifier.goldPill() else Modifier.pill(c.chip)).padding(horizontal = 12.dp, vertical = 6.dp),
    )
}
