package com.finvest.app.ui.screens

import android.content.ClipData
import android.content.ClipDescription
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.PersistableBundle
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.finvest.app.net.ApiClient
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.AccentBrush
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.FoilText
import com.finvest.app.ui.components.GlowBackground
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.rise
import com.finvest.app.ui.components.rounded
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.SignInRules
import kotlinx.coroutines.launch

private enum class SignInMode { LOGIN, REGISTER, FORGOT }

/**
 * Signed out: Log in, Register, Forgot password. After register or a reset, the recovery code is shown once
 * on its own screen ([RecoveryCodeScreen]); a new account then opens, a reset returns to Log in.
 */
@Composable
fun SignInScreen(vm: AppViewModel, address: String, onServer: () -> Unit) {
    val c = FTheme.colors
    val scope = rememberCoroutineScope()
    var mode by rememberSaveable { mutableStateOf(SignInMode.LOGIN) }
    var username by rememberSaveable { mutableStateOf("") }
    var displayName by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var again by rememberSaveable { mutableStateOf("") }
    var code by rememberSaveable { mutableStateOf("") }
    var busy by rememberSaveable { mutableStateOf(false) }
    var problem by rememberSaveable { mutableStateOf<String?>(null) }
    var notice by rememberSaveable { mutableStateOf<String?>(null) }
    // The recovery code to show once, and the token to keep after it (null after a reset).
    var shownCode by rememberSaveable { mutableStateOf<String?>(null) }
    var pendingToken by rememberSaveable { mutableStateOf<String?>(null) }

    shownCode?.let { recovery ->
        RecoveryCodeScreen(
            title = "Your recovery code",
            code = recovery,
            onSaved = {
                val token = pendingToken
                shownCode = null
                pendingToken = null
                if (token != null) {
                    vm.enter(token)
                } else {
                    mode = SignInMode.LOGIN
                    password = ""
                    again = ""
                    code = ""
                    notice = "Your password is changed. Log in with the new one."
                }
            },
        )
        return
    }

    fun go(to: SignInMode) {
        mode = to
        problem = null
        notice = null
        password = ""
        again = ""
        code = ""
    }
    BackHandler(enabled = mode != SignInMode.LOGIN) { go(SignInMode.LOGIN) }

    val check: String? = when (mode) {
        SignInMode.LOGIN -> null
        SignInMode.REGISTER -> SignInRules.registerProblem(username, displayName, password, again)
        SignInMode.FORGOT -> SignInRules.newPasswordProblem(password, again)
    }
    val ready = !busy && username.isNotBlank() && password.isNotEmpty() && when (mode) {
        SignInMode.LOGIN -> true
        SignInMode.REGISTER -> displayName.isNotBlank() && again.isNotEmpty()
        SignInMode.FORGOT -> code.isNotBlank() && again.isNotEmpty()
    }

    fun submit() {
        if (check != null) {
            problem = check
            return
        }
        busy = true
        problem = null
        notice = null
        scope.launch {
            when (mode) {
                SignInMode.LOGIN -> vm.login(username, password)
                    .onFailure { problem = ApiClient.failureOf(it).message }
                SignInMode.REGISTER -> vm.register(username, displayName, password)
                    .onSuccess {
                        pendingToken = it.token
                        shownCode = it.recoveryCode
                        if (it.recoveryCode == null) vm.enter(it.token)
                    }
                    .onFailure { problem = ApiClient.failureOf(it).message }
                SignInMode.FORGOT -> vm.resetPassword(username, code, password)
                    .onSuccess {
                        pendingToken = null
                        shownCode = it.recoveryCode
                    }
                    .onFailure { problem = ApiClient.failureOf(it).message }
            }
            busy = false
        }
    }

    GlowBackground {
        Column(
            Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 28.dp, vertical = 36.dp),
            verticalArrangement = Arrangement.spacedBy(34.dp, Alignment.CenterVertically),
        ) {
            Column(Modifier.rise(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Box(Modifier.size(68.dp).clip(rounded(22.dp)).background(AccentBrush), contentAlignment = Alignment.Center) {
                    FIcon(FIcons.MARK, c.accentInk, 34.dp, stroke = 2.6f)
                }
                FoilText("FInvest", FType.heroNumber, Modifier.padding(top = 6.dp))
                Text(
                    when (mode) {
                        SignInMode.LOGIN -> "Rules-first investing for NSE stocks."
                        SignInMode.REGISTER -> "Create your sign-in."
                        SignInMode.FORGOT -> "Reset your password with your recovery code."
                    },
                    style = FType.body, color = c.muted,
                )
            }
            Column(Modifier.rise(120), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                LabeledField("Username", username, { username = it; problem = null }, keyboard = KeyboardType.Ascii)
                when (mode) {
                    SignInMode.LOGIN -> {
                        LabeledField("Password", password, { password = it; problem = null }, keyboard = KeyboardType.Password, secret = true)
                    }
                    SignInMode.REGISTER -> {
                        LabeledField("Name", displayName, { displayName = it; problem = null })
                        LabeledField("Password", password, { password = it; problem = null }, keyboard = KeyboardType.Password, secret = true)
                        LabeledField("Password again", again, { again = it; problem = null }, keyboard = KeyboardType.Password, secret = true)
                        Text("At least ${SignInRules.MIN_PASSWORD} characters.", style = FType.label, color = c.muted)
                    }
                    SignInMode.FORGOT -> {
                        LabeledField("Recovery code", code, { code = it; problem = null }, keyboard = KeyboardType.Ascii)
                        LabeledField("New password", password, { password = it; problem = null }, keyboard = KeyboardType.Password, secret = true)
                        LabeledField("New password again", again, { again = it; problem = null }, keyboard = KeyboardType.Password, secret = true)
                    }
                }
                notice?.let { StatusBanner("Done.", it, c.gain) }
                problem?.let { StatusBanner("Not signed in.", it, c.loss) }
                PrimaryButton(
                    when (mode) {
                        SignInMode.LOGIN -> if (busy) "Logging in…" else "Log in"
                        SignInMode.REGISTER -> if (busy) "Registering…" else "Register"
                        SignInMode.FORGOT -> if (busy) "Resetting…" else "Reset password"
                    },
                    ::submit,
                    Modifier.padding(top = 8.dp),
                    enabled = ready,
                )
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    when (mode) {
                        SignInMode.LOGIN -> {
                            TextLink("Register") { go(SignInMode.REGISTER) }
                            TextLink("Forgot password") { go(SignInMode.FORGOT) }
                        }
                        else -> TextLink("Back to Log in") { go(SignInMode.LOGIN) }
                    }
                }
                Text(
                    "Server $address",
                    style = FType.label, color = c.muted, textAlign = TextAlign.Center,
                    modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
                )
                TextLink("Change server", Modifier.align(Alignment.CenterHorizontally), onServer)
            }
        }
    }
}

/** A plain text button with a 40px touch target. */
@Composable
private fun TextLink(text: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val c = FTheme.colors
    Box(
        modifier
            .defaultMinSize(minHeight = 40.dp)
            .clip(rounded(12.dp))
            .clickable(role = Role.Button, onClick = onClick)
            .padding(horizontal = 6.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = FType.body.copy(fontWeight = FontWeight.Bold), color = c.accent)
    }
}

/** A recovery code shown once, after register or reset: the code, a copy button, and "I have saved it". */
@Composable
fun RecoveryCodeScreen(title: String, code: String, onSaved: () -> Unit) {
    val c = FTheme.colors
    val context = LocalContext.current
    var copied by rememberSaveable { mutableStateOf(false) }
    BackHandler { /* the code is shown once: leave with "I have saved it" */ }
    GlowBackground {
        Column(
            Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 28.dp, vertical = 36.dp),
            verticalArrangement = Arrangement.spacedBy(22.dp, Alignment.CenterVertically),
        ) {
            Text(title, style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.375f), color = c.text)
            Text(
                "You need it to reset your password if you forget it. It is shown only this once, so keep it somewhere safe.",
                style = FType.body, color = c.muted,
            )
            FCard(Modifier.fillMaxWidth()) {
                Text("Recovery code", style = FType.label, color = c.muted)
                Text(
                    SignInRules.grouped(code),
                    style = FType.value.copy(fontSize = FType.value.fontSize * 1.5f),
                    color = c.text,
                    modifier = Modifier.padding(top = 6.dp),
                )
            }
            SecondaryButton(if (copied) "Copied" else "Copy", { copySecret(context, "Recovery code", code); copied = true })
            PrimaryButton("I have saved it", onSaved)
        }
    }
}

/** Copy a secret to the clipboard, marked sensitive where the phone supports it. */
fun copySecret(context: Context, label: String, text: String) {
    val clipboard = context.getSystemService(ClipboardManager::class.java) ?: return
    val clip = ClipData.newPlainText(label, text)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        clip.description.extras = PersistableBundle().apply { putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true) }
    }
    clipboard.setPrimaryClip(clip)
}
