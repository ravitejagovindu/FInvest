package com.finvest.app.ui.components

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.unit.sp
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.ui.theme.Space
import com.finvest.app.ui.theme.Tokens

/** The account chip: gold mark, account name, PAPER/LIVE badge, chevron. Opens the switcher. */
@Composable
fun AccountChip(name: String, mode: String?, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    Row(
        modifier
            .heightIn(min = 44.dp)
            .semantics { contentDescription = "Switch account" }
            .pressable(onClick)
            .clip(FShapes.pill)
            .background(c.card)
            .border(1.dp, c.line, FShapes.pill)
            .padding(start = 6.dp, end = 12.dp, top = 6.dp, bottom = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Box(Modifier.size(30.dp).clip(CircleShape).background(AccentBrush), contentAlignment = Alignment.Center) {
            FIcon(FIcons.MARK, c.accentInk, 16.dp, stroke = 2.6f)
        }
        Text(name, style = FType.symbol, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
        if (mode != null) ModeBadge(mode)
        Box(Modifier.size(15.dp), contentAlignment = Alignment.Center) {
            Box(Modifier.size(15.dp).rotate(90f)) { FIcon(FIcons.NEXT, c.muted, 15.dp) }
        }
    }
}

/** The 62px top bar: account chip on the left, avatar (the user's initial) on the right. */
@Composable
fun TopBar(accountName: String, mode: String?, letter: String, onSwitch: () -> Unit, onProfile: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().height(62.dp).padding(start = 16.dp, end = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        AccountChip(accountName, mode, onSwitch, Modifier.weight(1f, fill = false))
        Spacer(Modifier.weight(1f))
        Avatar(letter, onProfile)
    }
}

data class DockTab(val label: String, val icon: String)

/** The floating dock: three tabs, 66px tall, 24px from the sides, 18px from the bottom. */
@Composable
fun BottomDock(tabs: List<DockTab>, selected: Int, onSelect: (Int) -> Unit, modifier: Modifier = Modifier) {
    val c = FTheme.colors
    val reduced = FTheme.reducedMotion
    val at by animateFloatAsState(
        selected.toFloat(),
        if (reduced) tween(0) else spring(dampingRatio = 0.55f, stiffness = 300f),
        label = "dock",
    )
    BoxWithConstraints(
        modifier
            .navigationBarsPadding()
            .padding(start = 24.dp, end = 24.dp, bottom = 18.dp)
            .fillMaxWidth()
            .height(66.dp)
            .shadow(20.dp, FShapes.dock, ambientColor = Tokens.dockShadow, spotColor = Tokens.dockShadow)
            .clip(FShapes.dock)
            .background(c.card)
            .border(1.dp, c.accent.copy(alpha = 0.28f), FShapes.dock)
            .padding(6.dp),
    ) {
        val w = maxWidth / tabs.size
        // the gold highlight on its lip
        Box(Modifier.offset(x = w * at).width(w).height(54.dp)) {
            Box(Modifier.matchParentSize().offset(y = 3.dp).clip(rounded(27.dp)).background(c.edge))
            Box(Modifier.matchParentSize().clip(rounded(27.dp)).background(AccentBrush))
        }
        Row(Modifier.fillMaxSize()) {
            tabs.forEachIndexed { i, tab ->
                val on = i == selected
                Column(
                    Modifier.weight(1f).fillMaxSize().pressable({ onSelect(i) }, role = Role.Tab),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(3.dp, Alignment.CenterVertically),
                ) {
                    FIcon(tab.icon, if (on) c.accentInk else c.muted, 21.dp)
                    Text(tab.label, style = FType.tag.copy(fontSize = 11.sp, letterSpacing = 0.sp), color = if (on) c.accentInk else c.muted)
                }
            }
        }
    }
}

/** A page: the back button and title bar (with an optional action on the right), then a scrolling column. */
@Composable
fun PageFrame(
    title: String,
    onBack: () -> Unit,
    footer: (@Composable () -> Unit)? = null,
    action: (@Composable () -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val c = FTheme.colors
    GlowBackground {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                RoundIconButton(FIcons.BACK, "Back", onBack)
                Text(title, style = FType.sectionTitle, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                if (action != null) action()
            }
            Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
            Column(
                Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(Space.s5),
                content = content,
            )
            if (footer != null) {
                Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
                Box(Modifier.navigationBarsPadding().padding(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 22.dp)) { footer() }
            }
        }
    }
}

/** A tab's scrolling body with pull-down refresh. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TabBody(refreshing: Boolean, onRefresh: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    PullToRefreshBox(isRefreshing = refreshing, onRefresh = onRefresh, modifier = Modifier.fillMaxSize()) {
        Column(
            Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = 16.dp, bottom = Space.dockClearance),
            verticalArrangement = Arrangement.spacedBy(Space.s5),
            content = content,
        )
    }
}

/** A tab's header: a 12px muted line over the screen title. */
@Composable
fun ScreenHeader(line: String, title: String) {
    val c = FTheme.colors
    Column(Modifier.padding(start = 4.dp, end = 4.dp, top = 2.dp).rise()) {
        Text(line, style = FType.label.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), color = c.muted)
        Text(title, style = FType.screenTitle, color = c.text, modifier = Modifier.padding(top = 2.dp))
    }
}

/** A section header: title on the left, a muted hint on the right. */
@Composable
fun SectionHeader(title: String, hint: String? = null) {
    val c = FTheme.colors
    Row(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, top = 6.dp), verticalAlignment = Alignment.Bottom) {
        Text(title, style = FType.sectionTitle, color = c.text, modifier = Modifier.weight(1f))
        if (hint != null) Text(hint, style = FType.label.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), color = c.muted)
    }
}

/** An empty or problem card: an icon disc, a title and one line. */
@Composable
fun NoticeCard(icon: String, title: String, line: String, action: (@Composable () -> Unit)? = null) {
    val c = FTheme.colors
    FCard(Modifier.fillMaxWidth().rise(), padding = 0.dp) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 32.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Box(Modifier.size(62.dp).clip(CircleShape).background(c.chip), contentAlignment = Alignment.Center) { FIcon(icon, c.accent, 26.dp) }
            Text(title, style = FType.sectionTitle, color = c.text, modifier = Modifier.padding(top = 12.dp), textAlign = TextAlign.Center)
            Text(line, style = FType.label.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 6.dp), textAlign = TextAlign.Center)
            if (action != null) Box(Modifier.padding(top = 18.dp)) { action() }
        }
    }
}

/**
 * "Market not set up yet", shown when the backend answers market_not_set_up. The owner gets a link to
 * Market setup (onOpen); anyone else is told to ask the owner.
 */
@Composable
fun NotSetUpCard(owner: Boolean, onOpen: (() -> Unit)?) {
    NoticeCard(
        FIcons.ALERT,
        "Market not set up yet",
        if (owner && onOpen != null) "Its data folder does not exist yet. Set it up in Market setup." else "Its data folder does not exist yet. The owner can set it up in Market setup.",
    ) { if (owner && onOpen != null) SecondaryButton("Open Market setup", onOpen, Modifier.width(220.dp)) }
}

/** The failure state: "Can't reach the server" with Retry, or the backend's message. */
@Composable
fun FailureCard(message: String, network: Boolean, onRetry: () -> Unit) {
    NoticeCard(
        FIcons.ALERT,
        if (network) "Can't reach the server" else "Something went wrong",
        if (network) "Check the server address in Profile, Settings." else message,
    ) { SecondaryButton("Retry", onRetry, Modifier.width(160.dp)) }
}

/** A bottom sheet: bg ground, radius-sheet top corners, a grab handle, closed by the scrim. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FSheet(onDismiss: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val c = FTheme.colors
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = state,
        shape = FShapes.sheet,
        containerColor = c.bg,
        contentColor = c.text,
        scrimColor = c.scrim,
        dragHandle = {
            Box(Modifier.padding(top = 10.dp, bottom = 2.dp).size(width = 42.dp, height = 5.dp).clip(rounded(9.dp)).background(c.line))
        },
        modifier = Modifier.border(1.dp, c.accent.copy(alpha = 0.28f), FShapes.sheet),
    ) {
        Column(
            Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            content = content,
        )
    }
}

/** A settings-style row: muted label on the left, bold value on the right. */
@Composable
fun KeyValueRow(label: String, value: String, divider: Boolean = true, onClick: (() -> Unit)? = null) {
    val c = FTheme.colors
    Column(Modifier.fillMaxWidth().then(if (onClick != null) Modifier.pressable(onClick) else Modifier)) {
        Row(Modifier.fillMaxWidth().padding(vertical = 13.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(label, style = FType.body.copy(fontSize = FType.value.fontSize), color = c.muted, modifier = Modifier.weight(1f))
            Text(value, style = FType.value, color = c.text, maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.End, modifier = Modifier.weight(1f, fill = false).padding(start = 12.dp))
            if (onClick != null) Box(Modifier.padding(start = 6.dp)) { FIcon(FIcons.NEXT, c.muted, 16.dp) }
        }
        if (divider) Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
    }
}
