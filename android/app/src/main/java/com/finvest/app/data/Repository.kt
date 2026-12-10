package com.finvest.app.data

import com.finvest.app.net.Account
import com.finvest.app.net.ApiClient
import com.finvest.app.net.ChangePasswordRequest
import com.finvest.app.net.ClosedTrade
import com.finvest.app.net.Costs
import com.finvest.app.net.DailyValue
import com.finvest.app.net.DataStatus
import com.finvest.app.net.FinvestApi
import com.finvest.app.net.JobRun
import com.finvest.app.net.Jobs
import com.finvest.app.net.LoggedOut
import com.finvest.app.net.NewAccountRequest
import com.finvest.app.net.Performance
import com.finvest.app.net.Position
import com.finvest.app.net.Started
import com.finvest.app.net.StatusRequest
import com.finvest.app.net.StrategyDetail
import com.finvest.app.net.StrategySummary
import com.finvest.app.net.Suggestion
import com.finvest.app.net.User
import com.finvest.app.net.UserReset
import com.finvest.app.net.ValidationStatus
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

/** Everything the screens show for the current account, plus the lists Profile needs. */
data class AppData(
    val accounts: List<Account> = emptyList(),
    val strategies: List<StrategySummary> = emptyList(),
    val status: DataStatus? = null,
    val currentId: String? = null,
    val account: Account? = null,
    val values: List<DailyValue> = emptyList(),
    val positions: List<Position> = emptyList(),
    val trades: List<ClosedTrade> = emptyList(),
    val suggestions: List<Suggestion> = emptyList(),
    val performance: Performance? = null,
    val loading: Boolean = false,
    val loaded: Boolean = false,
    val failure: ApiClient.Failure? = null,
) {
    fun strategyName(strategyId: String): String =
        strategies.firstOrNull { it.strategyId == strategyId }?.name
            ?: account?.strategies?.firstOrNull { it.strategyId == strategyId }?.name
            ?: strategyId
}

/** The one repository: loads and holds the current account's data, and sends the two commands. */
class Repository(private val saveCurrent: suspend (String?) -> Unit) {
    private val _data = MutableStateFlow(AppData())
    val data: StateFlow<AppData> = _data.asStateFlow()

    private val mutex = Mutex()
    private var api: FinvestApi? = null
    private var preferredId: String? = null

    /** A new server address or sign-in: forget the old data. */
    fun connect(newApi: FinvestApi?, storedAccountId: String?) {
        api = newApi
        preferredId = storedAccountId
        _data.value = AppData()
    }

    fun rememberAccount(storedAccountId: String?) {
        preferredId = storedAccountId
    }

    /** Reload everything for the current account. */
    suspend fun refresh() {
        val api = api ?: return
        mutex.withLock {
            _data.update { it.copy(loading = true) }
            try {
                val loaded = coroutineScope {
                    val accounts = async { api.accounts() }
                    val strategies = async { api.strategies() }
                    val status = async { api.status() }
                    val list = accounts.await()
                    val currentId = list.firstOrNull { it.accountId == preferredId }?.accountId
                        ?: list.firstOrNull()?.accountId
                    if (currentId == null) {
                        AppData(
                            accounts = list,
                            strategies = strategies.await(),
                            status = status.await(),
                            loaded = true,
                        )
                    } else {
                        val account = async { api.account(currentId) }
                        val values = async { api.values(currentId) }
                        val positions = async { api.positions(currentId) }
                        val trades = async { api.trades(currentId) }
                        val suggestions = async { api.suggestions(currentId) }
                        // Performance only adds to the Dashboard: when it fails, the rest still shows.
                        val performance = async { optional { api.performance(currentId) } }
                        AppData(
                            accounts = list,
                            strategies = strategies.await(),
                            status = status.await(),
                            currentId = currentId,
                            account = account.await(),
                            values = values.await(),
                            positions = positions.await(),
                            trades = trades.await(),
                            suggestions = suggestions.await(),
                            performance = performance.await(),
                            loaded = true,
                        )
                    }
                }
                if (loaded.currentId != preferredId) {
                    preferredId = loaded.currentId
                    saveCurrent(loaded.currentId)
                }
                _data.value = loaded
            } catch (e: CancellationException) {
                _data.update { it.copy(loading = false) }
                throw e
            } catch (e: Exception) {
                _data.update { it.copy(loading = false, failure = ApiClient.failureOf(e)) }
            }
        }
    }

    suspend fun switchAccount(accountId: String) {
        preferredId = accountId
        saveCurrent(accountId)
        _data.update { it.copy(currentId = accountId) }
        refresh()
    }

    /** One account and its positions, for the account page (any account, not only the current one). */
    suspend fun accountPage(accountId: String): Result<Pair<Account, List<Position>>> = call { api ->
        coroutineScope {
            val account = async { api.account(accountId) }
            val positions = async { api.positions(accountId) }
            account.await() to positions.await()
        }
    }

    suspend fun strategy(strategyId: String): Result<StrategyDetail> = call { it.strategy(strategyId) }

    /** POST /strategies/refresh: the server registers the strategies; the list is kept for every screen. */
    suspend fun refreshStrategies(): Result<List<StrategySummary>> {
        val result = call { it.refreshStrategies() }
        result.onSuccess { list -> _data.update { it.copy(strategies = list) } }
        return result
    }

    /** POST /strategies/{id}/validate (owner only): starts a backtest and validation. */
    suspend fun validate(strategyId: String): Result<Started> = call { it.validate(strategyId) }

    /** GET /strategies/{id}/validation (owner only). */
    suspend fun validation(strategyId: String): Result<ValidationStatus> = call { it.validation(strategyId) }

    /** POST /strategies/{id}/status (owner only); afterwards the lists reload. */
    suspend fun setStatus(strategyId: String, backtest: String?, paper: String?): Result<StrategyDetail> {
        val result = call { it.setStatus(strategyId, StatusRequest(backtest, paper)) }
        result.onSuccess { refresh() }
        return result
    }

    /** POST /accounts; on success the new account becomes the current one. */
    suspend fun createAccount(body: NewAccountRequest): Result<Account> {
        val result = call { it.createAccount(body) }
        result.onSuccess { switchAccount(it.accountId) }
        return result
    }

    /** DELETE /accounts/{id}; afterwards the app switches to the first remaining account. */
    suspend fun deleteAccount(accountId: String): Result<String> {
        val result = call { it.deleteAccount(accountId) }
        result.onSuccess {
            preferredId = null
            saveCurrent(null)
            refresh()
        }
        return result
    }

    /** GET /jobs: the daily job, its recent runs and each account's progress. */
    suspend fun jobs(): Result<Jobs> = call { it.jobs() }

    /** POST /jobs/run: starts a pass on the server. */
    suspend fun runPass(): Result<Started> = call { it.runPass() }

    /** POST /jobs/clear-stuck: the rows it changed. */
    suspend fun clearStuck(): Result<List<JobRun>> = call { it.clearStuck() }

    /** POST /accounts/{id}/catch-up: starts a catch-up pass for one account. */
    suspend fun catchUp(accountId: String): Result<Started> = call { it.catchUp(accountId) }

    /** GET /me: the signed-in user. */
    suspend fun me(): Result<User> = call { it.me() }

    /** GET /cost-defaults: the costs a new account starts with. */
    suspend fun costDefaults(): Result<Costs> = call { it.costDefaults() }

    /** POST /change-password: the user's other sessions end. */
    suspend fun changePassword(old: String, new: String): Result<User> =
        call { it.changePassword(ChangePasswordRequest(old, new)) }

    /** POST /logout: ends this phone's session on the server. */
    suspend fun logout(): Result<LoggedOut> = call { it.logout() }

    /** POST /users/{username}/reset (owner only). */
    suspend fun resetUser(username: String): Result<UserReset> = call { it.resetUser(username) }

    /** The block's result, or null when it fails (a cancellation still cancels). */
    private suspend fun <T> optional(block: suspend () -> T): T? = try {
        block()
    } catch (e: CancellationException) {
        throw e
    } catch (_: Exception) {
        null
    }

    private suspend fun <T> call(block: suspend (FinvestApi) -> T): Result<T> {
        val api = api ?: return Result.failure(IllegalStateException("No server address is set"))
        return try {
            Result.success(block(api))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Result.failure(e)
        }
    }
}
