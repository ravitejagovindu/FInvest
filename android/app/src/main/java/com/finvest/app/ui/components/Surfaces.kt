package com.finvest.app.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.keyframes
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.finvest.app.ui.theme.FColors
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.ui.theme.Tokens
import kotlinx.coroutines.delay

/** gradient-accent as a brush. */
val AccentBrush: Brush = Brush.linearGradient(listOf(Tokens.accentStart, Tokens.accentEnd), start = Offset.Zero, end = Offset.Infinite)

/** shadow-card on a shape. */
fun Modifier.cardShadow(colors: FColors, shape: Shape): Modifier =
    this.shadow(elevation = 14.dp, shape = shape, ambientColor = Color.Transparent, spotColor = colors.shadow, clip = false)

/** Press: cards scale to 0.965 with a spring. */
fun Modifier.pressable(
    onClick: (() -> Unit)?,
    enabled: Boolean = true,
    role: Role = Role.Button,
    label: String? = null,
): Modifier = if (onClick == null) this else composed {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val reduced = FTheme.reducedMotion
    val scale by animateFloatAsState(
        if (pressed && !reduced) 0.965f else 1f,
        if (reduced) tween(0) else spring(dampingRatio = 0.5f, stiffness = 600f),
        label = "press",
    )
    this
        .graphicsLayer { scaleX = scale; scaleY = scale }
        .clickable(source, indication = null, enabled = enabled, role = role, onClickLabel = label, onClick = onClick)
}

/** A plain card: card ground, accent-tinted hairline, shadow-card, radius-lg. */
@Composable
fun FCard(
    modifier: Modifier = Modifier,
    shape: Shape = FShapes.lg,
    borderColor: Color? = null,
    borderWidth: Dp = 1.dp,
    onClick: (() -> Unit)? = null,
    padding: Dp = 16.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val c = FTheme.colors
    Column(
        modifier
            .pressable(onClick)
            .cardShadow(c, shape)
            .clip(shape)
            .background(c.card)
            .border(borderWidth, borderColor ?: c.border(), shape)
            .padding(padding),
        content = content,
    )
}

/** The page ground: bg with the two blurred glows (glow-1 top right, glow-2 lower left). */
@Composable
fun GlowBackground(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val c = FTheme.colors
    Box(
        modifier
            .fillMaxSize()
            .background(c.bg)
            .drawBehind {
                val r1 = 160.dp.toPx() + 60.dp.toPx()
                drawCircle(
                    Brush.radialGradient(listOf(c.glow1, Color.Transparent), center = Offset(size.width + 50.dp.toPx(), 70.dp.toPx()), radius = r1),
                    radius = r1, center = Offset(size.width + 50.dp.toPx(), 70.dp.toPx()),
                )
                val r2 = 150.dp.toPx() + 70.dp.toPx()
                drawCircle(
                    Brush.radialGradient(listOf(c.glow2, Color.Transparent), center = Offset(20.dp.toPx(), 580.dp.toPx()), radius = r2),
                    radius = r2, center = Offset(20.dp.toPx(), 580.dp.toPx()),
                )
            },
        content = content,
    )
}

/** A horizontal ticket cut: a 2px dashed line with two bg-coloured notches at the edges. */
@Composable
fun Perforation(modifier: Modifier = Modifier, notch: Dp = 12.dp) {
    val c = FTheme.colors
    Box(
        modifier
            .fillMaxWidth()
            .height(2.dp)
            .drawBehind {
                val y = size.height / 2
                drawLine(
                    c.perf, Offset(0f, y), Offset(size.width, y), strokeWidth = 2.dp.toPx(),
                    pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())),
                )
                drawCircle(c.bg, notch.toPx(), Offset(0f, y))
                drawCircle(c.bg, notch.toPx(), Offset(size.width, y))
            },
    )
}

/** A monogram disc: chip ground, accent letters, accent ring at 50%. */
@Composable
fun Monogram(text: String, size: Dp = 44.dp, style: TextStyle = FType.symbol) {
    val c = FTheme.colors
    Box(
        Modifier
            .size(size)
            .clip(CircleShape)
            .background(c.chip)
            .border(1.5.dp, c.accent.copy(alpha = 0.5f), CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = style.copy(fontSize = style.fontSize * (size.value / 44f) * 0.83f), color = c.accent, maxLines = 1)
    }
}

/** The pulsing live dot. */
@Composable
fun LiveDot(color: Color, size: Dp = 8.dp) {
    val reduced = FTheme.reducedMotion
    Box(Modifier.size(size), contentAlignment = Alignment.Center) {
        if (!reduced) {
            val t = rememberInfiniteTransition(label = "pulse")
            val p by t.animateFloat(0f, 1f, infiniteRepeatable(tween(1800, easing = LinearEasing)), label = "p")
            Box(
                Modifier
                    .size(size)
                    .graphicsLayer {
                        val s = 0.8f + 1.6f * p
                        scaleX = s; scaleY = s; alpha = 0.7f * (1 - p)
                    }
                    .clip(CircleShape)
                    .background(color),
            )
        }
        Box(Modifier.size(size).clip(CircleShape).background(color))
    }
}

/** The hero ground: gradient-hero-dark or -light, dark in both themes, with the slow light sweep. */
fun Modifier.heroGround(colors: FColors, sweep: Float?): Modifier = this.drawWithContent {
    val ground = if (colors.dark) Tokens.heroDarkGround else Tokens.heroLightGround
    val glowA = if (colors.dark) Tokens.heroDarkGlowA else Tokens.heroLightGlowA
    val glowB = if (colors.dark) Tokens.heroDarkGlowB else Tokens.heroLightGlowB
    // linear-gradient(150deg, ...)
    drawRect(Brush.linearGradient(ground, start = Offset(size.width * 0.25f, 0f), end = Offset(size.width * 0.75f, size.height)))
    // radial-gradient(300px 220px at 100% -10%, glowA, transparent 70%)
    val ax = 300.dp.toPx(); val ay = 220.dp.toPx()
    scale(1f, ay / ax, pivot = Offset(size.width, -0.1f * size.height)) {
        drawCircle(Brush.radialGradient(0f to glowA, 0.7f to Color.Transparent, center = Offset(size.width, -0.1f * size.height), radius = ax), ax, Offset(size.width, -0.1f * size.height))
    }
    // radial-gradient(260px 200px at -5% 115%, glowB, transparent 70%)
    val bx = 260.dp.toPx(); val by = 200.dp.toPx()
    val cb = Offset(-0.05f * size.width, 1.15f * size.height)
    scale(1f, by / bx, pivot = cb) {
        drawCircle(Brush.radialGradient(0f to glowB, 0.7f to Color.Transparent, center = cb, radius = bx), bx, cb)
    }
    drawContent()
    if (sweep != null) {
        val w = size.width * 0.6f
        val x = size.width * sweep
        drawRect(
            Brush.linearGradient(
                0.3f to Color.Transparent, 0.5f to colors.heroInk.copy(alpha = 0.10f), 0.7f to Color.Transparent,
                start = Offset(x, 0f), end = Offset(x + w, size.height * 0.36f),
            ),
            topLeft = Offset(x, 0f), size = androidx.compose.ui.geometry.Size(w, size.height),
        )
    }
}

/** The hero card: one per screen at most. */
@Composable
fun HeroCard(modifier: Modifier = Modifier, padding: Dp = 22.dp, content: @Composable ColumnScope.() -> Unit) {
    val c = FTheme.colors
    val reduced = FTheme.reducedMotion
    val sweep = if (reduced) null else {
        val t = rememberInfiniteTransition(label = "sweep")
        val v by t.animateFloat(
            -1.2f, 2.2f,
            infiniteRepeatable(keyframes { durationMillis = 6000; -1.2f at 0; 2.2f at 3600; 2.2f at 6000 }),
            label = "s",
        )
        v
    }
    val shape = FShapes.xl
    Column(
        modifier
            .cardShadow(c, shape)
            .clip(shape)
            .heroGround(c, sweep)
            .border(1.dp, c.accent.copy(alpha = 0.35f), shape)
            .padding(start = padding, end = padding - 2.dp, top = padding, bottom = 18.dp),
        content = content,
    )
}

/** The foil number: gradient-foil clipped to text, drifting on a 7 s loop. */
@Composable
fun FoilText(text: String, style: TextStyle, modifier: Modifier = Modifier) {
    val reduced = FTheme.reducedMotion
    val shift = if (reduced) 0f else {
        val t = rememberInfiniteTransition(label = "foil")
        val v by t.animateFloat(0f, 1f, infiniteRepeatable(tween(7000, easing = LinearEasing), RepeatMode.Restart), label = "f")
        v
    }
    val widthPx = 900f
    val brush = Brush.linearGradient(
        *Tokens.foil.toTypedArray(),
        start = Offset(-shift * widthPx, 0f),
        end = Offset(widthPx - shift * widthPx, widthPx * 0.18f),
        tileMode = TileMode.Mirror,
    )
    Text(text, style = style.copy(brush = brush), modifier = modifier, maxLines = 1, overflow = TextOverflow.Ellipsis)
}

/** Content entering: rise 22px and fade, 750 ms, staggered by the given delay. */
fun Modifier.rise(delayMs: Int = 0): Modifier = composed {
    val reduced = FTheme.reducedMotion
    var shown by remember { mutableStateOf(reduced) }
    LaunchedEffect(Unit) {
        if (!shown) {
            delay(delayMs.toLong())
            shown = true
        }
    }
    val p by animateFloatAsState(
        if (shown) 1f else 0f,
        if (reduced) tween(0) else tween(750, easing = androidx.compose.animation.core.CubicBezierEasing(0.22f, 1.2f, 0.36f, 1f)),
        label = "rise",
    )
    this.graphicsLayer {
        alpha = p.coerceIn(0f, 1f)
        translationY = (1 - p) * 22.dp.toPx()
    }
}

/** A tile of the fact grid: chip ground, radius-sm, label above value. */
@Composable
fun FactTile(label: String, value: String, valueColor: Color? = null, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Column(modifier.clip(FShapes.sm).background(c.chip).padding(horizontal = 14.dp, vertical = 12.dp)) {
        Text(label, style = FType.label.copy(fontSize = FType.label.fontSize * 0.96f), color = c.muted)
        Text(value, style = FType.value, color = valueColor ?: c.text, modifier = Modifier.padding(top = 2.dp))
    }
}

/** A banner tinted in a status colour, with a bold first word. */
@Composable
fun StatusBanner(lead: String, text: String, color: Color, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Box(
        modifier
            .clip(FShapes.sm)
            .background(c.tint(color, 0.14f))
            .border(1.dp, color.copy(alpha = 0.45f), FShapes.sm)
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Text(
            androidx.compose.ui.text.buildAnnotatedString {
                pushStyle(androidx.compose.ui.text.SpanStyle(color = color, fontWeight = androidx.compose.ui.text.font.FontWeight.ExtraBold))
                append(lead)
                pop()
                if (text.isNotEmpty()) append(" $text")
            },
            style = FType.body.copy(fontSize = FType.body.fontSize * 0.9f),
            color = c.text,
        )
    }
}

/** A tinted rounded ground used for small pills. */
fun Modifier.pill(color: Color): Modifier = this.clip(RoundedCornerShape(999.dp)).background(color)

/** A pill filled with gradient-accent. */
fun Modifier.goldPill(): Modifier = this.clip(RoundedCornerShape(999.dp)).background(AccentBrush)
