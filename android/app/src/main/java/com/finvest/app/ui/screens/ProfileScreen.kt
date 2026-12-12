package com.finvest.app.ui.screens

import androidx.compose.foundation.background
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
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import com.finvest.app.BuildConfig
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.Routes
import com.finvest.app.ui.components.AccentBrush
import com.finvest.app.ui.components.ChoiceChip
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.KeyValueRow
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.open
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.SyncWords

/**
 * Profile: the user's name (GET /me), the Accounts, Strategies and Market sync rows, each opening its own
 * page, the Market setup and Users rows for the owner only, Settings, then Change password and Log out.
 */
@Composable
fun ProfileScreen(vm: AppViewModel, nav: NavHostController) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    val settings by vm.settings.collectAsStateWithLifecycle()
    val me by vm.me.collectAsStateWithLifecycle()
    val jobs = rememberJobs(vm, data.market?.name, data.accounts to data.status)
    PageFrame("Profile", onBack = { nav.popBackStack() }) {
        HeroCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Box(Modifier.size(64.dp).clip(CircleShape).background(AccentBrush), contentAlignment = Alignment.Center) {
                    Text(initial(me?.displayName), style = FType.screenTitle.copy(fontSize = FType.screenTitle.fontSize * 0.87f), color = c.accentInk)
                }
                Column {
                    Text(me?.displayName ?: "Loading…", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.19f), color = c.heroInk)
                    me?.let { Text(it.username, style = FType.label, color = c.heroInk2) }
                }
            }
        }
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }

        FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) {
                KeyValueRow("Accounts", count(data.accounts.size, "account", "accounts"), onClick = { nav.open(Routes.ACCOUNTS) })
                KeyValueRow("Strategies", count(data.strategies.size, "strategy", "strategies"), onClick = { nav.open(Routes.STRATEGIES) })
                val sync = jobs.jobs?.let(SyncWords::profileValue)
                    ?: if (jobs.failure != null) "Not available" else "Loading…"
                val owner = me?.isOwner == true
                KeyValueRow("Market sync", sync, divider = owner, onClick = { nav.open(Routes.SYNC) })
                if (owner) {
                    KeyValueRow("Market setup", "Create, fill, copy", onClick = { nav.open(Routes.SETUP) })
                    KeyValueRow("Users", "Reset a user", divider = false, onClick = { nav.open(Routes.USERS) })
                }
            }
        }

        SectionHeader("Settings")
        FCard(Modifier.fillMaxWidth()) {
            Text("Appearance", style = FType.label, color = c.muted, modifier = Modifier.padding(bottom = 10.dp))
            val dark = settings?.dark ?: true
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ChoiceChip("Dark", dark, { vm.setDark(true) })
                ChoiceChip("Light", !dark, { vm.setDark(false) })
            }
        }
        FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) {
                KeyValueRow("Server", settings?.address.orEmpty().ifEmpty { "Not set" }, onClick = { nav.open(Routes.SERVER) })
                KeyValueRow("App version", BuildConfig.VERSION_NAME, divider = false)
            }
        }
        SecondaryButton("Change password", { nav.open(Routes.PASSWORD) }, Modifier.fillMaxWidth())
        SecondaryButton("Log out", vm::logout, Modifier.fillMaxWidth())
    }
}

/** "1 account", "3 accounts". */
private fun count(n: Int, one: String, many: String): String = "$n ${if (n == 1) one else many}"
