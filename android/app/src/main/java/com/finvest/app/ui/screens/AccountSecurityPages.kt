package com.finvest.app.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.finvest.app.net.ApiClient
import com.finvest.app.net.UserReset
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.SignInRules
import kotlinx.coroutines.launch

/** Change password: the current one, then the new one twice. The user's other sessions end. */
@Composable
fun ChangePasswordPage(vm: AppViewModel, onBack: () -> Unit) {
    val c = FTheme.colors
    val scope = rememberCoroutineScope()
    var old by rememberSaveable { mutableStateOf("") }
    var new by rememberSaveable { mutableStateOf("") }
    var again by rememberSaveable { mutableStateOf("") }
    var busy by rememberSaveable { mutableStateOf(false) }
    var problem by rememberSaveable { mutableStateOf<String?>(null) }
    var done by rememberSaveable { mutableStateOf(false) }

    fun save() {
        val check = SignInRules.newPasswordProblem(new, again)
        if (check != null) {
            problem = check
            return
        }
        busy = true
        problem = null
        scope.launch {
            vm.changePassword(old, new)
                .onSuccess { done = true; old = ""; new = ""; again = "" }
                .onFailure { problem = ApiClient.failureOf(it).message }
            busy = false
        }
    }

    PageFrame(
        "Change password",
        onBack = onBack,
        footer = {
            PrimaryButton(
                if (busy) "Saving…" else "Change password",
                ::save,
                enabled = !busy && old.isNotEmpty() && new.isNotEmpty() && again.isNotEmpty(),
            )
        },
    ) {
        LabeledField("Current password", old, { old = it; problem = null; done = false }, keyboard = KeyboardType.Password, secret = true)
        LabeledField("New password", new, { new = it; problem = null; done = false }, keyboard = KeyboardType.Password, secret = true)
        LabeledField("New password again", again, { again = it; problem = null; done = false }, keyboard = KeyboardType.Password, secret = true)
        Text(
            "At least ${SignInRules.MIN_PASSWORD} characters. Other phones signed in as you are signed out.",
            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
        )
        if (done) StatusBanner("Changed.", "Your password is changed.", c.gain, Modifier.fillMaxWidth())
        problem?.let { StatusBanner("Not changed.", it, c.loss, Modifier.fillMaxWidth()) }
    }
}

/**
 * Users (owner only): Reset a user. Enter a username; the new password and recovery code are shown once,
 * for the owner to pass on.
 */
@Composable
fun UsersPage(vm: AppViewModel, onBack: () -> Unit) {
    val c = FTheme.colors
    val scope = rememberCoroutineScope()
    var username by rememberSaveable { mutableStateOf("") }
    var busy by rememberSaveable { mutableStateOf(false) }
    var problem by rememberSaveable { mutableStateOf<String?>(null) }
    // Kept only while the page is open, never saved.
    var result by remember { mutableStateOf<UserReset?>(null) }

    fun reset() {
        busy = true
        problem = null
        result = null
        scope.launch {
            vm.resetUser(username)
                .onSuccess { result = it; username = "" }
                .onFailure { problem = ApiClient.failureOf(it).message }
            busy = false
        }
    }

    PageFrame(
        "Users",
        onBack = onBack,
        footer = {
            PrimaryButton(if (busy) "Resetting…" else "Reset this user", ::reset, enabled = !busy && username.isNotBlank())
        },
    ) {
        Text("Reset a user", style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.2f), color = c.text)
        Text(
            "The user gets a new password and a new recovery code, and is signed out everywhere. Both are shown once, for you to pass on.",
            style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted,
        )
        LabeledField("Username", username, { username = it; problem = null }, keyboard = KeyboardType.Ascii)
        problem?.let { StatusBanner("Not reset.", it, c.loss, Modifier.fillMaxWidth()) }
        result?.let { r -> ResetResult(r) }
    }
}

@Composable
private fun ResetResult(r: UserReset) {
    val c = FTheme.colors
    val context = LocalContext.current
    StatusBanner("Reset.", "${r.username} has a new password and recovery code. They are shown only now.", c.gain, Modifier.fillMaxWidth())
    FCard(Modifier.fillMaxWidth()) {
        Column {
            Text("New password", style = FType.label, color = c.muted)
            Text(r.password, style = FType.value.copy(fontSize = FType.value.fontSize * 1.3f), color = c.text, modifier = Modifier.padding(top = 4.dp))
            Text("Recovery code", style = FType.label, color = c.muted, modifier = Modifier.padding(top = 14.dp))
            Text(SignInRules.grouped(r.recoveryCode), style = FType.value.copy(fontSize = FType.value.fontSize * 1.3f), color = c.text, modifier = Modifier.padding(top = 4.dp))
        }
    }
    SecondaryButton("Copy both", {
        copySecret(context, "New sign-in", "Username ${r.username}\nPassword ${r.password}\nRecovery code ${r.recoveryCode}")
    }, Modifier.fillMaxWidth())
}
