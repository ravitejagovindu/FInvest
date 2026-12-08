package com.finvest.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.AccentBrush
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.GlowBackground
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.rise
import com.finvest.app.ui.components.rounded
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType

/**
 * The server address (host and port) and the optional key. On first launch it is the only screen;
 * later it opens from Profile, Settings, Server.
 */
@Composable
fun ServerScreen(vm: AppViewModel, firstLaunch: Boolean, onDone: () -> Unit) {
    val c = FTheme.colors
    val settings by vm.settings.collectAsStateWithLifecycle()
    var address by rememberSaveable { mutableStateOf(settings?.address.orEmpty()) }
    var key by rememberSaveable { mutableStateOf(settings?.key.orEmpty()) }
    var problem by rememberSaveable { mutableStateOf<String?>(null) }

    fun save() {
        problem = vm.saveServer(address, key)
        if (problem == null) onDone()
    }

    if (firstLaunch) {
        GlowBackground {
            Column(
                Modifier.fillMaxSize().statusBarsPadding().imePadding().padding(horizontal = 28.dp),
                verticalArrangement = Arrangement.spacedBy(34.dp, Alignment.CenterVertically),
            ) {
                Column(Modifier.rise(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    Box(Modifier.size(68.dp).clip(rounded(22.dp)).background(AccentBrush), contentAlignment = Alignment.Center) {
                        FIcon(FIcons.MARK, c.accentInk, 34.dp, stroke = 2.6f)
                    }
                    FoilText("FInvest", FType.heroNumber, Modifier.padding(top = 6.dp))
                    Text("Rules-first investing for NSE stocks.", style = FType.body, color = c.muted)
                }
                Column(Modifier.rise(120), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                    LabeledField("Server address", address, { address = it; problem = null }, placeholder = "name:8000", keyboard = KeyboardType.Uri)
                    problem?.let { StatusBanner("Check the address.", it, c.loss) }
                    PrimaryButton("Save", ::save, Modifier.padding(top = 8.dp), enabled = address.isNotBlank())
                    Text("The key can be added later in Profile, Settings.", style = FType.label, color = c.muted)
                }
            }
        }
    } else {
        PageFrame("Server", onBack = onDone, footer = { PrimaryButton("Save", ::save, enabled = address.isNotBlank()) }) {
            LabeledField("Server address", address, { address = it; problem = null }, placeholder = "name:8000", keyboard = KeyboardType.Uri)
            LabeledField("Key", key, { key = it }, placeholder = "Optional", secret = true)
            Text("When the key is set, every request sends it in the X-API-Key header.", style = FType.label, color = c.muted)
            problem?.let { StatusBanner("Check the address.", it, c.loss) }
        }
    }
}
