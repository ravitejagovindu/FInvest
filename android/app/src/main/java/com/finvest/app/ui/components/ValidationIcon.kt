package com.finvest.app.ui.components

import androidx.compose.runtime.Composable
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.finvest.app.net.Validation
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.util.ValidationState
import com.finvest.app.util.ValidationWords

/**
 * The small validation status icon on a strategy row, with its word for accessibility:
 * a tick in a circle (gain), a cross in a circle (loss), a clock for older settings (warn),
 * a dash when not validated (muted).
 */
@Composable
fun ValidationIcon(validation: Validation?, size: Dp = 20.dp) {
    val c = FTheme.colors
    val state = ValidationWords.state(validation)
    val (path, color) = when (state) {
        ValidationState.PASSED -> FIcons.TICK_CIRCLE to c.gain
        ValidationState.NOT_PASSED -> FIcons.CROSS_CIRCLE to c.loss
        ValidationState.OLDER -> FIcons.CLOCK to c.warn
        ValidationState.NONE -> FIcons.DASH to c.muted
    }
    FIcon(path, color, size, description = state.word)
}
