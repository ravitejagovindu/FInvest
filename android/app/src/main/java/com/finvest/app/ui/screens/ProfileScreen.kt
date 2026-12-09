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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavHostController
import com.finvest.app.BuildConfig
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.Routes
import com.finvest.app.ui.components.AccentBrush
import com.finvest.app.ui.components.ChoiceChip
import com.finvest.app.ui.components.DashedAddButton
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FailureCard
import com.finvest.app.ui.components.HeroCard
import com.finvest.app.ui.components.KeyValueRow
import com.finvest.app.ui.components.ModeBadge
import com.finvest.app.ui.components.Monogram
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.Perforation
import com.finvest.app.ui.components.SectionHeader
import com.finvest.app.ui.open
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.Format
import com.finvest.app.util.JobWords

/** Profile: accounts, + New account, strategies and Settings. Nothing signs in. */
@Composable
fun ProfileScreen(vm: AppViewModel, nav: NavHostController) {
    val c = FTheme.colors
    val data by vm.data.collectAsStateWithLifecycle()
    val settings by vm.settings.collectAsStateWithLifecycle()
    PageFrame("Profile", onBack = { nav.popBackStack() }) {
        HeroCard(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                Box(Modifier.size(64.dp).clip(CircleShape).background(AccentBrush), contentAlignment = Alignment.Center) {
                    Text("R", style = FType.screenTitle.copy(fontSize = FType.screenTitle.fontSize * 0.87f), color = c.accentInk)
                }
                Text("Ravi", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.19f), color = c.heroInk)
            }
        }
        data.failure?.let { FailureCard(it.message, it.network, vm::refresh) }

        SectionHeader("Accounts", "Tap one for details")
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            data.accounts.forEach { a ->
                val current = a.accountId == data.currentId
                FCard(
                    Modifier.fillMaxWidth(),
                    borderColor = if (current) c.accent else c.line,
                    borderWidth = 1.5.dp,
                    onClick = { nav.open(Routes.account(a.accountId)) },
                    padding = 0.dp,
                ) {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Monogram(Format.accountMono(a.name))
                        Column(Modifier.weight(1f)) {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(a.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                                ModeBadge(a.mode)
                            }
                            Text("${a.openPositionCount} open · ${a.closedTradeCount} closed", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 3.dp))
                        }
                        AccountFigures(a)
                    }
                    if (current) {
                        Perforation()
                        Text("VIEWING NOW", style = FType.tag.copy(fontSize = FType.overline.fontSize), color = c.accent, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
                    }
                }
            }
        }
        DashedAddButton("+ New account", { nav.open(Routes.NEW) })

        SectionHeader("Strategies", "Tap one for details")
        data.strategies.forEach { s ->
            FCard(Modifier.fillMaxWidth(), onClick = { nav.open(Routes.strategy(s.strategyId)) }, padding = 0.dp) {
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Monogram(s.name.split(' ').filter { it.isNotEmpty() }.joinToString("") { it.take(1) }.take(2).uppercase())
                    Column(Modifier.weight(1f)) {
                        Text(s.name, style = FType.symbol.copy(fontSize = FType.symbol.fontSize * 1.03f), color = c.text)
                        Text(
                            "${s.frequency} · Used by ${s.accountsUsing} ${if (s.accountsUsing == 1) "account" else "accounts"}",
                            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
                        )
                    }
                    FIcon(FIcons.NEXT, c.muted, 18.dp)
                }
            }
        }

        SectionHeader("Daily job", "Runs and accounts")
        FCard(Modifier.fillMaxWidth(), padding = 0.dp) {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) {
                val latest = data.status?.latest
                val word = when (latest?.status) {
                    null -> "None yet"
                    "IN_PROGRESS" -> "Running"
                    else -> JobWords.word(JobWords.run(latest.status, false))
                }
                KeyValueRow("Last run", word, divider = false, onClick = { nav.open(Routes.JOBS) })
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
                KeyValueRow("Key", if (settings?.key.isNullOrBlank()) "Not set" else "Set", onClick = { nav.open(Routes.SERVER) })
                KeyValueRow("App version", BuildConfig.VERSION_NAME, divider = false)
            }
        }
    }
}
