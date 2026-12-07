"""Suggestion runner: runs every loaded day the active accounts have not done.

python -m scripts.suggestion_runner --data-dir <live folder> [--config <file>]

The only writer of account data. For each session an account has not done, it
runs the strategies' proposals once, then each account's Engine day, in the same
order as the backtest runner. It closes the matching job_runs rows. Exit 0, or 1
if any account failed.
"""

import argparse
import sys
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from core.config import loader
from core.data.accounts import store
from core.data.market import reader
from core.engine import api as engine
from core.strategies.momentum_calm import api as momentum_calm

INDIA = timezone(timedelta(hours=5, minutes=30))

# The strategy of each strategy id.
_STRATEGIES = {momentum_calm.ID: momentum_calm}


def now():
    """The India time now, without microseconds or zone."""
    return datetime.now(INDIA).replace(microsecond=0, tzinfo=None)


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
    with closing(store.open_store(data_dir / "accounts.db")) as conn:
        return run(conn, market, settings, universe)


def run(conn, market, settings, universe):
    """Do every pending session of every active account. Returns the exit status."""
    today = now().date().isoformat()
    exit_settings = {sid: strategy.EXIT for sid, strategy in _STRATEGIES.items()}
    work = []  # (account row as a dict, its strategy ids, sessions to do)
    for row in store.accounts(conn, status="active"):
        if row.mode == "backtest":
            continue
        work.append(
            (
                row._asdict(),
                [s.strategy_id for s in store.account_strategies(conn, row.account_id)],
                _sessions_to_do(conn, market, row, today),
            )
        )

    failed = {}  # session -> ids of the accounts that did not finish it
    stopped = set()  # accounts that failed; their later sessions are not done

    def fail(account_id, session, reason):
        stopped.add(account_id)
        failed.setdefault(session, set()).add(account_id)
        log(f"{session}: {account_id} FAILED: {reason}")

    for session in sorted({s for _, _, sessions in work for s in sessions}):
        due = [(a, ids) for a, ids, sessions in work if session in sessions]
        live = []
        for account, ids in due:
            unknown = [sid for sid in ids if sid not in _STRATEGIES]
            if account["account_id"] in stopped:
                fail(account["account_id"], session, "an earlier session failed")
            elif unknown:
                fail(account["account_id"], session, f"unknown strategy {unknown[0]}")
            else:
                live.append((account, ids))
        if not live:
            continue
        _propose(conn, session, {sid for _, ids in live for sid in ids}, market, universe)
        proposals = [row._asdict() for row in store.proposals(conn, session)]
        for account, _ in live:
            try:
                _run_account_day(
                    conn, account, session, proposals, exit_settings, settings, market
                )
                log(f"{session}: {account['account_id']} done")
            except Exception as exc:  # one account failing does not stop the others
                fail(account["account_id"], session, exc)
    _close_rows(conn, reader.sessions(market["db_path"], today), failed)
    return 1 if failed else 0


def _sessions_to_do(conn, market, account, today):
    """The loaded sessions after the account's last processed day, from its start."""
    start = account.start_date
    latest = store.latest_daily(conn, account.account_id)
    if latest is not None:
        after = date.fromisoformat(latest.date) + timedelta(days=1)
        start = max(start, after.isoformat())
    return reader.sessions(market["db_path"], today, start)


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


def _close_rows(conn, sessions, failed):
    """Close the job_runs rows of the loaded sessions as SUCCESS or ACCOUNT_FAILED.

    A row left FAILED with outcome ACCOUNT_FAILED by an earlier run is closed
    again, so a later successful run turns it SUCCESS.
    """
    loaded = set(sessions)
    finished = now().isoformat(timespec="seconds")
    rows = store.job_runs(conn, status="IN_PROGRESS") + [
        row
        for row in store.job_runs(conn, status="FAILED")
        if row.outcome == "ACCOUNT_FAILED"
    ]
    for row in rows:
        if row.run_date not in loaded:
            continue
        bad = sorted(failed.get(row.run_date, ()))
        if bad:
            store.update_job_run(
                conn,
                row.row_id,
                status="FAILED",
                finished=finished,
                outcome="ACCOUNT_FAILED",
                message=f"accounts failed: {', '.join(bad)}",
            )
        else:
            store.update_job_run(
                conn, row.row_id, status="SUCCESS", finished=finished, outcome=None
            )


if __name__ == "__main__":
    sys.exit(main())
