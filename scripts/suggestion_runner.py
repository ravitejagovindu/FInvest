"""Suggestion runner: runs every loaded day the active accounts have not done.

python -m scripts.suggestion_runner --data-dir <live folder> [--config <file>]

The only writer of account data. For each session an account has not done, it
runs the strategies' proposals once, then each account's Engine day, in the same
order as the backtest runner. It only reads job_runs: the days to do are those
with a SUCCESS row. Exit 0, or 1 if any account failed.
"""

import argparse
import sys
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from core.engine import api as engine
from core.strategies.momentum_calm import api as momentum_calm
from scripts import strategies_info

# The strategy of each strategy id.
_STRATEGIES = {momentum_calm.ID: momentum_calm}


def log(text):
    print(text, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.suggestion_runner")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--config")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        cfg = loader.load(config_path)
    except loader.ConfigError as exc:
        log(f"cannot start: {exc}")
        return 2
    db_path = data_dir / "market.db"
    if not db_path.is_file():
        log(f"cannot start: there is no market database at {db_path}")
        return 2
    market = {"db_path": str(db_path), "ref_dir": str(data_dir / "reference")}
    settings = {
        "costs": dict(cfg["costs"]),
        "execution": dict(cfg["execution"]),
        "stale_exit_sessions": cfg["engine"]["stale_exit_sessions"],
    }
    universe = dict(cfg["universe"])
    with closing(store.open_store(data_dir / "accounts.db", layout=3)) as conn:
        return run(conn, market, settings, universe)


def run(conn, market, settings, universe):
    """Do every pending session of every active account. Returns the exit status.

    An account that fails on a session saves nothing for it and is stopped for
    this pass; its later sessions are neither attempted nor marked. job_runs is
    only read. First, each strategy's current version is refreshed in the
    strategies table (a strategy with no row there is left alone).
    """
    for sid, strategy in _STRATEGIES.items():
        store.refresh_strategy_version(
            conn, sid, strategies_info.describe(strategy)["version"]
        )
    exit_settings = {sid: strategy.EXIT for sid, strategy in _STRATEGIES.items()}
    loaded = sorted({row.run_date for row in store.job_runs(conn, status="SUCCESS")})
    work = []  # (account row as a dict, its strategy ids, sessions to do)
    for row in store.accounts(conn, status="active"):
        if row.mode == "backtest":
            continue
        work.append(
            (
                row._asdict(),
                [s.strategy_id for s in store.account_strategies(conn, row.account_id)],
                _sessions_to_do(conn, row, loaded),
            )
        )

    stopped = set()  # ids of the accounts that failed in this pass

    def stop(account_id, session, reason):
        stopped.add(account_id)
        log(f"{session}: {account_id} FAILED: {reason}")
        log(f"account {account_id} stopped at {session}, later days not attempted")

    for session in sorted({s for _, _, sessions in work for s in sessions}):
        live = []
        for account, ids, sessions in work:
            if session not in sessions or account["account_id"] in stopped:
                continue
            unknown = [sid for sid in ids if sid not in _STRATEGIES]
            if unknown:
                stop(account["account_id"], session, f"unknown strategy {unknown[0]}")
            else:
                live.append((account, ids))
        if not live:
            continue
        try:
            _propose(
                conn, session, {sid for _, ids in live for sid in ids}, market, universe
            )
            proposals = [row._asdict() for row in store.proposals(conn, session)]
        except Exception as exc:  # no proposals, so no account can run this session
            for account, _ in live:
                stop(account["account_id"], session, exc)
            continue
        for account, _ in live:
            try:
                _run_account_day(
                    conn, account, session, proposals, exit_settings, settings, market
                )
                log(f"{session}: {account['account_id']} done")
            except Exception as exc:  # one account failing does not stop the others
                stop(account["account_id"], session, exc)
    return 1 if stopped else 0


def _sessions_to_do(conn, account, loaded):
    """The SUCCESS dates after the account's latest daily row, from its start date."""
    latest = store.latest_daily(conn, account.account_id)
    return [
        day
        for day in loaded
        if day >= account.start_date and (latest is None or day > latest.date)
    ]


def _propose(conn, session, strategy_ids, market, universe):
    """Each strategy proposes once for the session; a non-empty answer is saved."""
    for strategy_id in sorted(strategy_ids):
        found = _STRATEGIES[strategy_id].propose(session, market, universe)
        if found:
            store.save_proposals(conn, strategy_id, session, found)


def _run_account_day(conn, account, session, proposals, exit_settings, settings, market):
    """One account's session: load its state, run the Engine, save the day."""
    account_id = account["account_id"]
    positions = [row._asdict() for row in store.open_positions(conn, account_id)]
    tickets = [row._asdict() for row in store.pending_tickets(conn, account_id)]
    latest = store.latest_daily(conn, account_id)
    state = {
        "account_id": account_id,
        "cash": account["start_capital"] if latest is None else latest.cash,
        "risk_per_trade_pct": account["risk_per_trade_pct"],
        "max_positions": account["max_positions"],
        "max_total_risk_pct": account["max_total_risk_pct"],
        "max_sector_pct": account["max_sector_pct"],
    }
    changes = engine.run_day(
        session,
        None if latest is None else latest.date,
        state,
        positions,
        tickets,
        proposals,
        exit_settings,
        settings,
        market,
    )
    store.save_day(conn, account_id, session, changes)


if __name__ == "__main__":
    sys.exit(main())
