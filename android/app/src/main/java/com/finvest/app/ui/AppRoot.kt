package com.finvest.app.ui

import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.navArgument
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.finvest.app.ui.components.LocalCurrency
import com.finvest.app.ui.components.LocalMarket
import com.finvest.app.ui.screens.AccountPage
import com.finvest.app.ui.screens.AccountsPage
import com.finvest.app.ui.screens.ChangePasswordPage
import com.finvest.app.ui.screens.MainScreen
import com.finvest.app.ui.screens.MarketSetupPage
import com.finvest.app.ui.screens.MarketSyncPage
import com.finvest.app.ui.screens.NewAccountScreen
import com.finvest.app.ui.screens.PositionPage
import com.finvest.app.ui.screens.ProfileScreen
import com.finvest.app.ui.screens.ServerScreen
import com.finvest.app.ui.screens.SignInScreen
import com.finvest.app.ui.screens.StrategiesPage
import com.finvest.app.ui.screens.StrategyPage
import com.finvest.app.ui.screens.UsersPage
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FinvestTheme
import com.finvest.app.ui.theme.Tokens

object Routes {
    const val MAIN = "main"
    const val POSITION = "position/{id}"
    const val PROFILE = "profile"
    const val ACCOUNT = "account/{id}"
    const val STRATEGY = "strategy/{id}?market={market}"
    const val NEW = "new"
    const val SERVER = "server"
    const val SYNC = "sync"
    const val ACCOUNTS = "accounts"
    const val STRATEGIES = "strategies"
    const val PASSWORD = "password"
    const val USERS = "users"
    const val SETUP = "market_setup"

    fun position(id: String) = "position/${android.net.Uri.encode(id)}"
    fun account(id: String) = "account/${android.net.Uri.encode(id)}"
    fun strategy(id: String, market: String? = null) =
        "strategy/${android.net.Uri.encode(id)}" + if (market == null) "" else "?market=${android.net.Uri.encode(market)}"
}

@Composable
fun AppRoot(vm: AppViewModel = viewModel()) {
    val settings by vm.settings.collectAsStateWithLifecycle()
    val s = settings
    if (s == null) {
        Box(Modifier.fillMaxSize().background(Tokens.Dark.bg))
        return
    }
    FinvestTheme(dark = s.dark) {
        // Reload when the app returns to the front.
        val owner = LocalLifecycleOwner.current
        DisposableEffect(owner) {
            var first = true
            val observer = LifecycleEventObserver { _, event ->
                if (event == Lifecycle.Event.ON_START) {
                    if (first) first = false else vm.refresh()
                }
            }
            owner.lifecycle.addObserver(observer)
            onDispose { owner.lifecycle.removeObserver(observer) }
        }
        var serverPage by rememberSaveable { mutableStateOf(false) }
        when {
            s.address.isBlank() -> ServerScreen(vm, firstLaunch = true, onDone = {})
            s.token == null && serverPage -> ServerScreen(vm, firstLaunch = false, onDone = { serverPage = false })
            s.token == null -> SignInScreen(vm, s.address, onServer = { serverPage = true })
            else -> AppNav(vm)
        }
    }
}

/** The screens read the current account's market (its currency, benchmark and restriction label) from here. */
@Composable
private fun AppNav(vm: AppViewModel) {
    val data by vm.data.collectAsStateWithLifecycle()
    CompositionLocalProvider(LocalMarket provides data.market, LocalCurrency provides data.currency) {
        AppNavHost(vm)
    }
}

@Composable
private fun AppNavHost(vm: AppViewModel) {
    val nav = rememberNavController()
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var posView by rememberSaveable { mutableIntStateOf(0) }
    val reduced = FTheme.reducedMotion
    val ease = CubicBezierEasing(0.22f, 1.1f, 0.4f, 1f)
    val ms = if (reduced) 0 else 500
    Box(Modifier.fillMaxSize().background(FTheme.colors.bg)) {
        NavHost(
            navController = nav,
            startDestination = Routes.MAIN,
            enterTransition = { slideInHorizontally(tween(ms, easing = ease)) { it } },
            exitTransition = { fadeOut(tween(if (reduced) 0 else 300), targetAlpha = 0.6f) },
            popEnterTransition = { fadeIn(tween(if (reduced) 0 else 300), initialAlpha = 0.6f) },
            popExitTransition = { slideOutHorizontally(tween(if (reduced) 0 else 400)) { it } },
        ) {
            composable(Routes.MAIN) {
                MainScreen(
                    vm = vm,
                    tab = tab,
                    onTab = { tab = it },
                    posView = posView,
                    onPosView = { posView = it },
                    nav = nav,
                )
            }
            composable(Routes.POSITION) { entry ->
                PositionPage(vm, entry.arguments?.getString("id").orEmpty(), onBack = { nav.popBackStack() })
            }
            composable(Routes.PROFILE) {
                ProfileScreen(vm, nav)
            }
            composable(Routes.ACCOUNT) { entry ->
                AccountPage(
                    vm,
                    entry.arguments?.getString("id").orEmpty(),
                    onBack = { nav.popBackStack() },
                    onViewed = {
                        tab = 0
                        nav.popBackStack(Routes.MAIN, inclusive = false)
                    },
                    onDeleted = { nav.popBackStack() },
                )
            }
            composable(
                Routes.STRATEGY,
                arguments = listOf(navArgument("market") { type = NavType.StringType; nullable = true; defaultValue = null }),
            ) { entry ->
                StrategyPage(vm, entry.arguments?.getString("id").orEmpty(), entry.arguments?.getString("market"), onBack = { nav.popBackStack() }, onAccount = { nav.navigate(Routes.account(it)) }, onMarketSetup = { nav.open(Routes.SETUP) })
            }
            composable(Routes.NEW) {
                NewAccountScreen(
                    vm,
                    onBack = { nav.popBackStack() },
                    onMarketSetup = { nav.open(Routes.SETUP) },
                    onCreated = {
                        tab = 0
                        nav.popBackStack(Routes.MAIN, inclusive = false)
                    },
                )
            }
            composable(Routes.ACCOUNTS) {
                AccountsPage(vm, nav)
            }
            composable(Routes.STRATEGIES) {
                StrategiesPage(vm, nav)
            }
            composable(Routes.SYNC) {
                MarketSyncPage(vm, onBack = { nav.popBackStack() }, onMarketSetup = { nav.open(Routes.SETUP) })
            }
            composable(Routes.SETUP) {
                MarketSetupPage(vm, onBack = { nav.popBackStack() })
            }
            composable(Routes.SERVER) {
                ServerScreen(vm, firstLaunch = false, onDone = { nav.popBackStack() })
            }
            composable(Routes.PASSWORD) {
                ChangePasswordPage(vm, onBack = { nav.popBackStack() })
            }
            composable(Routes.USERS) {
                UsersPage(vm, onBack = { nav.popBackStack() })
            }
        }
    }
}

/** Navigate without stacking the same page twice. */
fun NavHostController.open(route: String) {
    if (currentDestination?.route != route) navigate(route) { launchSingleTop = true }
}
