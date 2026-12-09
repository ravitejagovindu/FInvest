package com.finvest.app.util

import com.finvest.app.net.Jobs

/** The daily job's words, and when to stop refreshing after a start. Plain JVM code. */
object JobWords {
    enum class Kind { RUNNING, STUCK, DONE, FAILED, HOLIDAY, NONE }

    /** A job_runs status as a word: IN_PROGRESS is Running while a pass runs, Stuck otherwise. */
    fun run(status: String, running: Boolean): Kind = when (status) {
        "IN_PROGRESS" -> if (running) Kind.RUNNING else Kind.STUCK
        "SUCCESS" -> Kind.DONE
        "FAILED" -> Kind.FAILED
        "HOLIDAY" -> Kind.HOLIDAY
        else -> Kind.NONE
    }

    /** The state chip: Running when a pass runs, otherwise from the newest row. */
    fun state(jobs: Jobs): Kind = when {
        jobs.running -> Kind.RUNNING
        jobs.runs.isEmpty() -> Kind.NONE
        else -> run(jobs.runs.first().status, false)
    }

    fun word(kind: Kind): String = when (kind) {
        Kind.RUNNING -> "Running"
        Kind.STUCK -> "Stuck"
        Kind.DONE -> "Done"
        Kind.FAILED -> "Failed"
        Kind.HOLIDAY -> "Holiday"
        Kind.NONE -> "None yet"
    }

    /** Seconds between refreshes after Run now or Catch up. */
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
