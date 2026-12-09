package com.finvest.app.util

import com.finvest.app.net.Jobs

/** The market sync's words, and when to stop refreshing after a start. Plain JVM code. */
object SyncWords {
    enum class Kind { RUNNING, STUCK, DONE, FAILED, HOLIDAY, NONE }

    /** A job_runs status as a kind: IN_PROGRESS is a sync in progress while a pass runs, stuck otherwise. */
    fun run(status: String, running: Boolean): Kind = when (status) {
        "IN_PROGRESS" -> if (running) Kind.RUNNING else Kind.STUCK
        "SUCCESS" -> Kind.DONE
        "FAILED" -> Kind.FAILED
        "HOLIDAY" -> Kind.HOLIDAY
        else -> Kind.NONE
    }

    /** The state chip: syncing when a pass runs, otherwise from the newest row. */
    fun state(jobs: Jobs): Kind = when {
        jobs.running -> Kind.RUNNING
        jobs.runs.isEmpty() -> Kind.NONE
        else -> run(jobs.runs.first().status, false)
    }

    fun word(kind: Kind): String = when (kind) {
        Kind.RUNNING -> "Syncing"
        Kind.STUCK -> "Stuck"
        Kind.DONE -> "Done"
        Kind.FAILED -> "Failed"
        Kind.HOLIDAY -> "Holiday"
        Kind.NONE -> "None yet"
    }

    /** What the Profile row shows for the market sync. */
    enum class Summary { SYNCED, SYNCING, NEEDS_ATTENTION, HOLIDAY, NONE }

    /**
     * The Profile row's state: Syncing while a pass runs; Needs attention when the newest row
     * failed or is stuck, or any account is behind; otherwise Synced or Holiday by the newest row.
     */
    fun summary(jobs: Jobs): Summary {
        if (jobs.running) return Summary.SYNCING
        val newest = jobs.runs.firstOrNull()
        val kind = newest?.let { run(it.status, false) }
        if (jobs.stuck || jobs.accounts.any { it.behind } || kind == Kind.FAILED || kind == Kind.STUCK) {
            return Summary.NEEDS_ATTENTION
        }
        return when (kind) {
            Kind.DONE -> Summary.SYNCED
            Kind.HOLIDAY -> Summary.HOLIDAY
            null -> Summary.NONE
            else -> Summary.NEEDS_ATTENTION
        }
    }

    /** "Synced · 8 Dec", "Syncing…", "Needs attention", "Holiday · 25 Dec", "None yet". */
    fun profileValue(jobs: Jobs): String = when (summary(jobs)) {
        Summary.SYNCING -> "Syncing…"
        Summary.NEEDS_ATTENTION -> "Needs attention"
        Summary.SYNCED -> "Synced · ${Format.shortDate(jobs.loadedThrough ?: jobs.runs.first().runDate)}"
        Summary.HOLIDAY -> "Holiday · ${Format.shortDate(jobs.runs.first().runDate)}"
        Summary.NONE -> "None yet"
    }

    /** Seconds between refreshes after Sync now or Catch up. */
    const val POLL_SECONDS = 3L

    /**
     * Refreshes after a start before giving up on seeing the pass: the backend starts the pass
     * detached, so the first answer can come before the pass holds its lock.
     */
    const val GRACE_POLLS = 4

    /** Whether to keep refreshing after this answer. */
    fun keepPolling(running: Boolean, seenRunning: Boolean, polls: Int): Boolean =
        running || (!seenRunning && polls < GRACE_POLLS)

    /** "2 retries", "1 retry", "No retries". */
    fun retries(n: Int): String = when (n) {
        0 -> "No retries"
        1 -> "1 retry"
        else -> "$n retries"
    }
}
