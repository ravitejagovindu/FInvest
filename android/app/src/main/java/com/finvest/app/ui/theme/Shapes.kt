package com.finvest.app.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.unit.dp

/** Radius tokens of tokens.json. */
object FShapes {
    val xs = RoundedCornerShape(6.dp)
    val sm = RoundedCornerShape(16.dp)
    val md = RoundedCornerShape(24.dp)
    val lg = RoundedCornerShape(26.dp)
    val xl = RoundedCornerShape(30.dp)
    val ticket = RoundedCornerShape(28.dp)
    val sheet = RoundedCornerShape(topStart = 34.dp, topEnd = 34.dp)
    val dock = RoundedCornerShape(33.dp)
    val pill = RoundedCornerShape(999.dp)
}

/** Spacing tokens of tokens.json. */
object Space {
    val s1 = 4.dp
    val s2 = 8.dp
    val s3 = 10.dp
    val s4 = 12.dp
    val s5 = 14.dp
    val s6 = 16.dp
    val s7 = 18.dp
    val s8 = 22.dp
    val s9 = 28.dp

    /** Screens leave this much at the bottom so content clears the dock. */
    val dockClearance = 112.dp
}
