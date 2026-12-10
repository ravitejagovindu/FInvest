package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import com.finvest.app.data.AppData
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.Routes
import com.finvest.app.ui.components.BottomDock
import com.finvest.app.ui.components.DashedAddButton
import com.finvest.app.ui.components.DockTab
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.GlowBackground
import com.finvest.app.ui.components.NoticeCard
import com.finvest.app.ui.components.TabBody
import com.finvest.app.ui.components.TopBar
import com.finvest.app.ui.open

private val TABS = listOf(
    DockTab("Dashboard", FIcons.DASHBOARD),
    DockTab("Suggestions", FIcons.SUGGESTIONS),
    DockTab("Positions", FIcons.POSITIONS),
)

/** The top bar, the three tabs and the dock. */
@Composable
fun MainScreen(
    vm: AppViewModel,
    tab: Int,
    onTab: (Int) -> Unit,
    posView: Int,
    onPosView: (Int) -> Unit,
    nav: NavHostController,
) {
    val data by vm.data.collectAsStateWithLifecycle()
    val me by vm.me.collectAsStateWithLifecycle()
    var switcher by rememberSaveable { mutableStateOf(false) }
    val account = data.account ?: data.accounts.firstOrNull { it.accountId == data.currentId }

    GlowBackground {
        Column(Modifier.fillMaxSize().statusBarsPadding()) {
            TopBar(
                accountName = account?.name ?: "FInvest",
                mode = account?.mode,
                letter = initial(me?.displayName),
                onSwitch = { switcher = true },
                onProfile = { nav.open(Routes.PROFILE) },
            )
            Box(Modifier.weight(1f)) {
                TabContent(data, vm, tab, posView, onPosView, onTab, nav)
            }
        }
        BottomDock(TABS, tab, onTab, Modifier.align(Alignment.BottomCenter))
    }

    if (switcher) {
        AccountSwitcherSheet(
            data = data,
            onPick = {
                switcher = false
                if (it != data.currentId) vm.switchAccount(it)
            },
            onNew = {
                switcher = false
                nav.open(Routes.NEW)
            },
            onDismiss = { switcher = false },
        )
    }
}

@Composable
private fun TabContent(
    data: AppData,
    vm: AppViewModel,
    tab: Int,
    posView: Int,
    onPosView: (Int) -> Unit,
    onTab: (Int) -> Unit,
    nav: NavHostController,
) {
    val failure = data.failure
    if (!data.loaded) {
        TabBody(refreshing = data.loading || failure == null, onRefresh = vm::refresh) {
            if (failure != null) FailureCard(failure.message, failure.network, vm::refresh)
        }
        return
    }
    if (data.accounts.isEmpty()) {
        TabBody(refreshing = data.loading, onRefresh = vm::refresh) {
            NoticeCard(FIcons.DASHBOARD, "No accounts yet", "Create a paper account to start.") {
                DashedAddButton("+ New account", { nav.open(Routes.NEW) })
            }
        }
        return
    }
    when (tab) {
        0 -> DashboardScreen(data, vm, onPositions = { view -> onPosView(view); onTab(2) })
        1 -> SuggestionsScreen(data, vm)
        else -> PositionsScreen(data, vm, posView, onPosView, onOpen = { nav.open(Routes.position(it)) })
    }
}

/** The avatar letter: the first letter of the user's name, or a dot while it loads. */
fun initial(name: String?): String = name?.trim()?.firstOrNull()?.uppercaseChar()?.toString() ?: "·"
