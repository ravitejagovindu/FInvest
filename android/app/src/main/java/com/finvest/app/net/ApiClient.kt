package com.finvest.app.net

import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.HttpException
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

/** Builds the API from the connection settings kept on the phone. Plain JVM code. */
object ApiClient {
    val json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    /** `http://<address>/` from the typed address (host and port); null when it cannot be a URL. */
    fun baseUrl(address: String): String? {
        val host = address.trim()
            .removePrefix("http://")
            .removePrefix("https://")
            .trimEnd('/')
        if (host.isEmpty() || host.contains('/') || host.contains(' ')) return null
        val url = "http://$host/"
        return if (url.toHttpUrlOrNull() == null) null else url
    }

    /**
     * The API at the address. Each request carries `Authorization: Bearer <token>` when [token] gives one.
     * An answer of 401 to a request that carried a token calls [onUnauthorized] (the session has ended).
     */
    fun create(address: String, token: () -> String? = { null }, onUnauthorized: () -> Unit = {}): FinvestApi? {
        val base = baseUrl(address) ?: return null
        val client = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                val current = token()
                val request = if (!current.isNullOrBlank()) {
                    chain.request().newBuilder().header("Authorization", "Bearer $current").build()
                } else {
                    chain.request()
                }
                val response = chain.proceed(request)
                if (response.code == 401 && !current.isNullOrBlank()) onUnauthorized()
                response
            }
            .build()
        return Retrofit.Builder()
            .baseUrl(base)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
            .create(FinvestApi::class.java)
    }

    /** One failure, in plain words. `network` is true when the server could not be reached. */
    data class Failure(val message: String, val network: Boolean, val code: String? = null) {
        /** The backend said the market has no data folder yet (market_not_set_up). */
        val marketNotSetUp: Boolean get() = code == MARKET_NOT_SET_UP
    }

    const val MARKET_NOT_SET_UP = "market_not_set_up"

    fun failureOf(error: Throwable): Failure = when (error) {
        is HttpException -> {
            val text = try {
                error.response()?.errorBody()?.string()
            } catch (_: IOException) {
                null
            }
            val body = text?.let {
                try {
                    json.decodeFromString(ApiErrorBody.serializer(), it)
                } catch (_: SerializationException) {
                    null
                } catch (_: IllegalArgumentException) {
                    null
                }
            }
            Failure(plain(body?.message ?: "The server answered with error ${error.code()}."), false, body?.code)
        }
        is IOException -> Failure("Can't reach the server", true)
        is SerializationException -> Failure("The server sent data the app can't read.", false)
        else -> Failure(error.message?.let(::plain) ?: "Something went wrong.", false)
    }

    /** The backend's message as a sentence: first letter capitalised, a full stop at the end. */
    fun plain(message: String): String {
        val text = message.trim()
        if (text.isEmpty()) return text
        val first = text.replaceFirstChar { it.uppercaseChar() }
        return if (first.endsWith('.') || first.endsWith('?')) first else "$first."
    }
}
