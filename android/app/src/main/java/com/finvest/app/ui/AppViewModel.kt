package com.finvest.app.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.finvest.app.data.AppData
import com.finvest.app.data.Repository
import com.finvest.app.net.Account
import com.finvest.app.net.ApiClient
import com.finvest.app.net.ConnectionSettings
import com.finvest.app.net.JobRun
import com.finvest.app.net.Jobs
import com.finvest.app.net.NewAccountRequest
import com.finvest.app.net.PhoneSettings
import com.finvest.app.net.Position
import com.finvest.app.net.Started
import com.finvest.app.net.StrategyDetail
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** Holds the phone settings and the repository for every screen. */
class AppViewModel(app: Application) : AndroidViewModel(app) {
    private val settingsStore = ConnectionSettings(app)
    private val repository = Repository { id -> settingsStore.saveAccount(id) }

    private val _settings = MutableStateFlow<PhoneSettings?>(null)
    /** Null until the stored settings have been read. */
    val settings: StateFlow<PhoneSettings?> = _settings.asStateFlow()

    val data: StateFlow<AppData> = repository.data

    private var connectedTo: Pair<String, String>? = null

    init {
        viewModelScope.launch {
            settingsStore.settings.collect { s ->
                _settings.value = s
                val target = s.address to s.key
                if (target != connectedTo) {
                    connectedTo = target
                    repository.connect(ApiClient.create(s.address, s.key), s.currentAccountId)
                    if (s.address.isNotBlank()) repository.refresh()
                } else {
                    repository.rememberAccount(s.currentAccountId)
                }
            }
        }
    }

    fun refresh() {
        viewModelScope.launch { repository.refresh() }
    }

    fun switchAccount(accountId: String) {
        viewModelScope.launch { repository.switchAccount(accountId) }
    }

    fun setDark(dark: Boolean) {
        viewModelScope.launch { settingsStore.saveTheme(dark) }
    }

    /** Saves the address and key; returns a plain message when the address cannot be used. */
    fun saveServer(address: String, key: String): String? {
        if (ApiClient.baseUrl(address) == null) return "Type the address as host and port, for example name:8000."
        viewModelScope.launch { settingsStore.saveServer(address, key) }
        return null
    }

    suspend fun accountPage(accountId: String): Result<Pair<Account, List<Position>>> = repository.accountPage(accountId)

    suspend fun strategy(strategyId: String): Result<StrategyDetail> = repository.strategy(strategyId)

    suspend fun createAccount(body: NewAccountRequest): Result<Account> = repository.createAccount(body)

    suspend fun deleteAccount(accountId: String): Result<String> = repository.deleteAccount(accountId)

    suspend fun jobs(): Result<Jobs> = repository.jobs()

    suspend fun runPass(): Result<Started> = repository.runPass()

    suspend fun clearStuck(): Result<List<JobRun>> = repository.clearStuck()

    suspend fun catchUp(accountId: String): Result<Started> = repository.catchUp(accountId)
}
