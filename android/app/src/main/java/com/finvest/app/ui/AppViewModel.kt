package com.finvest.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.finvest.app.data.AppData
import com.finvest.app.data.Repository
import com.finvest.app.net.Account
import com.finvest.app.net.ApiClient
import com.finvest.app.net.ConnectionSettings
import com.finvest.app.net.FinvestApi
import com.finvest.app.net.JobRun
import com.finvest.app.net.Jobs
import com.finvest.app.net.LoginRequest
import com.finvest.app.net.NewAccountRequest
import com.finvest.app.net.PasswordReset
import com.finvest.app.net.PhoneSettings
import com.finvest.app.net.Position
import com.finvest.app.net.RegisterRequest
import com.finvest.app.net.ResetPasswordRequest
import com.finvest.app.net.SetupName
import com.finvest.app.net.SetupRequest
import com.finvest.app.net.SetupState
import com.finvest.app.net.SignedIn
import com.finvest.app.net.Started
import com.finvest.app.net.StrategyDetail
import com.finvest.app.net.StrategySummary
import com.finvest.app.net.User
import com.finvest.app.net.UserReset
import com.finvest.app.net.ValidationAccount
import com.finvest.app.net.ValidationStatus
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** Holds the phone settings, the signed-in user and the repository for every screen. */
class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val settingsStore = ConnectionSettings(app)
    private val repository = Repository { id -> settingsStore.saveAccount(id) }

    private val _settings = MutableStateFlow<PhoneSettings?>(null)
    /** Null until the stored settings have been read. */
    val settings: StateFlow<PhoneSettings?> = _settings.asStateFlow()

    private val _me = MutableStateFlow<User?>(null)
    /** The signed-in user from GET /me; null until it has loaded (owner-only parts stay hidden meanwhile). */
    val me: StateFlow<User?> = _me.asStateFlow()

    val data: StateFlow<AppData> = repository.data

    private var connectedTo: Pair<String, String?>? = null

    @Volatile
    private var token: String? = null

    init {
        viewModelScope.launch {
            settingsStore.settings.collect { s ->
                _settings.value = s
                val target = s.address to s.token
                if (target != connectedTo) {
                    connectedTo = target
                    token = s.token
                    _me.value = null
                    val api = if (s.token == null) null else ApiClient.create(s.address, { token }, ::sessionEnded)
                    repository.connect(api, s.currentAccountId)
                    if (s.address.isNotBlank() && s.token != null) {
                        loadMe()
                        repository.refresh()
                    }
                } else {
                    repository.rememberAccount(s.currentAccountId)
                }
            }
        }
    }

    /** The server answered 401 to a signed-in request: forget the token, which returns to the sign-in screen. */
    private fun sessionEnded() {
        viewModelScope.launch { settingsStore.saveToken(null) }
    }

    private suspend fun loadMe() {
        repository.me().onSuccess { _me.value = it }
    }

    fun refresh() {
        viewModelScope.launch {
            if (_me.value == null) loadMe()
            repository.refresh()
        }
    }

    fun switchAccount(accountId: String) {
        viewModelScope.launch { repository.switchAccount(accountId) }
    }

    fun setDark(dark: Boolean) {
        viewModelScope.launch { settingsStore.saveTheme(dark) }
    }

    /** Saves the address; returns a plain message when it cannot be used. */
    fun saveServer(address: String): String? {
        if (ApiClient.baseUrl(address) == null) return "Type the address as host and port, for example name:8000."
        viewModelScope.launch { settingsStore.saveServer(address) }
        return null
    }

    // Sign-in. These use the server address without a token.

    private suspend fun <T> open(block: suspend (FinvestApi) -> T): Result<T> {
        val api = ApiClient.create(_settings.value?.address.orEmpty())
            ?: return Result.failure(IllegalStateException("No server address is set"))
        return try {
            Result.success(block(api))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Result.failure(e)
        }
    }

    /** POST /login; on success the token is kept and the app opens. */
    suspend fun login(username: String, password: String): Result<SignedIn> =
        open { it.login(LoginRequest(username.trim(), password)) }.onSuccess { settingsStore.saveToken(it.token) }

    /** POST /register. The token is kept only by [enter], after the recovery code has been shown. */
    suspend fun register(username: String, displayName: String, password: String): Result<SignedIn> =
        open { it.register(RegisterRequest(username.trim(), displayName.trim(), password)) }

    /** POST /reset-password: a new recovery code to show; then the user logs in. */
    suspend fun resetPassword(username: String, code: String, password: String): Result<PasswordReset> =
        open { it.resetPassword(ResetPasswordRequest(username.trim(), code.trim(), password)) }

    /** Keep a token after the recovery code has been seen: the app opens. */
    fun enter(token: String) {
        viewModelScope.launch { settingsStore.saveToken(token) }
    }

    /** POST /logout (best effort), then forget the token on the phone. */
    fun logout() {
        viewModelScope.launch {
            repository.logout()
            settingsStore.saveToken(null)
        }
    }

    suspend fun changePassword(old: String, new: String): Result<User> = repository.changePassword(old, new)

    suspend fun resetUser(username: String): Result<UserReset> = repository.resetUser(username.trim())

    suspend fun costDefaults(market: String): Result<Map<String, Double>> = repository.costDefaults(market)

    suspend fun accountPage(accountId: String): Result<Pair<Account, List<Position>>> = repository.accountPage(accountId)

    suspend fun strategy(strategyId: String, market: String): Result<StrategyDetail> = repository.strategy(strategyId, market)

    suspend fun createAccount(body: NewAccountRequest): Result<Account> = repository.createAccount(body)

    suspend fun deleteAccount(accountId: String): Result<String> = repository.deleteAccount(accountId)

    suspend fun setupMarkets(): Result<List<SetupName>> = repository.setupMarkets()

    suspend fun marketSetup(market: String): Result<SetupState> = repository.marketSetup(market)

    suspend fun startMarketSetup(market: String, body: SetupRequest): Result<Started> =
        repository.startMarketSetup(market, body)

    suspend fun jobs(market: String): Result<Jobs> = repository.jobs(market)

    suspend fun runPass(market: String): Result<Started> = repository.runPass(market)

    suspend fun clearStuck(market: String): Result<List<JobRun>> = repository.clearStuck(market)

    suspend fun catchUp(accountId: String): Result<Started> = repository.catchUp(accountId)

    suspend fun refreshStrategies(market: String): Result<List<StrategySummary>> = repository.refreshStrategies(market)

    suspend fun validate(strategyId: String, market: String, account: ValidationAccount): Result<Started> =
        repository.validate(strategyId, market, account)

    suspend fun validation(strategyId: String, market: String): Result<ValidationStatus> =
        repository.validation(strategyId, market)

    suspend fun setStatus(strategyId: String, market: String, backtest: String? = null, paper: String? = null): Result<StrategyDetail> =
        repository.setStatus(strategyId, backtest, paper, market)
}
