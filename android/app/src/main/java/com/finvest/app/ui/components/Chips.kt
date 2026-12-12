package com.finvest.app.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.finvest.app.util.SurveillanceWords
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType

/** A single-word status chip: title case, coloured text on a tint of its colour. */
@Composable
fun StatusChip(text: String, color: Color, onChipGround: Boolean = false) {
    val c = FTheme.colors
    Box(
        Modifier
            .clip(FShapes.pill)
            .background(if (onChipGround) c.chip else c.tint(color, 0.16f))
            .padding(horizontal = 8.dp, vertical = 2.dp),
    ) {
        Text(text, style = FType.label.copy(fontSize = FType.label.fontSize * 0.92f, fontWeight = FontWeight.ExtraBold), color = color, maxLines = 1)
    }
}

/**
 * The warn information chip "Under surveillance" on a held position that is on one of its market's
 * restriction lists (restrictionLabel is the market's name for them, read out by a screen reader);
 * ellipsizes when short of room.
 */
@Composable
fun SurveillanceChip(restrictionLabel: String, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val description = SurveillanceWords.chipDescription(restrictionLabel)
    Box(
        modifier
            .semantics { contentDescription = description }
            .clip(FShapes.pill)
            .background(c.tint(c.warn, 0.16f))
            .padding(horizontal = 8.dp, vertical = 2.dp),
    ) {
        Text(
            SurveillanceWords.CHIP,
            style = FType.label.copy(fontSize = FType.label.fontSize * 0.92f, fontWeight = FontWeight.ExtraBold),
            color = c.warn,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

/** A plain chip on the chip ground: "Since 3 Nov", exit reasons. */
@Composable
fun InfoChip(text: String, color: Color) {
    val c = FTheme.colors
    Box(Modifier.clip(FShapes.pill).background(c.chip).padding(horizontal = 9.dp, vertical = 3.dp)) {
        Text(text, style = FType.label.copy(fontSize = FType.label.fontSize * 0.96f, fontWeight = FontWeight.Bold), color = color, maxLines = 1)
    }
}

/** An uppercase side tag on a solid fill: BUY in gain. */
@Composable
fun SideTag(text: String, color: Color, large: Boolean = false) {
    val c = FTheme.colors
    Box(
        Modifier
            .clip(if (large) rounded(8.dp) else FShapes.xs)
            .background(color)
            .padding(horizontal = if (large) 10.dp else 7.dp, vertical = if (large) 6.dp else 3.dp),
    ) {
        Text(text, style = if (large) FType.tag.copy(fontSize = FType.tag.fontSize * 1.15f) else FType.tag, color = c.onSignal)
    }
}

/** The PAPER / LIVE badge. LIVE is always warn with live-ink. */
@Composable
fun ModeBadge(mode: String, onHero: Boolean = false) {
    val c = FTheme.colors
    val live = mode.equals("live", ignoreCase = true)
    val ground = when {
        live -> c.warn
        onHero -> c.heroInk.copy(alpha = 0.14f)
        else -> c.chip
    }
    val ink = when {
        live -> c.liveInk
        onHero -> c.heroInk2
        else -> c.muted
    }
    Box(Modifier.clip(FShapes.xs).background(ground).padding(horizontal = 6.dp, vertical = 3.dp)) {
        Text(mode.uppercase(), style = FType.tag.copy(fontSize = FType.tag.fontSize * 0.95f), color = ink)
    }
}

/** The two-way switch (Open / Closed), with a gold highlight that slides between halves. */
@Composable
fun SegmentedControl(labels: List<String>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val reduced = FTheme.reducedMotion
    val at by animateFloatAsState(
        selected.toFloat(),
        if (reduced) tween(0) else spring(dampingRatio = 0.62f, stiffness = 320f),
        label = "seg",
    )
    BoxWithConstraints(
        modifier
            .fillMaxWidth()
            .clip(FShapes.pill)
            .background(c.chip)
            .padding(4.dp),
    ) {
        val gap = 6.dp
        val segment = (maxWidth - gap * (labels.size - 1)) / labels.size
        Box(
            Modifier
                .offset(x = (segment + gap) * at)
                .width(segment)
                .height(42.dp)
                .clip(FShapes.pill)
                .background(AccentBrush),
        )
        Row(horizontalArrangement = Arrangement.spacedBy(gap)) {
            labels.forEachIndexed { i, label ->
                Box(
                    Modifier
                        .width(segment)
                        .height(42.dp)
                        .pressable({ onSelect(i) }, role = Role.Tab),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        label,
                        style = FType.button.copy(fontSize = FType.button.fontSize * 0.9f),
                        color = if (i == selected) c.accentInk else c.muted,
                    )
                }
            }
        }
    }
}

/** Filter chips that scroll sideways. */
@Composable
fun FilterChips(items: List<Pair<String, Boolean>>, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    Row(
        modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items.forEachIndexed { i, (label, on) -> ChoiceChip(label, on, { onSelect(i) }) }
    }
}

/** A thin bar: the limit bars on the account page. Grows from 0. */
@Composable
fun LimitBar(fill: Float, color: Color, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val p = grow(fill)
    Box(modifier.fillMaxWidth().height(7.dp).clip(FShapes.pill).background(c.chip)) {
        Box(Modifier.fillMaxHeight().fillMaxWidth(p.coerceIn(0f, 1f)).clip(FShapes.pill).background(color))
    }
}

/** A small market label on an account ("India"), on the chip ground like the PAPER / LIVE badge. */
@Composable
fun MarketTag(label: String, onHero: Boolean = false) {
    val c = FTheme.colors
    Box(Modifier.clip(FShapes.xs).background(if (onHero) c.heroInk.copy(alpha = 0.14f) else c.chip).padding(horizontal = 6.dp, vertical = 3.dp)) {
        Text(label.uppercase(), style = FType.tag.copy(fontSize = FType.tag.fontSize * 0.95f), color = if (onHero) c.heroInk2 else c.muted, maxLines = 1)
    }
}
