package com.finvest.app.util

import com.finvest.app.net.Currency
import java.math.BigDecimal
import java.math.RoundingMode
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.util.Locale
import kotlin.math.abs

/**
 * Display formatting, README section 3: real minus sign, signs always; money in a market's currency (its
 * symbol and grouping, lakh grouping for India). Plain JVM code.
 */
object Format {
    const val MINUS = "−"
    const val DASH = "—"

    /** 1234567 -> "12,34,567" (Indian grouping) for a non-negative whole-number string. */
    fun group(digits: String): String = group(digits, true)

    /** The digits of a non-negative whole number grouped the Indian way (12,34,567) or the western way (1,234,567). */
    fun group(digits: String, indian: Boolean): String {
        if (digits.length <= 3) return digits
        if (!indian) return digits.reversed().chunked(3).joinToString(",").reversed()
        val last3 = digits.takeLast(3)
        var rest = digits.dropLast(3)
        val parts = ArrayDeque<String>()
        while (rest.length > 2) {
            parts.addFirst(rest.takeLast(2))
            rest = rest.dropLast(2)
        }
        if (rest.isNotEmpty()) parts.addFirst(rest)
        return parts.joinToString(",") + "," + last3
    }

    private fun rounded(value: Double, places: Int): BigDecimal =
        BigDecimal.valueOf(abs(value)).setScale(places, RoundingMode.HALF_UP)

    private fun isZero(value: Double, places: Int) = rounded(value, places).signum() == 0

    /** Whole amounts of money: "₹2,09,951" (India); a negative amount gets the real minus sign. */
    fun money(value: Double, currency: Currency): String {
        val sign = if (value < 0 && !isZero(value, 0)) MINUS else ""
        return sign + currency.symbol + group(rounded(value, 0).toPlainString(), currency.indian)
    }

    /** Whole amounts of money, signed: "+₹2,060" or "−₹1,120". */
    fun signedMoney(value: Double, currency: Currency): String {
        val sign = if (value < 0 && !isZero(value, 0)) MINUS else "+"
        return sign + currency.symbol + group(rounded(value, 0).toPlainString(), currency.indian)
    }

    /** A price in the currency's decimals: "₹1,312.00" (India), "$1,234,567.00". */
    fun price(value: Double, currency: Currency): String {
        val places = currency.decimals
        val text = rounded(value, places).toPlainString()
        val whole = text.substringBefore('.')
        val sign = if (value < 0 && !isZero(value, places)) MINUS else ""
        val fraction = if (places > 0) "." + text.substringAfter('.') else ""
        return sign + currency.symbol + group(whole, currency.indian) + fraction
    }

    /** A signed price change in the currency's decimals: "+₹25.75". */
    fun signedPrice(value: Double, currency: Currency): String {
        val places = currency.decimals
        val text = rounded(value, places).toPlainString()
        val sign = if (value < 0 && !isZero(value, places)) MINUS else "+"
        val fraction = if (places > 0) "." + text.substringAfter('.') else ""
        return sign + currency.symbol + group(text.substringBefore('.'), currency.indian) + fraction
    }

    /** A signed percentage, two decimals: "+4.98%" or "−0.31%". */
    fun pct(value: Double): String {
        val sign = if (value < 0 && !isZero(value, 2)) MINUS else "+"
        return sign + rounded(value, 2).toPlainString() + "%"
    }

    /** An unsigned percentage, two decimals: "3.42%". */
    fun plainPct(value: Double): String {
        val sign = if (value < 0 && !isZero(value, 2)) MINUS else ""
        return sign + rounded(value, 2).toPlainString() + "%"
    }

    /** An R multiple, one decimal, signed: "+1.6R" or "−0.8R". */
    fun rMultiple(value: Double): String {
        val sign = if (value < 0 && !isZero(value, 1)) MINUS else "+"
        return sign + rounded(value, 1).toPlainString() + "R"
    }

    /** A ratio to two decimals: "1.85". */
    fun ratio(value: Double): String {
        val sign = if (value < 0 && !isZero(value, 2)) MINUS else ""
        return sign + rounded(value, 2).toPlainString()
    }

    /** A stored limit as typed: 15.0 -> "15%", 1.5 -> "1.5%". */
    fun limitPct(value: Double): String = number(value) + "%"

    /** A plain number without trailing zeros: 15.0 -> "15", 1.25 -> "1.25". */
    fun number(value: Double): String =
        BigDecimal.valueOf(value).setScale(2, RoundingMode.HALF_UP).stripTrailingZeros().toPlainString()

    fun shares(n: Int): String = if (n == 1) "1 share" else "$n shares"

    // ---------- dates ----------

    private val SHORT = DateTimeFormatter.ofPattern("EEE d MMM", Locale.ENGLISH)
    private val DAY_MONTH = DateTimeFormatter.ofPattern("d MMM", Locale.ENGLISH)
    private val LONG = DateTimeFormatter.ofPattern("EEEE, d MMM", Locale.ENGLISH)
    private val FULL = DateTimeFormatter.ofPattern("d MMM yyyy", Locale.ENGLISH)
    private val WEEKDAY = DateTimeFormatter.ofPattern("EEE", Locale.ENGLISH)

    fun date(iso: String?): LocalDate? = try {
        iso?.take(10)?.let(LocalDate::parse)
    } catch (_: DateTimeParseException) {
        null
    }

    /** "Fri 5 Dec". */
    fun shortDate(iso: String?): String = date(iso)?.format(SHORT) ?: iso.orEmpty()

    /** "5 Dec". */
    fun dayMonth(iso: String?): String = date(iso)?.format(DAY_MONTH) ?: iso.orEmpty()

    /** "3 Nov 2026". */
    fun fullDate(iso: String?): String = date(iso)?.format(FULL) ?: iso.orEmpty()

    /** "Fri". */
    fun weekday(iso: String?): String = date(iso)?.format(WEEKDAY) ?: ""

    /** "Monday, 8 Dec". */
    fun longDate(day: LocalDate): String = day.format(LONG)

    /** "19:42" from a stored timestamp such as 2026-12-05T19:42:10, or null. */
    fun time(timestamp: String?): String? {
        if (timestamp == null) return null
        val normal = timestamp.trim().replace(' ', 'T')
        return try {
            LocalDateTime.parse(normal.take(19)).format(DateTimeFormatter.ofPattern("HH:mm"))
        } catch (_: DateTimeParseException) {
            Regex("""(\d{2}:\d{2})""").find(timestamp)?.value
        }
    }

    /** Days from one ISO date to another, or null. */
    fun daysBetween(from: String?, to: String?): Int? {
        val a = date(from) ?: return null
        val b = date(to) ?: return null
        return java.time.temporal.ChronoUnit.DAYS.between(a, b).toInt()
    }

    fun days(n: Int): String = if (n == 1) "1 day" else "$n days"

    /** STOP_HIT -> "Stop hit": underscores replaced, first letter capitalised. */
    fun words(stored: String?): String {
        if (stored.isNullOrBlank()) return ""
        val text = stored.replace('_', ' ').trim().lowercase(Locale.ENGLISH)
        return text.replaceFirstChar { it.uppercaseChar() }
    }

    /** Two letters for a monogram disc: "KPITTECH" -> "KP". */
    fun mono(symbol: String): String = symbol.filter { it.isLetterOrDigit() }.take(2).uppercase(Locale.ENGLISH)

    /** An account monogram: first letter and first digit, "Paper 1" -> "P1". */
    fun accountMono(name: String): String {
        val letter = name.firstOrNull { it.isLetterOrDigit() }?.uppercaseChar()?.toString().orEmpty()
        val digit = Regex("""\d""").find(name)?.value.orEmpty()
        return (letter + digit).ifEmpty { "?" }
    }

    /** "Paper" / "Live" as an uppercase badge. */
    fun badge(mode: String): String = mode.uppercase(Locale.ENGLISH)
}
