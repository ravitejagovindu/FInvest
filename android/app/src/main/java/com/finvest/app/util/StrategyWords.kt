package com.finvest.app.util

import com.finvest.app.net.Account
import com.finvest.app.net.StrategySummary
import com.finvest.app.net.Validation
import com.finvest.app.net.ValidationProgress

/** The words and rules of the strategy actions (phase 13). Plain JVM code. */
object StrategyWords {
    /** An account's status reason when its strategy is no longer supported. */
    const val REASON_INACTIVE = "strategy_inactive"

    const val INACTIVE = "Inactive"

    const val INACTIVE_ACCOUNT_BANNER =
        "This account's strategy is no longer supported. Create a new account with another strategy, then delete this one."

    /** The three statuses a strategy can have, in order. */
    val STATUSES = listOf("Not started", "Testing", "Approved")

    const val APPROVED = "Approved"

    /** An account paused because its strategy is no longer supported: shown as Inactive. */
    fun inactive(status: String?, reason: String?): Boolean = status == "paused" && reason == REASON_INACTIVE

    fun inactive(account: Account?): Boolean = account != null && inactive(account.status, account.statusReason)

    /** The account's status in one word: Inactive for a strategy_inactive pause, else the status. */
    fun accountStatus(status: String, reason: String?): String =
        if (inactive(status, reason)) INACTIVE else Format.words(status)

    /** Active strategies first, inactive at the end; each part keeps the server's order. */
    fun ordered(list: List<StrategySummary>): List<StrategySummary> = list.filter { it.active } + list.filterNot { it.active }

    /** The strategies New account offers: active, with an approved backtest. */
    fun usable(list: List<StrategySummary>): List<StrategySummary> =
        list.filter { it.active && it.backtestStatus == APPROVED }

    /** The progress as a fraction from 0 to 1; null when there is no total. */
    fun fraction(p: ValidationProgress?): Float? {
        val total = p?.total ?: return null
        if (total <= 0) return null
        return ((p.done ?: 0).toFloat() / total).coerceIn(0f, 1f)
    }

    /** "Started 10 Dec 2026 · 21:04", or null without a time. */
    fun started(p: ValidationProgress?): String? {
        val at = p?.started?.takeIf { it.isNotBlank() } ?: return null
        val time = Format.time(at)
        return "Started ${Format.fullDate(at)}" + if (time != null) " · $time" else ""
    }

    /** True when the progress belongs to a run that has ended (Finished or Failed). */
    fun ended(p: ValidationProgress?): Boolean = p?.finished == true

    /** True when a finished run failed without a result. */
    fun failed(p: ValidationProgress?): Boolean = p?.outcome == "Failed"

    /** The line after a run ends: the verdict it wrote, or why it failed. */
    fun endLine(p: ValidationProgress): String = when {
        failed(p) -> p.step?.removePrefix("Failed: ")?.replaceFirstChar { it.uppercaseChar() } ?: "The validation failed."
        else -> "The validation finished: ${p.outcome ?: "done"}."
    }

    /** What the confirm sheet says before backtest Approved: the verdict, and whether it is for the current settings. */
    fun approveVerdict(v: Validation?): String = when {
        v == null -> "Not validated yet. The server will refuse the approval."
        v.verdict != ValidationWords.PASSED -> "The latest validation is ${v.verdict}. The server will refuse the approval."
        !v.current -> "It passed for older settings. Validate again before approving; the server will refuse it now."
        else -> "It passed its validation for the current settings."
    }

    /** Whether the approval is expected to go through (the server decides). */
    fun approvable(v: Validation?): Boolean = v != null && v.verdict == ValidationWords.PASSED && v.current

    /** Seconds between refreshes while a validation runs. */
    const val POLL_SECONDS = 4L

    /**
     * Refreshes after a start before giving up on seeing the run: the backend starts the run detached,
     * so the first answer can come before the run holds its lock.
     */
    const val GRACE_POLLS = 4

    /** Whether to keep refreshing after this answer. */
    fun keepPolling(running: Boolean, seenRunning: Boolean, polls: Int): Boolean =
        running || (!seenRunning && polls < GRACE_POLLS)
}
