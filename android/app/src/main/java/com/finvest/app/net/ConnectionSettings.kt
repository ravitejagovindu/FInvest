package com.finvest.app.net

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.store: DataStore<Preferences> by preferencesDataStore(name = "finvest_settings")

/** What the phone keeps: the server address, the optional key, the theme and the current account. */
data class PhoneSettings(
    val address: String,
    val key: String,
    val dark: Boolean,
    val currentAccountId: String?,
)

class ConnectionSettings(context: Context) {
    private val store = context.applicationContext.store

    val settings: Flow<PhoneSettings> = store.data.map { p ->
        PhoneSettings(
            address = p[ADDRESS].orEmpty(),
            key = p[KEY].orEmpty(),
            dark = p[THEME] != "light",
            currentAccountId = p[ACCOUNT],
        )
    }

    suspend fun saveServer(address: String, key: String) {
        store.edit {
            it[ADDRESS] = address.trim()
            it[KEY] = key.trim()
        }
    }

    suspend fun saveTheme(dark: Boolean) {
        store.edit { it[THEME] = if (dark) "dark" else "light" }
    }

    suspend fun saveAccount(accountId: String?) {
        store.edit {
            if (accountId == null) it.remove(ACCOUNT) else it[ACCOUNT] = accountId
        }
    }

    private companion object {
        val ADDRESS = stringPreferencesKey("server_address")
        val KEY = stringPreferencesKey("api_key")
        val THEME = stringPreferencesKey("theme")
        val ACCOUNT = stringPreferencesKey("current_account")
    }
}
