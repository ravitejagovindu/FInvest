package com.finvest.app.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.toMutableStateList
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.finvest.app.net.ApiClient
import com.finvest.app.net.NewAccountRequest
import com.finvest.app.ui.AppViewModel
import com.finvest.app.ui.components.AccentBrush
import com.finvest.app.ui.components.ChoiceChip
import com.finvest.app.ui.components.FCard
import com.finvest.app.ui.components.FIcon
import com.finvest.app.ui.components.FIcons
import com.finvest.app.ui.components.LabeledField
import com.finvest.app.ui.components.MarketDropdown
import com.finvest.app.ui.components.NotSetUpCard
import com.finvest.app.ui.components.PageFrame
import com.finvest.app.ui.components.PrimaryButton
import com.finvest.app.ui.components.SecondaryButton
import com.finvest.app.ui.components.StatusBanner
import com.finvest.app.ui.components.ValidationIcon
import com.finvest.app.ui.theme.FShapes
import com.finvest.app.ui.theme.FTheme
import com.finvest.app.ui.theme.FType
import com.finvest.app.util.CostFields
import com.finvest.app.util.Format
import com.finvest.app.util.Markets
import com.finvest.app.util.StrategyWords
import kotlinx.coroutines.launch

/** New account: Basics, Risk limits, Costs (pre-filled from GET /cost-defaults), Strategy, then Review and Create. */
@Composable
fun NewAccountScreen(vm: AppViewModel, onBack: () -> Unit, onMarketSetup: () -> Unit, onCreated: () -> Unit) {
    val c = FTheme.colors
    val me by vm.me.collectAsStateWithLifecycle()
    val owner = me?.isOwner == true
    val data by vm.data.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    val nextPaper = data.accounts.count { it.mode == "paper" } + 1

    var step by rememberSaveable { mutableIntStateOf(1) }
    var name by rememberSaveable { mutableStateOf("Paper $nextPaper") }
    var money by rememberSaveable { mutableStateOf("200000") }
    var risk by rememberSaveable { mutableStateOf("1") }
    var hold by rememberSaveable { mutableStateOf("12") }
    var total by rememberSaveable { mutableStateOf("15") }
    var sector by rememberSaveable { mutableStateOf("15") }
    // The market comes first: it decides the strategies, the costs and the money (India is preselected).
    var marketName by rememberSaveable { mutableStateOf<String?>(null) }
    val market = Markets.selected(data.markets, marketName)
    val cur = market?.currency ?: Markets.NO_CURRENCY
    // Inactive strategies are not listed (phase 13); only those Approved in the market are.
    val approved = Markets.usable(data.strategiesByMarket, market?.name.orEmpty())
    var strategyId by rememberSaveable { mutableStateOf<String?>(null) }
    val chosen = approved.firstOrNull { it.strategyId == strategyId } ?: approved.firstOrNull()
    var busy by rememberSaveable { mutableStateOf(false) }
    var refusal by rememberSaveable { mutableStateOf<String?>(null) }
    // The Costs step: one text per cost, filled once from the defaults.
    val fields = market?.let(CostFields::fields).orEmpty()
    val costTexts = rememberSaveable(
        market?.name,
        saver = listSaver(save = { it.toList() }, restore = { it.toMutableStateList() }),
    ) { mutableStateListOf<String>() }
    var defaults by remember(market?.name) { mutableStateOf<Map<String, Double>?>(null) }
    var costsFilled by rememberSaveable(market?.name) { mutableStateOf(false) }
    var defaultsProblem by remember { mutableStateOf<String?>(null) }
    // The backend said the market has no data folder yet: the cost defaults cannot load, and no account can be made.
    var notSetUp by remember(market?.name) { mutableStateOf(false) }
    var defaultsTry by remember { mutableIntStateOf(0) }
    LaunchedEffect(market?.name, defaultsTry) {
        val name = market?.name ?: return@LaunchedEffect
        vm.costDefaults(name)
            .onSuccess { d ->
                defaults = d
                defaultsProblem = null
                notSetUp = false
                if (!costsFilled) {
                    costTexts.clear()
                    costTexts.addAll(CostFields.texts(d, fields))
                    costsFilled = true
                }
            }
            .onFailure {
                val failure = ApiClient.failureOf(it)
                notSetUp = failure.marketNotSetUp
                defaultsProblem = failure.message
            }
    }
    val chosenCosts = CostFields.costs(costTexts.toList(), fields)

    fun num(s: String) = s.trim().replace(",", "").toDoubleOrNull()
    val step1Ok = name.isNotBlank() && (num(money) ?: 0.0) > 0
    val step2Ok = listOf(risk, total, sector).all { (num(it) ?: 0.0) > 0 } && (hold.trim().toIntOrNull() ?: 0) >= 1
    val canNext = when (step) {
        1 -> step1Ok && !notSetUp
        2 -> step2Ok
        3 -> chosenCosts != null
        4 -> chosen != null
        else -> !busy
    }
    val back = { if (step == 1) onBack() else step -= 1 }
    BackHandler(onBack = back)

    val reduced = FTheme.reducedMotion
    val progress by animateFloatAsState((minOf(step, STEPS) / STEPS.toFloat()), if (reduced) tween(0) else spring(dampingRatio = 0.6f), label = "steps")

    PageFrame(
        "New account",
        onBack = back,
        footer = {
            PrimaryButton(
                when (step) { STEPS -> "Review"; STEPS + 1 -> if (busy) "Creating…" else "Create account"; else -> "Next" },
                onClick = {
                    if (step <= STEPS) {
                        step += 1
                    } else {
                        val strategy = chosen ?: return@PrimaryButton
                        val inMarket = market ?: return@PrimaryButton
                        busy = true
                        refusal = null
                        scope.launch {
                            vm.createAccount(
                                NewAccountRequest(
                                    market = inMarket.name,
                                    name = name.trim(),
                                    mode = "paper",
                                    startCapital = num(money) ?: 0.0,
                                    riskPerTradePct = num(risk) ?: 0.0,
                                    maxPositions = hold.trim().toIntOrNull() ?: 0,
                                    maxTotalRiskPct = num(total) ?: 0.0,
                                    maxSectorPct = num(sector) ?: 0.0,
                                    strategyId = strategy.strategyId,
                                    costs = chosenCosts,
                                ),
                            ).onSuccess { onCreated() }
                                .onFailure { refusal = ApiClient.failureOf(it).message; busy = false }
                        }
                    }
                },
                enabled = canNext,
            )
        },
    ) {
        Column {
            Row(Modifier.fillMaxWidth()) {
                Text(if (step <= STEPS) "Step $step of $STEPS" else "Review", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.weight(1f))
                Text("Locked once created", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
            }
            Box(Modifier.padding(top = 8.dp).fillMaxWidth().height(6.dp).clip(FShapes.pill).background(c.chip)) {
                Box(Modifier.fillMaxHeight().fillMaxWidth(progress).clip(FShapes.pill).background(AccentBrush))
            }
        }
        AnimatedContent(
            targetState = step,
            transitionSpec = {
                if (reduced) fadeIn(tween(0)) togetherWith fadeOut(tween(0))
                else (slideInHorizontally(tween(700)) { 44 } + fadeIn(tween(700))) togetherWith fadeOut(tween(150))
            },
            label = "step",
        ) { s ->
            Column(verticalArrangement = Arrangement.spacedBy(16.dp)) {
                when (s) {
                    1 -> {
                        StepTitle("Basics")
                        MarketDropdown(data.markets, market?.name, { marketName = it; strategyId = null })
                        if (notSetUp) NotSetUpCard(owner, onMarketSetup)
                        LabeledField("Account name", name, { name = it })
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Type", style = FType.label, color = c.muted)
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                ChoiceChip("Paper", true, {})
                                ChoiceChip("Live", false, {}, enabled = false)
                            }
                            Text("Live accounts are not available yet", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        }
                        LabeledField("Starting money", money, { money = it }, unit = cur.symbol, keyboard = KeyboardType.Decimal)
                    }
                    2 -> {
                        StepTitle("Risk limits")
                        Text("Pre-filled with the standard settings.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        LabeledField("Risk per trade (from entry)", risk, { risk = it }, unit = "%", keyboard = KeyboardType.Decimal)
                        LabeledField("Maximum holdings", hold, { hold = it }, unit = "stocks", keyboard = KeyboardType.Number)
                        LabeledField("Maximum total risk (from entry)", total, { total = it }, unit = "%", keyboard = KeyboardType.Decimal)
                        LabeledField("Maximum in one sector", sector, { sector = it }, unit = "%", keyboard = KeyboardType.Decimal)
                    }
                    3 -> {
                        StepTitle("Costs")
                        Text("Pre-filled with the standard costs. Each one can be changed.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        defaultsProblem?.let { message ->
                            if (notSetUp) {
                                NotSetUpCard(owner, onMarketSetup)
                            } else {
                                StatusBanner("Not loaded.", message, c.loss)
                                SecondaryButton("Retry", { defaultsTry += 1 })
                            }
                        }
                        fields.forEachIndexed { i, field ->
                            LabeledField(field.label, costTexts.getOrElse(i) { "" }, { if (i < costTexts.size) costTexts[i] = it }, unit = field.unit, keyboard = KeyboardType.Decimal)
                        }
                        if (chosenCosts == null && costTexts.size == fields.size && costTexts.all { it.isNotBlank() }) {
                            StatusBanner("Check the costs.", "Each cost is a number of 0 or more; a percentage is at most 100.", c.warn)
                        }
                    }
                    4 -> {
                        StepTitle("Strategy")
                        Text("Only backtested strategies can be used.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                        if (approved.isEmpty()) {
                            StatusBanner("None ready.", "No strategy has an approved backtest yet.", c.warn)
                        }
                        approved.forEach { x ->
                            val on = x.strategyId == chosen?.strategyId
                            FCard(Modifier.fillMaxWidth(), borderColor = if (on) c.accent else c.line, borderWidth = 2.dp, onClick = { strategyId = x.strategyId }) {
                                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    Box(Modifier.size(44.dp).clip(CircleShape).background(c.chip), contentAlignment = Alignment.Center) { FIcon(FIcons.STRATEGY, c.accent, 20.dp) }
                                    Column(Modifier.weight(1f)) {
                                        Text(x.name, style = FType.value.copy(fontSize = FType.body.fontSize * 1.03f), color = c.text)
                                        Text(x.frequency, style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted)
                                        Text("Backtest approved", style = FType.label.copy(fontWeight = FontWeight.Bold), color = c.gain, modifier = Modifier.padding(top = 2.dp))
                                    }
                                    ValidationIcon(x.validation)
                                    if (on) {
                                        Box(Modifier.size(28.dp).clip(CircleShape).background(AccentBrush), contentAlignment = Alignment.Center) { FIcon(FIcons.CHECK, c.accentInk, 16.dp) }
                                    }
                                }
                            }
                        }
                        Text("More strategies appear here once they are backtested.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, textAlign = TextAlign.Center, modifier = Modifier.fillMaxWidth())
                    }
                    else -> {
                        Column {
                            StepTitle("Review")
                            ReviewRow("Market", market?.label ?: Format.DASH)
                            ReviewRow("Name", name.trim())
                            ReviewRow("Type", "Paper")
                            ReviewRow("Starting money", Format.money(num(money) ?: 0.0, cur))
                            ReviewRow("Risk per trade (from entry)", "${risk.trim()}%")
                            ReviewRow("Maximum holdings", hold.trim())
                            ReviewRow("Maximum total risk (from entry)", "${total.trim()}%")
                            ReviewRow("Maximum in one sector", "${sector.trim()}%")
                            ReviewRow("Costs", costsWords(chosenCosts, defaults, fields))
                            ReviewRow("Strategy", chosen?.name ?: Format.DASH)
                            Text("These settings can’t be changed after the account is created.", style = FType.label.copy(fontWeight = FontWeight.Medium), color = c.muted, modifier = Modifier.padding(top = 12.dp))
                        }
                        refusal?.let { StatusBanner("Not created.", it, c.loss) }
                    }
                }
            }
        }
    }
}

/** The steps before Review: Basics, Risk limits, Costs, Strategy. */
private const val STEPS = 4

/** The Review line for the costs: "Standard" when they equal the defaults, else how many were changed. */
private fun costsWords(chosen: Map<String, Double>?, defaults: Map<String, Double>?, fields: List<CostFields.Field>): String {
    if (chosen == null) return Format.DASH
    if (defaults == null) return "As typed"
    val n = CostFields.changed(chosen, defaults, fields)
    return when (n) {
        0 -> "Standard"
        1 -> "1 changed"
        else -> "$n changed"
    }
}

@Composable
private fun StepTitle(text: String) {
    Text(text, style = FType.sectionTitle.copy(fontSize = FType.sectionTitle.fontSize * 1.375f), color = FTheme.colors.text)
}

@Composable
private fun ReviewRow(label: String, value: String) {
    val c = FTheme.colors
    Column {
        Row(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
            Text(label, style = FType.body.copy(fontSize = FType.value.fontSize), color = c.muted, modifier = Modifier.weight(1f))
            Text(value, style = FType.value, color = c.text)
        }
        Box(Modifier.fillMaxWidth().height(1.dp).background(c.line))
    }
}
