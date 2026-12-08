package com.finvest.app.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.DeckLoop
import kotlinx.coroutines.launch

/**
 * A ticket row: a 3px inset bar in the status colour, the story on the left, a vertical perforation
 * with two notches, and a right-hand stub (one figure and one muted caption). 88px tall.
 */
@Composable
fun TicketRow(
    barColor: Color,
    stubFigure: String,
    stubCaption: String,
    onClick: (() -> Unit)?,
    modifier: Modifier = Modifier,
    stubFigureColor: Color? = null,
    stubCaptionColor: Color? = null,
    height: Dp = 88.dp,
    stubMinWidth: Dp = 96.dp,
    content: @Composable RowScope.() -> Unit,
) {
    val c = FTheme.colors
    val shape = FShapes.md
    Row(
        modifier
            .fillMaxWidth()
            .height(height)
            .pressable(onClick)
            .cardShadow(c, shape)
            .clip(shape)
            .background(Brush.linearGradient(0f to c.card2, 0.7f to c.card, start = Offset.Zero, end = Offset.Infinite))
            .border(1.dp, c.border(0.22f), shape)
            .drawBehind { drawRect(barColor, size = androidx.compose.ui.geometry.Size(3.dp.toPx(), size.height)) },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            Modifier.weight(1f).padding(start = 16.dp, end = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(13.dp),
            content = content,
        )
        Column(
            Modifier
                .fillMaxHeight()
                .widthIn(min = stubMinWidth)
                .drawBehind {
                    drawLine(
                        c.perf, Offset(0f, 0f), Offset(0f, size.height), 2.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())),
                    )
                    drawCircle(c.bg, 9.dp.toPx(), Offset(0f, 0f))
                    drawCircle(c.bg, 9.dp.toPx(), Offset(0f, size.height))
                }
                .padding(start = 12.dp, end = 16.dp),
            verticalArrangement = Arrangement.spacedBy(3.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.End,
        ) {
            Text(stubFigure, style = FType.value.copy(fontSize = FType.value.fontSize * 1.1f), color = stubFigureColor ?: c.text, maxLines = 1)
            Text(stubCaption, style = FType.label.copy(fontSize = FType.label.fontSize * 0.94f), color = stubCaptionColor ?: c.muted, maxLines = 1)
        }
    }
}

/** The story column inside a ticket row. */
@Composable
fun RowScope.RowStory(content: @Composable ColumnScope.() -> Unit) {
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp), content = content)
}

/** A one-line muted detail that ellipsizes. */
@Composable
fun DetailLine(text: String, color: Color? = null) {
    Text(text, style = FType.label.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), color = color ?: FTheme.colors.muted, maxLines = 1, overflow = TextOverflow.Ellipsis)
}

/** The ticket card shell: radius 28, story above, a perforation with notches, the stub below. */
@Composable
fun TicketCardShell(
    height: Dp,
    story: @Composable ColumnScope.() -> Unit,
    stub: @Composable RowScope.() -> Unit,
) {
    val c = FTheme.colors
    val shape = FShapes.ticket
    Column(
        Modifier
            .fillMaxWidth()
            .height(height)
            .cardShadow(c, shape)
            .clip(shape)
            .background(c.card)
            .border(1.dp, c.border(0.28f), shape),
    ) {
        Column(Modifier.weight(1f).padding(start = 18.dp, end = 18.dp, top = 18.dp, bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(14.dp), content = story)
        Perforation()
        Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 13.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), content = stub)
    }
}

/** One stub fact: muted label over a value. */
@Composable
fun RowScope.StubFact(label: String, value: String, valueColor: Color? = null, end: Boolean = false) {
    val c = FTheme.colors
    Column(Modifier.weight(1f), horizontalAlignment = if (end) Alignment.End else Alignment.Start) {
        Text(label, style = FType.label.copy(fontSize = FType.label.fontSize * 0.92f, fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), color = c.muted, maxLines = 1)
        Text(value, style = FType.value.copy(fontSize = FType.value.fontSize * 1.03f), color = valueColor ?: c.text, maxLines = 1)
    }
}

/** Deck motion (section 8a): the whole step, half out to the side and half back to the stack. */
private const val DECK_STEP_MS = 640
private const val DECK_SWIPE_PX = 60f
private const val DECK_TILT_DEG = 18f

/**
 * The ticket deck, a loop (phase 9c design, section 8a). The top card and the two behind it show,
 * 16px and 32px lower at 95% and 90% scale. A swipe either way past [DECK_SWIPE_PX] flings the top
 * card out that way with a tilt; it then settles at the back while the others move up one step.
 * Next does the same; Previous brings the back card to the front as the same motion in reverse.
 * Below the cards: the Previous and Next buttons, centered, and the hint line.
 * The index arithmetic lives in [DeckLoop].
 *
 * The motion runs off one float, the top index, that moves by 1 per step; each card's place is
 * [DeckLoop.relative] of it. A card whose place lies between count - 1 and count is in flight.
 */
@Composable
fun <T> TicketDeck(
    items: List<T>,
    index: Int,
    onIndex: (Int) -> Unit,
    cardHeight: Dp,
    onOpen: ((T) -> Unit)?,
    hint: String,
    card: @Composable (T) -> Unit,
) {
    val n = items.size
    val reduced = FTheme.reducedMotion
    val scope = rememberCoroutineScope()
    val drag = remember { Animatable(0f) }
    // the top index, not wrapped: the deck animates toward it
    var target by remember(n) { mutableIntStateOf(DeckLoop.wrap(index, n)) }
    val position = remember(n) { Animatable(target.toFloat()) }
    // the side a card flies to (-1 left, +1 right) and where a swipe let go of it
    var flyDir by remember { mutableFloatStateOf(-1f) }
    var flyFromX by remember { mutableFloatStateOf(0f) }

    // the index changed from outside (a filter, an account switch): jump there
    LaunchedEffect(index, n) {
        if (DeckLoop.wrap(target, n) != DeckLoop.wrap(index, n)) {
            target = DeckLoop.wrap(index, n)
            position.snapTo(target.toFloat())
        }
    }

    val latestIndex by rememberUpdatedState(onIndex)
    fun step(forward: Boolean, dir: Float, fromX: Float) {
        if (!DeckLoop.canLoop(n)) return
        val now = DeckLoop.wrap(target, n)
        val next = if (forward) DeckLoop.next(now, n) else DeckLoop.previous(now, n)
        target += if (forward) 1 else -1
        flyDir = dir
        flyFromX = fromX
        latestIndex(next)
        val goal = target.toFloat()
        scope.launch {
            if (reduced) position.snapTo(goal)
            else position.animateTo(goal, tween(DECK_STEP_MS, easing = FastOutSlowInEasing))
            if (position.value == target.toFloat()) flyFromX = 0f
        }
    }

    val top = DeckLoop.wrap(target, n)
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.fillMaxWidth().height(cardHeight + 38.dp)) {
            items.forEachIndexed { j, item ->
                if (!DeckLoop.drawn(j, top, n)) return@forEachIndexed
                key(j) {
                    val r = DeckLoop.relative(j, position.value, n)
                    val f = DeckLoop.flight(r, n)
                    val inFlight = f > 0f
                    val behind = inFlight && f >= 0.5f
                    val isTop = j == top
                    Box(
                        Modifier
                            .zIndex(
                                when {
                                    inFlight && !behind -> 30f
                                    inFlight -> -1f
                                    else -> 10f - r
                                },
                            )
                            .fillMaxWidth()
                            .height(cardHeight)
                            .graphicsLayer {
                                transformOrigin = TransformOrigin(0.5f, 1f)
                                val out = 460.dp.toPx() * flyDir
                                val tilt = DECK_TILT_DEG * flyDir
                                var x: Float
                                var turn: Float
                                var depth: Float
                                if (inFlight && !behind) {
                                    // out to the side, on top of the deck
                                    val u = f / 0.5f
                                    x = flyFromX + (out - flyFromX) * u
                                    turn = flyFromX / DECK_TILT_DEG + (tilt - flyFromX / DECK_TILT_DEG) * u
                                    depth = 0f
                                } else if (inFlight) {
                                    // back in from the side, behind the deck, to the back slot
                                    val v = (f - 0.5f) / 0.5f
                                    x = out * (1f - v)
                                    turn = tilt * (1f - v)
                                    depth = (n - 1).coerceAtMost(3).toFloat()
                                } else {
                                    x = 0f; turn = 0f; depth = r
                                }
                                val dx = if (isTop && !inFlight) drag.value else 0f
                                translationX = x + dx
                                translationY = depth.coerceAtMost(3f) * 16.dp.toPx() + kotlin.math.abs(dx) * 0.05f
                                rotationZ = turn + dx / DECK_TILT_DEG
                                val s = 1f - depth.coerceAtMost(3f) * 0.05f
                                scaleX = s; scaleY = s
                                // the fourth card and beyond stay hidden; a card fades between the
                                // third slot and the fourth
                                alpha = if (behind && n - 1 >= 3) 1f - (f - 0.5f) / 0.5f
                                else (3f - depth).coerceIn(0f, 1f)
                            }
                            .then(
                                if (isTop) Modifier
                                    .pointerInput(n) {
                                        detectHorizontalDragGestures(
                                            onDragEnd = {
                                                val dx = drag.value
                                                scope.launch {
                                                    if (kotlin.math.abs(dx) > DECK_SWIPE_PX && DeckLoop.canLoop(n)) {
                                                        drag.snapTo(0f)
                                                        step(true, if (dx < 0) -1f else 1f, dx)
                                                    } else {
                                                        drag.animateTo(0f, if (reduced) tween(0) else spring(dampingRatio = 0.6f))
                                                    }
                                                }
                                            },
                                            onDragCancel = { scope.launch { drag.animateTo(0f) } },
                                        ) { change, amount ->
                                            change.consume()
                                            scope.launch { drag.snapTo(drag.value + amount) }
                                        }
                                    }
                                    .pressable(onOpen?.let { { it(item) } })
                                else Modifier,
                            ),
                    ) { card(item) }
                }
            }
        }
        DeckButtons(
            loop = DeckLoop.canLoop(n),
            onPrev = { step(false, -1f, 0f) },
            onNext = { step(true, -1f, 0f) },
        )
        Text(hint, style = FType.label, color = FTheme.colors.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
    }
}

/** Previous and Next below the deck: two round buttons side by side, centered. */
@Composable
private fun DeckButtons(loop: Boolean, onPrev: () -> Unit, onNext: () -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterHorizontally)) {
        RoundIconButton(FIcons.BACK, "Previous", { if (loop) onPrev() }, size = 42.dp, dimmed = !loop)
        RoundIconButton(FIcons.NEXT, "Next", { if (loop) onNext() }, size = 42.dp, dimmed = !loop)
    }
}

/** The deck header: big counter, caption and the Cards and List toggle. */
@Composable
fun DeckHeader(
    counter: String,
    caption: String,
    cards: Boolean,
    onToggle: () -> Unit,
) {
    val c = FTheme.colors
    Row(Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(Modifier.weight(1f)) {
            Text(counter, style = FType.sectionTitle, color = c.text)
            Text(caption, style = FType.label, color = c.muted)
        }
        RoundIconButton(
            if (cards) FIcons.LIST else FIcons.CARDS,
            if (cards) "Show as list" else "Show as cards",
            onToggle,
            ground = c.chip,
            tint = c.accent,
        )
    }
}
