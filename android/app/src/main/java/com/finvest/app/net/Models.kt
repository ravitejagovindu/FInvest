package com.finvest.app.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// The backend's JSON, field for field (phase 9b design, section 4 and 5).
// A field the backend can leave null is nullable here.

@Serializable
data class LatestDaily(
    @SerialName("date") val date: String,
    @SerialName("equity") val equity: Double,
    @SerialName("cash") val cash: Double,
    @SerialName("holdings_value") val holdingsValue: Double,
)

/** GET /accounts (each item), GET /accounts/{id}, POST /accounts. `strategies` only on the single account. */
@Serializable
data class Account(
    @SerialName("account_id") val accountId: String,
    @SerialName("name") val name: String,
    @SerialName("mode") val mode: String,
    @SerialName("status") val status: String,
    /** Why the account is paused: strategy_inactive when its strategy is no longer supported (phase 13). */
    @SerialName("status_reason") val statusReason: String? = null,
    @SerialName("start_date") val startDate: String,
    @SerialName("start_capital") val startCapital: Double,
    @SerialName("risk_per_trade_pct") val riskPerTradePct: Double,
    @SerialName("max_positions") val maxPositions: Int,
    @SerialName("max_total_risk_pct") val maxTotalRiskPct: Double,
    @SerialName("max_sector_pct") val maxSectorPct: Double,
    @SerialName("costs") val costs: Costs? = null,
    @SerialName("strategy_ids") val strategyIds: List<String>,
    @SerialName("open_position_count") val openPositionCount: Int,
    @SerialName("closed_trade_count") val closedTradeCount: Int,
    @SerialName("latest_daily") val latestDaily: LatestDaily?,
    @SerialName("strategies") val strategies: List<StrategyDetail>? = null,
    @SerialName("value") val value: Double?,
    @SerialName("cash") val cash: Double?,
    @SerialName("invested") val invested: Double?,
    @SerialName("holdings_count") val holdingsCount: Int,
    @SerialName("day_pct") val dayPct: Double?,
    @SerialName("gain_amount") val gainAmount: Double?,
    @SerialName("gain_pct") val gainPct: Double?,
    @SerialName("risk_used_pct") val riskUsedPct: Double?,
)

/** GET /accounts/{id}/values (each item). */
@Serializable
data class DailyValue(
    @SerialName("date") val date: String,
    @SerialName("equity") val equity: Double,
    @SerialName("cash") val cash: Double,
    @SerialName("holdings_value") val holdingsValue: Double,
    @SerialName("open_positions") val openPositions: Int,
)

/** GET /accounts/{id}/positions (each item). */
@Serializable
data class Position(
    @SerialName("position_id") val positionId: String,
    @SerialName("account_id") val accountId: String,
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("symbol") val symbol: String,
    @SerialName("sector") val sector: String?,
    @SerialName("entry_date") val entryDate: String,
    @SerialName("entry_price") val entryPrice: Double,
    @SerialName("shares_initial") val sharesInitial: Int,
    @SerialName("shares_remaining") val sharesRemaining: Int,
    @SerialName("initial_stop") val initialStop: Double,
    @SerialName("live_stop") val liveStop: Double,
    @SerialName("trailing_reference") val trailingReference: Double?,
    @SerialName("last_close") val lastClose: Double?,
    @SerialName("days_held") val daysHeld: Int,
    @SerialName("risk_amount") val riskAmount: Double?,
    @SerialName("costs_paid") val costsPaid: Double,
    @SerialName("gross_pnl") val grossPnl: Double,
    @SerialName("exit_rule") val exitRule: String?,
    @SerialName("exit_state") val exitState: String?,
    @SerialName("flags") val flags: String?,
    @SerialName("invested") val invested: Double?,
    @SerialName("current_value") val currentValue: Double?,
    @SerialName("pnl_amount") val pnlAmount: Double?,
    @SerialName("pnl_pct") val pnlPct: Double?,
    @SerialName("first_stop") val firstStop: Double,
    @SerialName("current_stop") val currentStop: Double,
    @SerialName("stop_increment") val stopIncrement: Double?,
    @SerialName("distance_to_stop_pct") val distanceToStopPct: Double?,
    /** True when the symbol is on an NSE surveillance list (ASM or GSM) in the latest snapshot. */
    @SerialName("under_surveillance") val underSurveillance: Boolean = false,
)

/** GET /accounts/{id}/trades (each item). */
@Serializable
data class ClosedTrade(
    @SerialName("trade_id") val tradeId: String?,
    @SerialName("account_id") val accountId: String,
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("symbol") val symbol: String,
    @SerialName("sector") val sector: String?,
    @SerialName("entry_date") val entryDate: String,
    @SerialName("exit_date") val exitDate: String,
    @SerialName("entry_price") val entryPrice: Double,
    @SerialName("exit_price") val exitPrice: Double,
    @SerialName("shares") val shares: Int,
    @SerialName("initial_stop") val initialStop: Double?,
    @SerialName("risk_amount") val riskAmount: Double?,
    @SerialName("gross_pnl") val grossPnl: Double,
    @SerialName("costs") val costs: Double,
    @SerialName("net_pnl") val netPnl: Double,
    @SerialName("r_multiple") val rMultiple: Double?,
    @SerialName("exit_reason") val exitReason: String?,
    @SerialName("flags") val flags: String?,
    @SerialName("return_pct") val returnPct: Double?,
)

/** GET /accounts/{id}/suggestions (each item): a ticket with its fill. */
@Serializable
data class Suggestion(
    @SerialName("ticket_id") val ticketId: String,
    @SerialName("account_id") val accountId: String,
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("signal_date") val signalDate: String,
    @SerialName("symbol") val symbol: String,
    @SerialName("sector") val sector: String?,
    @SerialName("rank") val rank: Int?,
    @SerialName("shares_planned") val sharesPlanned: Int?,
    @SerialName("reference_price") val referencePrice: Double?,
    @SerialName("stop") val stop: Double?,
    @SerialName("risk_amount") val riskAmount: Double?,
    @SerialName("status") val status: String,
    @SerialName("reason") val reason: String?,
    @SerialName("stage") val stage: String?,
    @SerialName("fill_date") val fillDate: String?,
    @SerialName("fill_price") val fillPrice: Double?,
    @SerialName("shares_bought") val sharesBought: Int?,
    @SerialName("fill_costs") val fillCosts: Double?,
    @SerialName("reduced_reason") val reducedReason: String?,
    @SerialName("reduced") val reduced: Boolean,
)

/** One gate's result: figure is null when it cannot be worked out (no trades, no losing trade). */
@Serializable
data class ValidationGate(
    @SerialName("gate") val gate: String,
    @SerialName("figure") val figure: Double?,
    @SerialName("mark") val mark: Double,
    @SerialName("passed") val passed: Boolean,
)

@Serializable
data class ValidationWindows(
    @SerialName("in") val inSample: List<String>?,
    @SerialName("out") val outOfSample: List<String>?,
)

@Serializable
data class ValidationBaseline(
    @SerialName("beaten") val beaten: Int,
    @SerialName("runs") val runs: Int,
)

/** The saved validation_figures (statistics design, sections 9 and 10a; overridden: recorded by hand). */
@Serializable
data class ValidationFigures(
    @SerialName("overridden") val overridden: Boolean = false,
    @SerialName("windows") val windows: ValidationWindows?,
    @SerialName("runs") val runs: Int?,
    @SerialName("gates") val gates: List<ValidationGate> = emptyList(),
    @SerialName("in_sample") val inSample: Map<String, Double?>?,
    @SerialName("baseline") val baseline: ValidationBaseline?,
    @SerialName("reason") val reason: String?,
)

/** A strategy's latest validation; null on the strategy when nothing is saved. */
@Serializable
data class Validation(
    @SerialName("version") val version: String?,
    @SerialName("verdict") val verdict: String,
    @SerialName("at") val at: String?,
    @SerialName("figures") val figures: ValidationFigures?,
    @SerialName("current") val current: Boolean,
)

/** GET /strategies (each item): accounts_using is a count. */
@Serializable
data class StrategySummary(
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("name") val name: String,
    @SerialName("description") val description: String,
    @SerialName("frequency") val frequency: String,
    @SerialName("backtest_status") val backtestStatus: String,
    @SerialName("paper_status") val paperStatus: String,
    @SerialName("approved_version") val approvedVersion: String?,
    @SerialName("current_version") val currentVersion: String,
    @SerialName("updated") val updated: String,
    /** False when the strategy is no longer in the code (phase 13). */
    @SerialName("active") val active: Boolean = true,
    @SerialName("settings_changed") val settingsChanged: Boolean,
    @SerialName("validation") val validation: Validation? = null,
    @SerialName("accounts_using") val accountsUsing: Int,
)

@Serializable
data class StrategyUser(
    @SerialName("account_id") val accountId: String,
    @SerialName("name") val name: String,
    @SerialName("mode") val mode: String,
    @SerialName("start_date") val startDate: String,
)

/**
 * GET /strategies/{id}, and each item of an account's `strategies`.
 * On an account, a strategy with no stored row comes back with nulls, so the texts are nullable.
 */
@Serializable
data class StrategyDetail(
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("name") val name: String?,
    @SerialName("description") val description: String?,
    @SerialName("frequency") val frequency: String?,
    @SerialName("backtest_status") val backtestStatus: String?,
    @SerialName("paper_status") val paperStatus: String?,
    @SerialName("approved_version") val approvedVersion: String?,
    @SerialName("current_version") val currentVersion: String?,
    @SerialName("updated") val updated: String?,
    /** False when the strategy is no longer in the code (phase 13). */
    @SerialName("active") val active: Boolean = true,
    @SerialName("settings_changed") val settingsChanged: Boolean,
    @SerialName("validation") val validation: Validation? = null,
    /** GET /strategies/{id} only: active and not approved for its current settings. */
    @SerialName("can_validate") val canValidate: Boolean = false,
    @SerialName("accounts_using") val accountsUsing: List<StrategyUser>,
)

@Serializable
data class LastSuccess(
    @SerialName("run_date") val runDate: String,
    @SerialName("finished") val finished: String?,
)

@Serializable
data class LatestRun(
    @SerialName("run_date") val runDate: String,
    @SerialName("status") val status: String,
    @SerialName("outcome") val outcome: String?,
)

/** GET /status. `expected_through` (phase 9e) is null without a market file. */
@Serializable
data class DataStatus(
    @SerialName("last_success") val lastSuccess: LastSuccess?,
    @SerialName("latest") val latest: LatestRun?,
    @SerialName("expected_through") val expectedThrough: String? = null,
)

/** One point of the performance curve: the account's equity and Nifty scaled to the start capital. */
@Serializable
data class CurvePoint(
    @SerialName("date") val date: String,
    @SerialName("account") val account: Double,
    @SerialName("nifty") val nifty: Double?,
)

/** GET /accounts/{id}/performance (phase 9e). */
@Serializable
data class Performance(
    @SerialName("start_capital") val startCapital: Double,
    @SerialName("value") val value: Double?,
    @SerialName("return_pct") val returnPct: Double?,
    @SerialName("nifty_return_pct") val niftyReturnPct: Double?,
    @SerialName("curve") val curve: List<CurvePoint>,
    @SerialName("drawdown_now_pct") val drawdownNowPct: Double?,
    @SerialName("drawdown_worst_pct") val drawdownWorstPct: Double?,
)

/** POST /accounts body. */
@Serializable
data class NewAccountRequest(
    @SerialName("name") val name: String,
    @SerialName("mode") val mode: String,
    @SerialName("start_capital") val startCapital: Double,
    @SerialName("risk_per_trade_pct") val riskPerTradePct: Double,
    @SerialName("max_positions") val maxPositions: Int,
    @SerialName("max_total_risk_pct") val maxTotalRiskPct: Double,
    @SerialName("max_sector_pct") val maxSectorPct: Double,
    @SerialName("strategy_id") val strategyId: String,
    @SerialName("start_date") val startDate: String? = null,
    @SerialName("costs") val costs: Costs? = null,
)

/** One job_runs row in GET /jobs and in POST /jobs/clear-stuck. */
@Serializable
data class JobRun(
    @SerialName("run_date") val runDate: String,
    @SerialName("started") val started: String?,
    @SerialName("finished") val finished: String?,
    @SerialName("retries") val retries: Int,
    @SerialName("status") val status: String,
    @SerialName("outcome") val outcome: String?,
    @SerialName("message") val message: String?,
)

/** The runner's last failure for one account. */
@Serializable
data class LastFailure(
    @SerialName("session") val session: String?,
    @SerialName("reason") val reason: String?,
    @SerialName("at") val at: String?,
)

/** One account in GET /jobs. */
@Serializable
data class JobAccount(
    @SerialName("account_id") val accountId: String,
    @SerialName("name") val name: String,
    @SerialName("processed_through") val processedThrough: String?,
    @SerialName("behind") val behind: Boolean,
    @SerialName("last_failure") val lastFailure: LastFailure? = null,
)

/** GET /jobs. */
@Serializable
data class Jobs(
    @SerialName("running") val running: Boolean,
    @SerialName("stuck") val stuck: Boolean,
    @SerialName("loaded_through") val loadedThrough: String?,
    /** The date of the latest complete surveillance snapshot, or null. */
    @SerialName("surveillance_through") val surveillanceThrough: String? = null,
    @SerialName("runs") val runs: List<JobRun>,
    @SerialName("accounts") val accounts: List<JobAccount>,
)

/** POST /jobs/run and POST /accounts/{id}/catch-up: 202 {"started": true}. */
@Serializable
data class Started(
    @SerialName("started") val started: Boolean,
)

/** An account's trading costs (the config's eight [costs] keys): GET /cost-defaults, in an account, and in POST /accounts. */
@Serializable
data class Costs(
    @SerialName("stt_buy_pct") val sttBuyPct: Double,
    @SerialName("stt_sell_pct") val sttSellPct: Double,
    @SerialName("stamp_duty_buy_pct") val stampDutyBuyPct: Double,
    @SerialName("exchange_txn_pct") val exchangeTxnPct: Double,
    @SerialName("sebi_fee_pct") val sebiFeePct: Double,
    @SerialName("gst_pct") val gstPct: Double,
    @SerialName("dp_charge_per_sell_inr") val dpChargePerSellInr: Double,
    @SerialName("brokerage_per_order_inr") val brokeragePerOrderInr: Double,
)

/** The signed-in user: GET /me, and in the sign-in answers. role is owner or user. */
@Serializable
data class User(
    @SerialName("user_id") val userId: Int,
    @SerialName("username") val username: String,
    @SerialName("display_name") val displayName: String,
    @SerialName("role") val role: String,
    @SerialName("created") val created: String? = null,
) {
    val isOwner: Boolean get() = role == "owner"
}

/** POST /register (with the recovery code, shown once) and POST /login (no code). */
@Serializable
data class SignedIn(
    @SerialName("user") val user: User,
    @SerialName("token") val token: String,
    @SerialName("recovery_code") val recoveryCode: String? = null,
)

/** POST /reset-password: the user and a new recovery code (the used one no longer works). */
@Serializable
data class PasswordReset(
    @SerialName("user") val user: User,
    @SerialName("recovery_code") val recoveryCode: String,
)

/** POST /users/{username}/reset (owner only): the new password and recovery code, shown once. */
@Serializable
data class UserReset(
    @SerialName("username") val username: String,
    @SerialName("password") val password: String,
    @SerialName("recovery_code") val recoveryCode: String,
)

/** POST /logout. */
@Serializable
data class LoggedOut(
    @SerialName("logged_out") val loggedOut: Boolean,
)

/** POST /register body. */
@Serializable
data class RegisterRequest(
    @SerialName("username") val username: String,
    @SerialName("display_name") val displayName: String,
    @SerialName("password") val password: String,
)

/** POST /login body. */
@Serializable
data class LoginRequest(
    @SerialName("username") val username: String,
    @SerialName("password") val password: String,
)

/** POST /change-password body. */
@Serializable
data class ChangePasswordRequest(
    @SerialName("old_password") val oldPassword: String,
    @SerialName("new_password") val newPassword: String,
)

/** POST /reset-password body. */
@Serializable
data class ResetPasswordRequest(
    @SerialName("username") val username: String,
    @SerialName("recovery_code") val recoveryCode: String,
    @SerialName("new_password") val newPassword: String,
)

/**
 * A validation run's progress file (phase 13): step is "Starting", "In-sample backtest",
 * "Out-of-sample backtest", "Random run k of N", "Checking the gates", "Finished" or "Failed: <reason>";
 * done and total count the run's parts; outcome is null while it runs, then Passed, Not passed or Failed.
 */
@Serializable
data class ValidationProgress(
    @SerialName("strategy_id") val strategyId: String?,
    @SerialName("started") val started: String?,
    @SerialName("step") val step: String?,
    @SerialName("done") val done: Int?,
    @SerialName("total") val total: Int?,
    @SerialName("finished") val finished: Boolean?,
    @SerialName("outcome") val outcome: String?,
)

/** GET /strategies/{id}/validation (owner only): whether a validation runs, and this strategy's progress. */
@Serializable
data class ValidationStatus(
    @SerialName("running") val running: Boolean,
    @SerialName("progress") val progress: ValidationProgress?,
)

/** POST /strategies/{id}/status body (owner only): either status, or both. */
@Serializable
data class StatusRequest(
    @SerialName("backtest") val backtest: String? = null,
    @SerialName("paper") val paper: String? = null,
)

/** Every error the backend sends: {"code", "message"}. */
@Serializable
data class ApiErrorBody(
    @SerialName("code") val code: String,
    @SerialName("message") val message: String,
)
