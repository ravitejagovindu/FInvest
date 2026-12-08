package com.finvest.app.ui.theme

import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import com.finvest.app.R

// Both fonts are variable fonts; each weight sets its own wght axis.
@OptIn(ExperimentalTextApi::class)
private fun unbounded(weight: Int) = Font(
    R.font.unbounded,
    weight = FontWeight(weight),
    variationSettings = FontVariation.Settings(FontVariation.weight(weight)),
)

@OptIn(ExperimentalTextApi::class)
private fun figtree(resource: Int, weight: Int) = Font(
    resource,
    weight = FontWeight(weight),
    variationSettings = FontVariation.Settings(FontVariation.weight(weight)),
)

/** Unbounded: numbers, symbols and titles. Display weight 700. */
val Display = FontFamily(unbounded(500), unbounded(600), unbounded(700))

/** Figtree: everything else. Body weights 500 to 800. */
val Body = FontFamily(
    figtree(R.font.figtree_w400, 400),
    figtree(R.font.figtree_w500, 500),
    figtree(R.font.figtree_w600, 600),
    figtree(R.font.figtree_w700, 700),
    figtree(R.font.figtree_w700, 800),
)

/** The type styles of tokens.json. */
object FType {
    val heroNumber = TextStyle(fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 40.sp, lineHeight = 1.15.em, letterSpacing = (-0.8).sp)
    val screenTitle = TextStyle(fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 30.sp, lineHeight = 1.15.em, letterSpacing = (-1).sp)
    val cardNumber = TextStyle(fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 28.sp, lineHeight = 1.15.em, letterSpacing = (-0.5).sp)
    val sectionTitle = TextStyle(fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 16.sp, lineHeight = 1.25.em)
    val symbol = TextStyle(fontFamily = Display, fontWeight = FontWeight.Bold, fontSize = 14.5.sp, lineHeight = 1.2.em)

    val body = TextStyle(fontFamily = Body, fontWeight = FontWeight.Medium, fontSize = 15.sp, lineHeight = 1.4.em)
    val value = TextStyle(fontFamily = Body, fontWeight = FontWeight.Bold, fontSize = 14.5.sp, lineHeight = 1.3.em)
    val button = TextStyle(fontFamily = Body, fontWeight = FontWeight.ExtraBold, fontSize = 15.sp, lineHeight = 1.2.em)
    val label = TextStyle(fontFamily = Body, fontWeight = FontWeight.SemiBold, fontSize = 12.sp, lineHeight = 1.35.em)
    val tag = TextStyle(fontFamily = Body, fontWeight = FontWeight.ExtraBold, fontSize = 10.sp, lineHeight = 1.em, letterSpacing = 0.8.sp)
    val overline = TextStyle(fontFamily = Body, fontWeight = FontWeight.Bold, fontSize = 11.5.sp, lineHeight = 1.2.em, letterSpacing = 0.7.sp)
}
