package com.finvest.app.util

/** The sign-in checks the app makes before asking the server, and how a code is shown. Plain Kotlin. */
object SignInRules {
    const val MIN_PASSWORD = 8
    private val USERNAME = Regex("[A-Za-z0-9._-]{3,30}")

    fun usernameProblem(username: String): String? =
        if (USERNAME.matches(username.trim())) null
        else "The username must be 3 to 30 letters, digits, dots, dashes or underscores."

    /** The new password typed twice: too short, or the two do not match. */
    fun newPasswordProblem(password: String, again: String): String? = when {
        password.length < MIN_PASSWORD -> "The password must be at least $MIN_PASSWORD characters."
        password != again -> "The two passwords are not the same."
        else -> null
    }

    fun registerProblem(username: String, displayName: String, password: String, again: String): String? =
        usernameProblem(username)
            ?: (if (displayName.trim().length in 1..60) null else "The name must be 1 to 60 characters.")
            ?: newPasswordProblem(password, again)

    /** A code in groups of four for reading: "ABCD EFGH JKMN". */
    fun grouped(code: String): String = code.chunked(4).joinToString(" ")
}
