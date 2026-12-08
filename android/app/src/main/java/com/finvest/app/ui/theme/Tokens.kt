package com.finvest.app.ui.theme

import androidx.compose.runtime.Immutable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp

/** The colour tokens of tokens.json, one set per theme. No other colours are used. */
@Immutable
data class FColors(
    val dark: Boolean,
    val bg: Color,
    val card: Color,
    val card2: Color,
    val chip: Color,
    val line: Color,
    val text: Color,
    val muted: Color,
    val accent: Color,
    val accent2: Color,
    val accentInk: Color,
    val gain: Color,
    val loss: Color,
    val warn: Color,
    val onSignal: Color,
    val liveInk: Color,
    val heroInk: Color,
    val heroInk2: Color,
    val edge: Color,
    val glow1: Color,
    val glow2: Color,
    val scrim: Color,
    /** shadow-card colour (dark: #000000, light: rgba(180,83,9,0.45)). */
    val shadow: Color,
) {
    /** The dashed perforation: text at 22%, as the prototype draws it. */
    val perf: Color get() = text.copy(alpha = 0.22f)

    /** Card borders: accent mixed 18% into line, as the prototype's color-mix. */
    fun border(accentShare: Float = 0.18f): Color = lerp(line, accent, accentShare)

    /** A status colour tinted onto transparent (status chips, banners). */
    fun tint(c: Color, share: Float = 0.16f): Color = c.copy(alpha = share)
}

object Tokens {
    // gradient-accent: linear-gradient(135deg, #ffc15e, #ff7a45)
    val accentStart = Color(0xFFFFC15E)
    val accentEnd = Color(0xFFFF7A45)

    // gradient-foil: linear-gradient(100deg, #ffe6a3, #ffb347 40%, #ff8a4a 70%, #ffd27a)
    val foil = listOf(
        0f to Color(0xFFFFE6A3),
        0.4f to Color(0xFFFFB347),
        0.7f to Color(0xFFFF8A4A),
        1f to Color(0xFFFFD27A),
    )

    // gradient-hero-dark / -light: two radial glows over a 150deg linear ground.
    val heroDarkGlowA = Color(0x99FF6A3D)
    val heroDarkGlowB = Color(0x66E0206E)
    val heroLightGlowA = Color(0xBBFF6A3D)
    val heroLightGlowB = Color(0x77E0206E)
    val heroDarkGround = listOf(Color(0xFF2D1526), Color(0xFF160A14))
    val heroLightGround = listOf(Color(0xFF321629), Color(0xFF170B15))

    /** shadow-dock: rgba(0,0,0,0.55). */
    val dockShadow = Color(0x8C000000)

    /** The chart line and area: #ffb347 (accent, dark), as the prototype draws it on the hero in both themes. */
    val chartLine = Color(0xFFFFB347)

    val Dark = FColors(
        dark = true,
        bg = Color(0xFF140A12),
        card = Color(0xFF211220),
        card2 = Color(0xFF2D1830),
        chip = Color(0xFF2D1830),
        line = Color(0xFF3A2338),
        text = Color(0xFFFFF0E6),
        muted = Color(0xFFCBAAB3),
        accent = Color(0xFFFFB347),
        accent2 = Color(0xFFFF6A3D),
        accentInk = Color(0xFF2A1200),
        gain = Color(0xFF4EE3A0),
        loss = Color(0xFFFF6B88),
        warn = Color(0xFFFFD166),
        onSignal = Color(0xFF160509),
        liveInk = Color(0xFF1A1000),
        heroInk = Color(0xFFFFF0E6),
        heroInk2 = Color(0xFFDCBCC3),
        edge = Color(0xFFB8561A),
        glow1 = Color(0x40FF8A4A),
        glow2 = Color(0x30E0206E),
        scrim = Color(10, 0, 8).copy(alpha = 0.7f),
        shadow = Color(0xFF000000),
    )

    val Light = FColors(
        dark = false,
        bg = Color(0xFFFFF1E3),
        card = Color(0xFFFFFAF5),
        card2 = Color(0xFFFFE6D2),
        chip = Color(0xFFFFE2CC),
        line = Color(0xFFF2D7C2),
        text = Color(0xFF2C1220),
        muted = Color(0xFF6D5260),
        accent = Color(0xFFB45309),
        accent2 = Color(0xFFE2552B),
        accentInk = Color(0xFF2A1200),
        gain = Color(0xFF0A7A50),
        loss = Color(0xFFC21D4A),
        warn = Color(0xFF96550A),
        onSignal = Color(0xFFFFFFFF),
        liveInk = Color(0xFFFFFFFF),
        heroInk = Color(0xFFFFF0E6),
        heroInk2 = Color(0xFFE2C4CA),
        edge = Color(0xFF7C3A0A),
        glow1 = Color(0x40FF8A4A),
        glow2 = Color(0x22E0206E),
        scrim = Color(60, 10, 30).copy(alpha = 0.45f),
        shadow = Color(180, 83, 9).copy(alpha = 0.45f),
    )
}
