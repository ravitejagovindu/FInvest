package com.finvest.app.net

import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/** The backend's 11 APIs (phase 9b design, section 4). */
interface FinvestApi {
    @GET("accounts")
    suspend fun accounts(): List<Account>

    @GET("accounts/{id}")
    suspend fun account(@Path("id") accountId: String): Account

    @GET("accounts/{id}/values")
    suspend fun values(@Path("id") accountId: String, @Query("since") since: String? = null): List<DailyValue>

    @GET("accounts/{id}/positions")
    suspend fun positions(@Path("id") accountId: String): List<Position>

    @GET("accounts/{id}/trades")
    suspend fun trades(@Path("id") accountId: String): List<ClosedTrade>

    @GET("accounts/{id}/suggestions")
    suspend fun suggestions(@Path("id") accountId: String): List<Suggestion>

    @GET("strategies")
    suspend fun strategies(): List<StrategySummary>

    @GET("strategies/{id}")
    suspend fun strategy(@Path("id") strategyId: String): StrategyDetail

    @GET("status")
    suspend fun status(): DataStatus

    @POST("accounts")
    suspend fun createAccount(@Body body: NewAccountRequest): Account

    /** Returns the deleted account's id as a JSON string. */
    @DELETE("accounts/{id}")
    suspend fun deleteAccount(@Path("id") accountId: String): String
}
