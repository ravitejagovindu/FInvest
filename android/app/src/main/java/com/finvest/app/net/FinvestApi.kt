package com.finvest.app.net

import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * The backend's APIs: the 11 of phase 9b, the daily job and catch-up of phase 9d, performance (9e),
 * sign-in with the cost defaults (phase 12), the strategy actions (phase 13), and the markets (phase 17).
 * The market-aware ones take the market's name (a missing one is the home market). Every API except
 * register, login and reset-password needs the bearer token, which the client adds.
 */
interface FinvestApi {
    @POST("register")
    suspend fun register(@Body body: RegisterRequest): SignedIn

    @POST("login")
    suspend fun login(@Body body: LoginRequest): SignedIn

    @POST("reset-password")
    suspend fun resetPassword(@Body body: ResetPasswordRequest): PasswordReset

    @POST("logout")
    suspend fun logout(): LoggedOut

    @GET("me")
    suspend fun me(): User

    @POST("change-password")
    suspend fun changePassword(@Body body: ChangePasswordRequest): User

    /** Owner only: a new password and recovery code for a user. */
    @POST("users/{username}/reset")
    suspend fun resetUser(@Path("username") username: String): UserReset

    @GET("markets")
    suspend fun markets(): List<Market>

    /** Owner only: every market name that is enabled, has a source or has data. */
    @GET("markets/setup")
    suspend fun setupMarkets(): List<SetupName>

    /** Owner only: a market's setup state (its data, history, running job and last result). */
    @GET("markets/{name}/setup")
    suspend fun marketSetup(@Path("name") name: String): SetupState

    /** Owner only: starts a setup job (create, fill or copy) in the background (202). */
    @POST("markets/{name}/setup")
    suspend fun startMarketSetup(@Path("name") name: String, @Body body: SetupRequest): Started

    @GET("cost-defaults")
    suspend fun costDefaults(@Query("market") market: String? = null): Map<String, Double>

    @GET("accounts")
    suspend fun accounts(): List<Account>

    @GET("accounts/{id}")
    suspend fun account(@Path("id") accountId: String): Account

    @GET("accounts/{id}/values")
    suspend fun values(@Path("id") accountId: String, @Query("since") since: String? = null): List<DailyValue>

    @GET("accounts/{id}/performance")
    suspend fun performance(@Path("id") accountId: String): Performance

    @GET("accounts/{id}/positions")
    suspend fun positions(@Path("id") accountId: String): List<Position>

    @GET("accounts/{id}/trades")
    suspend fun trades(@Path("id") accountId: String): List<ClosedTrade>

    @GET("accounts/{id}/suggestions")
    suspend fun suggestions(@Path("id") accountId: String): List<Suggestion>

    @GET("strategies")
    suspend fun strategies(@Query("market") market: String? = null): List<StrategySummary>

    @GET("strategies/{id}")
    suspend fun strategy(@Path("id") strategyId: String, @Query("market") market: String? = null): StrategyDetail

    /** Runs the register step on the server, then returns the strategies as GET /strategies. */
    @POST("strategies/refresh")
    suspend fun refreshStrategies(): List<StrategySummary>

    /** Owner only: starts a backtest and validation in the background (202). */
    @POST("strategies/{id}/validate")
    suspend fun validate(@Path("id") strategyId: String, @Body body: ValidationAccount, @Query("market") market: String? = null): Started

    /** Owner only: the validation's progress. */
    @GET("strategies/{id}/validation")
    suspend fun validation(@Path("id") strategyId: String, @Query("market") market: String? = null): ValidationStatus

    /** Owner only: sets the backtest and/or paper status; returns the strategy. */
    @POST("strategies/{id}/status")
    suspend fun setStatus(@Path("id") strategyId: String, @Body body: StatusRequest): StrategyDetail

    @GET("status")
    suspend fun status(@Query("market") market: String? = null): DataStatus

    @POST("accounts")
    suspend fun createAccount(@Body body: NewAccountRequest): Account

    /** Returns the deleted account's id as a JSON string. */
    @DELETE("accounts/{id}")
    suspend fun deleteAccount(@Path("id") accountId: String): String

    @GET("jobs")
    suspend fun jobs(@Query("market") market: String? = null): Jobs

    @POST("jobs/run")
    suspend fun runPass(@Body body: MarketRequest): Started

    /** The rows it changed, with their new status. */
    @POST("jobs/clear-stuck")
    suspend fun clearStuck(@Body body: MarketRequest): List<JobRun>

    @POST("accounts/{id}/catch-up")
    suspend fun catchUp(@Path("id") accountId: String): Started
}
