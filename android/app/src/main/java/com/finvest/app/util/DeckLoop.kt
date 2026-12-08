package com.finvest.app.util

/**
 * The index arithmetic of a looping card deck (phase 9c design, section 8a). Plain JVM code.
 *
 * The deck holds [count] cards; `index` is the card on top. Next sends the top card to the back,
 * so the card behind it comes up; Previous brings the back card to the front. Both wrap, so the
 * deck never ends.
 */
object DeckLoop {

    /** Any whole number folded into 0 until count; 0 for an empty deck. */
    fun wrap(index: Int, count: Int): Int = if (count <= 0) 0 else index.mod(count)

    /** A loop needs two or more cards; with one, a swipe springs back and both buttons are dimmed. */
    fun canLoop(count: Int): Boolean = count >= 2

    /** The top card after Next or a swipe. */
    fun next(index: Int, count: Int): Int = if (canLoop(count)) wrap(index + 1, count) else wrap(index, count)

    /** The top card after Previous: the card that was at the back. */
    fun previous(index: Int, count: Int): Int = if (canLoop(count)) wrap(index - 1, count) else wrap(index, count)

    /** The counter: "3 of 11" for the third card on top; "0 of 0" for an empty deck. */
    fun counter(index: Int, count: Int): String =
        if (count <= 0) "0 of 0" else "${wrap(index, count) + 1} of $count"

    /** Where card [card] sits with [index] on top: 0 is the top, count - 1 the back. */
    fun depth(card: Int, index: Int, count: Int): Int = wrap(card - index, count)

    /**
     * The same as [depth] for a deck in motion, where [position] is the top index as a float that
     * moves by 1 per step and is not wrapped. The result lies in [0, count). A value above
     * count - 1 means the card is between the top and the back: it is in flight, and
     * [flight] tells how far.
     */
    fun relative(card: Int, position: Float, count: Int): Float {
        if (count <= 0) return 0f
        val r = (card - position) % count
        return if (r < 0f) r + count else r
    }

    /** How far a card in flight has gone, from 0 (just left the top) to 1 (settled at the back). */
    fun flight(relative: Float, count: Int): Float =
        if (count >= 2 && relative > count - 1) (count - relative).coerceIn(0f, 1f) else 0f

    /** Cards worth drawing: the top three, the one behind them and the back three (cards in flight). */
    fun drawn(card: Int, index: Int, count: Int): Boolean {
        val d = depth(card, index, count)
        return d <= 3 || d >= count - 3
    }
}
