package com.finvest.app.ui.components

import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType

/**
 * The tactile lip: an edge-coloured copy of the shape 4px below, which drops to 1px when pressed
 * while the face moves down 3px.
 */
@Composable
fun Tactile(
    onClick: () -> Unit,
    shape: Shape,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    face: Modifier,
    description: String? = null,
    content: @Composable () -> Unit,
) {
    val c = FTheme.colors
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val reduced = FTheme.reducedMotion
    val drop by animateDpAsState(if (pressed && enabled) 3.dp else 0.dp, tween(if (reduced) 0 else 150), label = "drop")
    Box(
        modifier
            .padding(bottom = 4.dp)
            .then(if (description != null) Modifier.semantics { contentDescription = description } else Modifier)
            .clickable(source, indication = null, enabled = enabled, role = Role.Button, onClick = onClick),
    ) {
        Box(Modifier.matchParentSize().offset(y = 4.dp).clip(shape).background(c.edge))
        Box(Modifier.offset(y = drop).then(face), contentAlignment = Alignment.Center) { content() }
    }
}

/** Primary: gold gradient on a tactile lip, 54px, full width at the bottom of a flow. */
@Composable
fun PrimaryButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val c = FTheme.colors
    Tactile(
        onClick = onClick,
        shape = FShapes.pill,
        enabled = enabled,
        modifier = modifier.fillMaxWidth().alpha(if (enabled) 1f else 0.5f),
        face = Modifier.fillMaxWidth().height(54.dp).clip(FShapes.pill).background(AccentBrush),
    ) {
        Text(text, style = FType.button, color = c.accentInk)
    }
}

/** Secondary: card ground with a hairline, 52px. */
@Composable
fun SecondaryButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val c = FTheme.colors
    Box(
        modifier
            .fillMaxWidth()
            .height(52.dp)
            .alpha(if (enabled) 1f else 0.45f)
            .pressable(if (enabled) onClick else null)
            .clip(FShapes.pill)
            .background(c.card)
            .border(1.dp, c.line, FShapes.pill),
        contentAlignment = Alignment.Center,
    ) { Text(text, style = FType.button.copy(fontSize = FType.button.fontSize * 0.97f), color = c.text) }
}

/** Danger outline: Delete only. */
@Composable
fun DangerButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    val c = FTheme.colors
    Box(
        modifier
            .fillMaxWidth()
            .height(52.dp)
            .alpha(if (enabled) 1f else 0.35f)
            .pressable(if (enabled) onClick else null)
            .clip(FShapes.pill)
            .border(1.5.dp, c.loss, FShapes.pill),
        contentAlignment = Alignment.Center,
    ) { Text(text, style = FType.button.copy(fontSize = FType.button.fontSize * 0.97f), color = c.loss) }
}

/** Dashed add: "+ New account" only. */
@Composable
fun DashedAddButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Box(
        modifier
            .fillMaxWidth()
            .height(52.dp)
            .pressable(onClick)
            .clip(FShapes.pill)
            .dashedBorder(c.accent, 1.5.dp, 999.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, style = FType.button.copy(fontSize = FType.button.fontSize * 0.97f), color = c.accent) }
}

private fun Modifier.dashedBorder(color: Color, width: Dp, radius: Dp): Modifier =
    this.drawBehind {
        val w = width.toPx()
        val r = minOf(radius.toPx(), size.height / 2)
        drawRoundRect(
            color = color,
            topLeft = androidx.compose.ui.geometry.Offset(w / 2, w / 2),
            size = androidx.compose.ui.geometry.Size(size.width - w, size.height - w),
            cornerRadius = androidx.compose.ui.geometry.CornerRadius(r, r),
            style = androidx.compose.ui.graphics.drawscope.Stroke(
                width = w,
                pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())),
            ),
        )
    }

/** A round tactile icon button (deck arrows, view toggle, back). Always labelled. */
@Composable
fun RoundIconButton(
    path: String,
    description: String,
    onClick: () -> Unit,
    ground: Color? = null,
    tint: Color? = null,
    size: Dp = 40.dp,
    dimmed: Boolean = false,
) {
    val c = FTheme.colors
    Tactile(
        onClick = onClick,
        shape = CircleShape,
        description = description,
        modifier = Modifier.alpha(if (dimmed) 0.35f else 1f),
        face = Modifier.size(size).clip(CircleShape).background(ground ?: c.card),
    ) {
        FIcon(path, tint ?: c.text, 18.dp, stroke = if (path == FIcons.LIST || path == FIcons.CARDS) 2f else 1.9f)
    }
}

/** The Profile avatar: gold disc with the initial. */
@Composable
fun Avatar(letter: String, onClick: () -> Unit, size: Dp = 42.dp) {
    val c = FTheme.colors
    Tactile(
        onClick = onClick,
        shape = CircleShape,
        description = "Profile",
        face = Modifier.size(size).clip(CircleShape).background(AccentBrush),
    ) {
        Text(letter, style = FType.sectionTitle, color = c.accentInk)
    }
}

/** A choice chip (filters, Dark/Light, Paper/Live). Active: gold fill with accent-ink. */
@Composable
fun ChoiceChip(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
) {
    val c = FTheme.colors
    Box(
        modifier
            .alpha(if (enabled) 1f else 0.45f)
            .pressable(if (enabled) onClick else null, role = Role.Tab)
            .clip(FShapes.pill)
            .then(if (selected) Modifier.background(AccentBrush) else Modifier.background(c.chip))
            .padding(horizontal = 16.dp, vertical = 9.dp),
    ) {
        Text(label, style = FType.label.copy(fontSize = FType.label.fontSize * 1.08f, fontWeight = androidx.compose.ui.text.font.FontWeight.ExtraBold), color = if (selected) c.accentInk else c.muted)
    }
}

/** Shape helper for rounded corners in dp. */
fun rounded(r: Dp) = RoundedCornerShape(r)
