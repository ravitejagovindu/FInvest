package com.finvest.app.ui.components

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateFloatAsState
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
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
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

/**
 * The ticket deck: the top card swipes or flies off left with a -18 degree turn; the next two peek
 * 16px and 32px lower at 95% and 90% scale. Tapping the top card calls onOpen.
 */
@Composable
fun <T> TicketDeck(
    items: List<T>,
    index: Int,
    onIndex: (Int) -> Unit,
    cardHeight: Dp,
    onOpen: ((T) -> Unit)?,
    card: @Composable (T) -> Unit,
) {
    val reduced = FTheme.reducedMotion
    val scope = rememberCoroutineScope()
    val drag = remember { Animatable(0f) }
    Box(Modifier.fillMaxWidth().height(cardHeight + 38.dp)) {
        items.forEachIndexed { j, item ->
            val k = j - index
            if (k < -1 || k > 2) return@forEachIndexed
            key(j) {
                val anim = if (reduced) tween<Float>(0) else spring(dampingRatio = 0.62f, stiffness = 260f)
                val gone by animateFloatAsState(if (k < 0) 1f else 0f, anim, label = "gone")
                val depth by animateFloatAsState(k.coerceIn(0, 2).toFloat(), anim, label = "depth")
                val top = k == 0
                Box(
                    Modifier
                        .zIndex(if (k < 0) 30f else (10 - k).toFloat())
                        .fillMaxWidth()
                        .height(cardHeight)
                        .graphicsLayer {
                            transformOrigin = androidx.compose.ui.graphics.TransformOrigin(0.5f, 1f)
                            val dx = if (top) drag.value else 0f
                            translationX = dx - gone * 460.dp.toPx()
                            translationY = depth * 16.dp.toPx() - gone * 8.dp.toPx() + kotlin.math.abs(dx) * 0.05f
                            rotationZ = dx / 18f - gone * 18f
                            val s = 1f - depth * 0.05f
                            scaleX = s; scaleY = s
                            alpha = if (k < 0) 1f - gone else 1f
                        }
                        .then(
                            if (top) Modifier
                                .pointerInput(index, items.size) {
                                    detectHorizontalDragGestures(
                                        onDragEnd = {
                                            val dx = drag.value
                                            scope.launch {
                                                when {
                                                    dx < -60 && index < items.size - 1 -> { drag.snapTo(0f); onIndex(index + 1) }
                                                    dx > 60 && index > 0 -> { drag.snapTo(0f); onIndex(index - 1) }
                                                    else -> drag.animateTo(0f, if (reduced) tween(0) else spring(dampingRatio = 0.6f))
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
}

/** The deck header: big counter, caption, prev/next arrows (cards only) and the view toggle. */
@Composable
fun DeckHeader(
    counter: String,
    caption: String,
    cards: Boolean,
    index: Int,
    count: Int,
    onPrev: () -> Unit,
    onNext: () -> Unit,
    onToggle: () -> Unit,
) {
    val c = FTheme.colors
    Row(Modifier.fillMaxWidth().padding(top = 4.dp, bottom = 2.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(Modifier.weight(1f)) {
            Text(counter, style = FType.sectionTitle, color = c.text)
            Text(caption, style = FType.label, color = c.muted)
        }
        if (cards) {
            RoundIconButton(FIcons.BACK, "Previous", { if (index > 0) onPrev() }, dimmed = index <= 0)
            RoundIconButton(FIcons.NEXT, "Next", { if (index < count - 1) onNext() }, dimmed = index >= count - 1)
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
