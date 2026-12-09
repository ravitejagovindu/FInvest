package com.finvest.app.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.ui.theme.Tokens
import com.finvest.app.util.Figures
import kotlin.math.max
import kotlin.math.min

private val Settle = CubicBezierEasing(0.16f, 1f, 0.3f, 1f)

/** A value that sweeps from 0 to target when shown (meters, bars, rings): 1.2 to 1.5 s ease-out. */
@Composable
fun grow(target: Float, durationMs: Int = 1300): Float {
    val reduced = FTheme.reducedMotion
    val anim = remember { Animatable(if (reduced) target else 0f) }
    LaunchedEffect(target, reduced) {
        if (reduced) anim.snapTo(target) else anim.animateTo(target, tween(durationMs, delayMillis = 200, easing = Settle))
    }
    return anim.value
}

/**
 * The price meter: a 10px track, red-tinted up to the entry and green-tinted after it, a red tick at
 * the stop, a faint text tick at the entry and a 20px dot at the last close. The scale runs from the
 * lowest to the highest of the three (the top raised 2%), padded 10% each side, as the prototype does.
 */
@Composable
fun PriceMeter(stop: Double, entry: Double, last: Double?, modifier: Modifier = Modifier, showEntryTick: Boolean = true) {
    val c = FTheme.colors
    val points = listOfNotNull(stop, entry, last)
    val lo = points.min()
    val hi = points.max() * 1.02
    val pad = ((hi - lo) * 0.1).let { if (it == 0.0) 1.0 else it }
    fun f(x: Double) = ((x - lo + pad) / (hi - lo + 2 * pad)).toFloat().coerceIn(0f, 1f)
    val slide = grow(1f)
    val dotColor = if (last != null && last >= entry) c.gain else c.loss
    Canvas(modifier.fillMaxWidth().height(20.dp).padding(horizontal = 10.dp)) {
        val h = 10.dp.toPx()
        val top = (size.height - h) / 2
        val w = size.width
        drawRoundRect(c.chip, Offset(0f, top), Size(w, h), CornerRadius(h / 2))
        val e = f(entry) * w
        drawRoundRect(c.loss.copy(alpha = 0.38f), Offset(0f, top), Size(e, h), CornerRadius(h / 2))
        drawRoundRect(c.gain.copy(alpha = 0.38f), Offset(e, top), Size(w - e, h), CornerRadius(h / 2))
        val tick = 3.dp.toPx()
        val sx = f(stop) * w
        drawRoundRect(c.loss, Offset(sx - tick / 2, top - 5.dp.toPx()), Size(tick, h + 10.dp.toPx()), CornerRadius(2.dp.toPx()))
        if (showEntryTick) {
            drawRoundRect(c.text.copy(alpha = 0.55f), Offset(e - tick / 2, top - 4.dp.toPx()), Size(tick, h + 8.dp.toPx()), CornerRadius(2.dp.toPx()))
        }
        if (last != null) {
            val lx = f(last) * w * slide
            drawCircle(c.card, 10.dp.toPx(), Offset(lx, size.height / 2))
            drawCircle(dotColor, 7.dp.toPx(), Offset(lx, size.height / 2))
        }
    }
}

/** The small meter on list rows: a loss-to-accent line with a dot for the last close. */
@Composable
fun MiniMeter(stop: Double, entry: Double, last: Double?, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val at = if (last == null) 0.05f else
        ((last - stop) / (max(last, entry) * 1.03 - stop)).toFloat().coerceIn(0.05f, 0.95f)
    Canvas(modifier.fillMaxWidth().height(11.dp)) {
        val h = 5.dp.toPx()
        val top = (size.height - h) / 2
        drawRoundRect(Brush.horizontalGradient(listOf(c.loss, c.accent)), Offset(0f, top), Size(size.width, h), CornerRadius(h / 2))
        if (last != null) {
            drawCircle(c.card, 5.5.dp.toPx(), Offset(at * size.width, size.height / 2))
            drawCircle(c.text, 3.5.dp.toPx(), Offset(at * size.width, size.height / 2))
        }
    }
}

/** A progress ring: chip track, accent arc with round caps from 12 o'clock, value in the centre. */
@Composable
fun Ring(fraction: Float, centre: String, size: Dp = 58.dp, stroke: Dp = 7.dp, caption: String? = null) {
    val c = FTheme.colors
    val p = grow(fraction.coerceIn(0f, 1f), 1500)
    Box(Modifier.size(size), contentAlignment = Alignment.Center) {
        Canvas(Modifier.size(size)) {
            val s = stroke.toPx()
            val d = this.size.minDimension - s
            val tl = Offset(s / 2, s / 2)
            drawArc(c.chip, 0f, 360f, false, tl, Size(d, d), style = Stroke(s))
            if (p > 0f) drawArc(c.accent, -90f, 360f * p, false, tl, Size(d, d), style = Stroke(s, cap = StrokeCap.Round))
        }
        Box(contentAlignment = Alignment.Center) {
            Text(centre, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 0.83f), color = c.text)
            if (caption != null) Text(caption, style = FType.label.copy(fontSize = FType.label.fontSize * 0.83f), color = c.muted, modifier = Modifier.padding(top = 26.dp))
        }
    }
}

/**
 * The daily-value chart: a 2.6px accent line over a fading accent area. No axes, no grid.
 * With [benchmark] (one value per point, null where there is none), a second dashed line in
 * [benchmarkColor] on the same scale; null points are skipped.
 */
@Composable
fun ValueChart(
    points: List<Double>,
    modifier: Modifier = Modifier,
    benchmark: List<Double?> = emptyList(),
    benchmarkColor: Color = Color.Unspecified,
) {
    val draw = grow(1f, 1700)
    val line = Tokens.chartLine
    Canvas(modifier.fillMaxWidth().height(70.dp)) {
        if (points.size < 2) return@Canvas
        val all = points + benchmark.filterNotNull()
        val mn = all.min()
        val mx = all.max()
        val span = (mx - mn).let { if (it == 0.0) 1.0 else it }
        val w = size.width
        val h = size.height
        fun y(v: Double) = (0.08f + (1 - ((v - mn) / span).toFloat()) * 0.84f) * h
        fun x(i: Int) = i * w / (points.size - 1)
        val path = Path()
        points.forEachIndexed { i, v ->
            if (i == 0) path.moveTo(x(i), y(v)) else path.lineTo(x(i), y(v))
        }
        val bench = Path()
        var started = false
        var drawn = 0
        benchmark.take(points.size).forEachIndexed { i, v ->
            if (v == null) return@forEachIndexed
            if (!started) bench.moveTo(x(i), y(v)) else bench.lineTo(x(i), y(v))
            started = true
            drawn++
        }
        val area = Path().apply {
            addPath(path)
            lineTo(w, h)
            lineTo(0f, h)
            close()
        }
        drawPath(area, Brush.verticalGradient(listOf(line.copy(alpha = 0.45f * draw), line.copy(alpha = 0f))))
        // the line draws in from the left
        clipRect(left = -4f, top = -10f, right = max(0f, min(w * draw, w)) + 4f, bottom = h + 10f) {
            if (drawn >= 2) {
                drawPath(
                    bench, benchmarkColor,
                    style = Stroke(
                        1.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round,
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(5.dp.toPx(), 4.dp.toPx())),
                    ),
                )
            }
            drawPath(path, line, style = Stroke(2.6.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
    }
}

/**
 * The drawdown bar: a chip track whose full width is [Figures.DRAWDOWN_SCALE_PCT]; the filled part
 * (loss) is the drawdown now, and a tick marks the worst.
 */
@Composable
fun DrawdownBar(nowPct: Double, worstPct: Double, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val p = grow(1f, 1200)
    val now = Figures.drawdownFill(nowPct).toFloat()
    val worst = Figures.drawdownFill(worstPct).toFloat()
    Canvas(modifier.fillMaxWidth().height(20.dp)) {
        val h = 10.dp.toPx()
        val top = (size.height - h) / 2
        val w = size.width
        drawRoundRect(c.chip, Offset(0f, top), Size(w, h), CornerRadius(h / 2))
        if (now > 0f) drawRoundRect(c.loss, Offset(0f, top), Size(max(h, now * w * p), h), CornerRadius(h / 2))
        val tick = 3.dp.toPx()
        val tx = (worst * w * p).coerceIn(tick / 2, w - tick / 2)
        drawRoundRect(c.text.copy(alpha = 0.7f), Offset(tx - tick / 2, 0f), Size(tick, size.height), CornerRadius(2.dp.toPx()))
    }
}

/** The allocation bar: one segment per holding in accent at stepped opacity, cash as the remainder. */
@Composable
fun AllocationBar(shares: List<Float>, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val p = grow(1f, 1200)
    Canvas(modifier.fillMaxWidth().height(8.dp)) {
        val h = size.height
        drawRoundRect(c.chip, Offset.Zero, size, CornerRadius(h / 2))
        val gap = 3.dp.toPx()
        var x = 0f
        shares.forEachIndexed { j, s ->
            val w = s * size.width * p
            if (w > 0f) {
                drawRect(c.accent.copy(alpha = (1f - j * 0.11f).coerceAtLeast(0.15f)), Offset(x, 0f), Size(w, h))
                x += w + gap
            }
        }
    }
}

/** Win/loss result bar on closed cards: centred track, the bar grows left or right. */
@Composable
fun ResultBar(returnPct: Double, win: Boolean, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val p = grow(1f, 1200)
    val half = (kotlin.math.abs(returnPct) / 20.0).coerceIn(0.0, 1.0).toFloat() * 0.5f
    val col = if (win) c.gain else c.loss
    Canvas(modifier.fillMaxWidth().height(16.dp)) {
        val h = 8.dp.toPx()
        val top = (size.height - h) / 2
        drawRoundRect(
            Brush.horizontalGradient(listOf(c.loss.copy(alpha = 0.55f), c.chip, c.gain.copy(alpha = 0.55f))),
            Offset(0f, top), Size(size.width, h), CornerRadius(h / 2),
        )
        val mid = size.width / 2
        drawRect(c.muted.copy(alpha = 0.6f), Offset(mid - 1.dp.toPx(), 0f), Size(2.dp.toPx(), size.height))
        val w = half * size.width * p
        if (win) drawRoundRect(col, Offset(mid, top), Size(w, h), CornerRadius(h / 2))
        else drawRoundRect(col, Offset(mid - w, top), Size(w, h), CornerRadius(h / 2))
    }
}
