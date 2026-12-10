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

/**
 * What the phone keeps: the server address, the theme, the current account, and the sign-in token,
 * stored encrypted ([TokenCipher]); `token` here is already decrypted, or null when signed out.
 */
data class PhoneSettings(
    val address: String,
    val dark: Boolean,
    val currentAccountId: String?,
    val token: String?,
)

class ConnectionSettings(context: Context) {
    private val store = context.applicationContext.store

    val settings: Flow<PhoneSettings> = store.data.map { p ->
        PhoneSettings(
            address = p[ADDRESS].orEmpty(),
            dark = p[THEME] != "light",
            currentAccountId = p[ACCOUNT],
            token = p[TOKEN]?.let(TokenCipher::decrypt),
        )
    }

    suspend fun saveServer(address: String) {
        store.edit {
            it[ADDRESS] = address.trim()
            it.remove(OLD_KEY) // the key of phase 9c is no longer used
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

    /** Keep the token (encrypted); null signs out on this phone and forgets the current account. */
    suspend fun saveToken(token: String?) {
        val sealed = token?.let(TokenCipher::encrypt)
        store.edit {
            if (sealed == null) {
                it.remove(TOKEN)
                it.remove(ACCOUNT)
            } else {
                it[TOKEN] = sealed
            }
        }
    }

    private companion object {
        val ADDRESS = stringPreferencesKey("server_address")
        val OLD_KEY = stringPreferencesKey("api_key")
        val THEME = stringPreferencesKey("theme")
        val ACCOUNT = stringPreferencesKey("current_account")
        val TOKEN = stringPreferencesKey("session_token")
    }
}
