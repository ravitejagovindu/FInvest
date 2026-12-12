package com.finvest.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.net.Market
import com.finvest.app.util.Markets

/** A labelled input: 52px, card ground, hairline border, radius-sm, an optional unit on the right. */
@Composable
fun LabeledField(
    label: String,
    value: String,
    onChange: (String) -> Unit,
    modifier: Modifier = Modifier,
    unit: String? = null,
    placeholder: String? = null,
    keyboard: KeyboardType = KeyboardType.Text,
    secret: Boolean = false,
) {
    val c = FTheme.colors
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (label.isNotEmpty()) Text(label, style = FType.label, color = c.muted)
        Box(
            Modifier
                .fillMaxWidth()
                .height(52.dp)
                .clip(FShapes.sm)
                .background(c.card)
                .border(1.dp, c.line, FShapes.sm)
                .padding(horizontal = 16.dp),
            contentAlignment = Alignment.CenterStart,
        ) {
            BasicTextField(
                value = value,
                onValueChange = onChange,
                singleLine = true,
                textStyle = FType.body.copy(color = c.text),
                cursorBrush = SolidColor(c.accent),
                keyboardOptions = KeyboardOptions(keyboardType = keyboard),
                visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(end = if (unit != null) 56.dp else 0.dp)
                    .semantics { contentDescription = label.ifEmpty { placeholder.orEmpty() } },
                decorationBox = { inner ->
                    if (value.isEmpty() && placeholder != null) Text(placeholder, style = FType.body, color = c.muted)
                    inner()
                },
            )
            if (unit != null) {
                Text(unit, style = FType.body.copy(fontSize = FType.body.fontSize * 0.93f), color = c.muted, modifier = Modifier.align(Alignment.CenterEnd))
            }
        }
    }
}

/**
 * A market dropdown: the selected market's label in a field, and a menu of every market (the list
 * comes from GET /markets; the home market is preselected by the caller). Always shown, even with one market.
 */
@Composable
fun MarketDropdown(
    markets: List<Market>,
    selected: String?,
    onPick: (String) -> Unit,
    modifier: Modifier = Modifier,
    label: String = "Market",
    enabled: Boolean = true,
) {
    val c = FTheme.colors
    var open by remember { mutableStateOf(false) }
    val current = Markets.selected(markets, selected)
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        if (label.isNotEmpty()) Text(label, style = FType.label, color = c.muted)
        Box {
            Row(
                Modifier
                    .fillMaxWidth()
                    .height(52.dp)
                    .clip(FShapes.sm)
                    .background(c.card)
                    .border(1.dp, c.line, FShapes.sm)
                    .pressable(if (enabled && markets.isNotEmpty()) ({ open = true }) else null, role = Role.DropdownList, label = "$label: ${current?.label.orEmpty()}")
                    .padding(horizontal = 16.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(current?.label ?: "Loading…", style = FType.body, color = c.text, modifier = Modifier.weight(1f))
                Text("▾", style = FType.body, color = c.muted)
            }
            DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
                markets.forEach { m ->
                    DropdownMenuItem(
                        text = { Text(m.label, style = FType.body, color = if (m.name == current?.name) c.accent else c.text) },
                        onClick = {
                            open = false
                            onPick(m.name)
                        },
                    )
                }
            }
        }
    }
}
