# FInvest

FInvest is a rule-based NSE end-of-day suggestion and paper-trading engine.

## Folders

- `core/` - the Python package
- `core/scripts/` - entry points that run the system
- `core/data/` - data access
- `core/data/market/` - market data and reference lists
- `core/data/accounts/` - accounts store
- `core/config/` - shared configuration
- `core/util/` - reusable building blocks
- `core/util/indicators/` - indicator calculations
- `core/util/exits/` - exit rules
- `core/util/risks/` - risk rules
- `core/util/universe/` - stock universe selection
- `core/engine/` - turns proposals into account changes
- `core/strategies/` - trading strategies
- `core/backtesting/` - historical testing
- `core/backtesting/validations/` - backtest validation checks
