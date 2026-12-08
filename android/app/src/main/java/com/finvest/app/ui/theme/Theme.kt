package com.finvest.app.ui.theme

import android.provider.Settings
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.platform.LocalContext

val LocalColors = staticCompositionLocalOf { Tokens.Dark }

/** True when the phone's animations are switched off: then all motion switches off. */
val LocalReducedMotion = staticCompositionLocalOf { false }

object FTheme {
    val colors: FColors
        @Composable get() = LocalColors.current
    val reducedMotion: Boolean
        @Composable get() = LocalReducedMotion.current
}

@Composable
fun FinvestTheme(dark: Boolean, content: @Composable () -> Unit) {
    val colors = if (dark) Tokens.Dark else Tokens.Light
    val context = LocalContext.current
    val reduced = remember(context) {
        Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) == 0f
    }
    val scheme = if (dark) {
        darkColorScheme(
            primary = colors.accent,
            onPrimary = colors.accentInk,
            background = colors.bg,
            onBackground = colors.text,
            surface = colors.card,
            onSurface = colors.text,
            surfaceVariant = colors.chip,
            onSurfaceVariant = colors.muted,
            outline = colors.line,
            error = colors.loss,
            surfaceContainerLow = colors.bg,
            surfaceContainer = colors.card,
            surfaceContainerHigh = colors.card,
        )
    } else {
        lightColorScheme(
            primary = colors.accent,
            onPrimary = colors.accentInk,
            background = colors.bg,
            onBackground = colors.text,
            surface = colors.card,
            onSurface = colors.text,
            surfaceVariant = colors.chip,
            onSurfaceVariant = colors.muted,
            outline = colors.line,
            error = colors.loss,
            surfaceContainerLow = colors.bg,
            surfaceContainer = colors.card,
            surfaceContainerHigh = colors.card,
        )
    }
    CompositionLocalProvider(LocalColors provides colors, LocalReducedMotion provides reduced) {
        MaterialTheme(colorScheme = scheme, content = content)
    }
}
