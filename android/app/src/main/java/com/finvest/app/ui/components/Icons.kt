package com.finvest.app.ui.components

import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

/** The icon set of README section 5: 24px grid, round caps and joins, stroke only. */
object FIcons {
    const val DASHBOARD = "M4 13h6V4H4zM14 20h6v-9h-6zM14 4h6v4h-6zM4 20h6v-3H4z"
    const val SUGGESTIONS = "M13 2L4 14h7l-1 8 9-12h-7z"
    const val POSITIONS = "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5"
    const val MARK = "M4 17l5-5 4 3 7-8"
    const val NEXT = "M9 6l6 6-6 6"
    const val BACK = "M15 6l-6 6 6 6"
    const val CLOSE = "M6 6l12 12M18 6L6 18"
    const val LOCK = "M5 11h14v9H5zM8 11V8a4 4 0 0 1 8 0v3"
    const val CALENDAR = "M3 5h18v16H3zM3 10h18M8 3v4M16 3v4"
    const val STRATEGY = "M12 2v4M12 18v4M2 12h4M18 12h4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"
    const val ALERT = "M12 3l10 18H2zM12 10v5M12 18v.4"
    const val LIST = "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"
    const val CARDS = "M4 5h16v10H4zM6 19h12"
    const val BIN = "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"
    const val CHECK = "M5 13l4 4 10-10"

    // The strategy validation status (statistics design, section 10), in the same 24px stroke style.
    const val TICK_CIRCLE = "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12.4l2.8 2.8L16.2 9.8"
    const val CROSS_CIRCLE = "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM9.2 9.2l5.6 5.6M14.8 9.2l-5.6 5.6"
    const val CLOCK = "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5V12l3 2"
    const val DASH = "M7 12h10"

    // Refresh (phase 13, the Strategies header), in the same 24px stroke style.
    const val REFRESH = "M20 12a8 8 0 1 1-2.34-5.66M20 4v5h-5"

    // Empty-state pictures used by the prototype.
    const val SWAP = "M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"

    private val cache = HashMap<String, ImageVector>()

    fun vector(path: String, stroke: Float = 1.9f): ImageVector = cache.getOrPut("$path|$stroke") {
        ImageVector.Builder(defaultWidth = 24.dp, defaultHeight = 24.dp, viewportWidth = 24f, viewportHeight = 24f)
            .addPath(
                pathData = PathParser().parsePathString(path).toNodes(),
                fill = null,
                stroke = SolidColor(Color.Black),
                strokeLineWidth = stroke,
                strokeLineCap = StrokeCap.Round,
                strokeLineJoin = StrokeJoin.Round,
            )
            .build()
    }
}

/** An icon in currentColor. Decorative unless a description is given. */
@Composable
fun FIcon(path: String, tint: Color, size: Dp = 18.dp, stroke: Float = 1.9f, description: String? = null) {
    Icon(FIcons.vector(path, stroke), contentDescription = description, tint = tint, modifier = Modifier.size(size))
}
