"""Suggestion runner: runs every loaded day the active accounts of a market have not done.

python -m scripts.suggestion_runner --data-dir <live folder> [--market <name>]
                                    [--config <file>] [--account <id>]

The only writer of account data. It works for one market (default: the home market): that
market's folder, its job_runs rows and its accounts. For each session an
account has not done, it runs the strategies' proposals once, then each
account's Engine day, in the same order as the backtest runner. It only reads
job_runs: the days to do are those with a SUCCESS row of the market. Proposals
are stored and read by (market, strategy, session). An account of another
market is left alone, with a line in the log saying so. Exit 0, or 1 if any
account failed.

With --account, only that account is processed (its missing loaded days, in
order); proposals already stored for a day are reused. An unknown, backtest,
not-active or other-market account exits 2.

Each account's fills and sells use its own costs (layout 5 on); at the start of
each pass the market's cost defaults are refreshed from its [costs]. Backtests
keep the market's costs.

The runner is the only writer of account_failures.json in the market's folder: one
entry per account of the market that failed, {account_id, session, reason, at}. A failure
writes the account's entry; a day saved removes it.
"""

import argparse
import json
import os
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from core.config import loader
from core.markets import api as markets
from core.data.accounts import store
from core.data.market import reader
from core.engine import api as engine
from core.strategies import registry

# The strategy of each strategy id (the registry's).
_STRATEGIES = registry.modules()

FAILURES_FILE = "account_failures.json"


def log(text):
    print(text, flush=True)


class Failures:
    """The last-failure record: account_failures.json, written whole each time.

    A missing or unreadable file is read as no entries. A write that cannot be
    made is logged and never stops the runner.
    """

    def __init__(self, path, clock=None):
        self.path = None if path is None else Path(path)
        # clock() is the market's time now; the home market's by default.
        self._clock = clock or markets.market(markets.HOME).clock.now

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as handle:
                entries = json.load(handle)
        except (OSError, ValueError):
            return []
        if not isinstance(entries, list):
            return []
        return [e for e in entries if isinstance(e, dict) and "account_id" in e]

    def _write(self, entries):
        folder = self.path.parent
        fd, temp = tempfile.mkstemp(prefix=".account_failures.", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(entries, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, self.path)
        except BaseException:
            try:
                os.unlink(temp)
            except OSError:
                pass
            raise

    def failed(self, account_id, session, reason):
        """Write the account's entry, replacing any older one."""
        if self.path is None:
            return
        entries = [e for e in self._read() if e["account_id"] != account_id]
        entries.append(
            {
                "account_id": account_id,
                "session": str(session),
                "reason": str(reason),
                "at": self._clock().replace(microsecond=0, tzinfo=None).isoformat(),
            }
        )
        entries.sort(key=lambda e: str(e["account_id"]))
        try:
            self._write(entries)
        except OSError as exc:
            log(f"cannot write {self.path.name}: {exc}")

    def saved(self, account_id):
        """Remove the account's entry, when it has one."""
        if self.path is None:
            return
        entries = self._read()
        kept = [e for e in entries if e["account_id"] != account_id]
        if len(kept) == len(entries):
            return
        try:
            self._write(kept)
        except OSError as exc:
            log(f"cannot write {self.path.name}: {exc}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.suggestion_runner")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--market", default=markets.HOME)
    parser.add_argument("--config")
    parser.add_argument("--account")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir)
    config_path = args.config or Path(loader.__file__).with_name("shared.toml")
    try:
        cfg = loader.load(config_path)
    except loader.ConfigError as exc:
        log(f"cannot start: {exc}")
        return 2
    try:
        the_market = markets.market(args.market)
    except ValueError as exc:
        log(f"cannot start: {exc}")
        return 2
    folder = data_dir / the_market.folder
    db_path = folder / "market.db"
    if not db_path.is_file():
        log(f"cannot start: there is no market database at {db_path}")
        return 2
    market = {
        "name": the_market.name,
        "db_path": str(db_path),
        "ref_dir": str(folder / "reference"),
        "restricted_series": the_market.restricted_series,
        "index_symbol": the_market.benchmark["symbol"],
        "surveillance_lists": the_market.surveillance_lists,
    }
    settings = {
        "costs": dict(the_market.settings["costs"]),
        "execution": dict(cfg["execution"]),
        "stale_exit_sessions": cfg["engine"]["stale_exit_sessions"],
    }
    universe = {
        **the_market.settings["universe"],
        "turnover_unit_size": the_market.turnover_unit["size"],
    }
    failures = Failures(folder / FAILURES_FILE, the_market.clock.now)
    with closing(
        store.open_store(
            data_dir / "accounts.db", layout=store.LAYOUT_MARKETS, costs=settings["costs"]
        )
    ) as conn:
        if args.account is not None:
            refusal = _account_refusal(conn, args.account, the_market.name)
            if refusal:
                log(f"cannot start: {refusal}")
                return 2
        return run(conn, market, settings, universe, failures, only=args.account)


def _account_refusal(conn, account_id, market_name):
    """Why --account cannot run this account, or None."""
    for row in store.accounts(conn):
        if row.account_id == account_id:
            if row.mode == "backtest":
                return f"account {account_id} is a backtest account"
            if row.market != market_name:
                return f"account {account_id} is in market {row.market}, not {market_name}"
            if row.status != "active":
                return f"account {account_id} is not active"
            return None
    return f"there is no account {account_id}"


def run(conn, market, settings, universe, failures=None, only=None):
    """Do every pending session of every active account. Returns the exit status.

    An account that fails on a session saves nothing for it and is stopped for
    this pass; its later sessions are neither attempted nor marked. job_runs is
    only read (the market's rows). First, the market's cost defaults are set to
    settings["costs"], and each strategy's current version is refreshed in the
    strategies table (a strategy with no row there is left alone). Each
    account's day uses the account's own costs. Only the accounts of
    market["name"] are run; any other account is logged and left alone.

    With only (an account id), just that account is processed, and a strategy
    that already has proposals stored for a session does not propose again.
    """
    failures = failures or Failures(None)
    name = market["name"]
    store.save_cost_defaults(conn, settings["costs"], market=name)
    for sid, strategy in _STRATEGIES.items():
        store.refresh_strategy_version(
            conn, sid, registry.describe(strategy)["version"]
        )
    exit_settings = {sid: strategy.EXIT for sid, strategy in _STRATEGIES.items()}
    sizing_settings = {sid: registry.sizing(strategy) for sid, strategy in _STRATEGIES.items()}
    loaded = sorted(
        {row.run_date for row in store.job_runs(conn, status="SUCCESS", market=name)}
    )
    work = []  # (account row as a dict, its strategy ids, sessions to do)
    for row in store.accounts(conn, status="active"):
        if row.mode == "backtest":
            continue
        if row.market != name:
            log(
                f"account {row.account_id} is in market {row.market}, "
                f"not {name}: left alone"
            )
            continue
        if only is not None and row.account_id != only:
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
        failures.failed(account_id, session, reason)

    for session in sorted({s for _, _, sessions in work for s in sessions}):
        live = []
        for account, ids, sessions in work:
            if session not in sessions or account["account_id"] in stopped:
                continue
            unknown = [sid for sid in ids if sid not in _STRATEGIES]
            if len(ids) != 1:
                stop(
                    account["account_id"],
                    session,
                    f"account {account['account_id']} has {len(ids)} strategies; "
                    "exactly one is needed",
                )
            elif unknown:
                stop(account["account_id"], session, f"unknown strategy {unknown[0]}")
            else:
                live.append((account, ids))
        if not live:
            continue
        try:
            _propose(
                conn,
                session,
                {sid for _, ids in live for sid in ids},
                market,
                universe,
                reuse=only is not None,
                held={
                    sid: {
                        p.symbol
                        for account, ids in live
                        if sid in ids
                        for p in store.open_positions(conn, account["account_id"])
                    }
                    for sid in {sid for _, ids in live for sid in ids}
                },
            )
            by_strategy = {
                sid: [
                    row._asdict()
                    for row in store.proposals(conn, session, sid, market=name)
                ]
                for sid in {sid for _, ids in live for sid in ids}
            }
            notes_by_strategy = {
                sid: store.latest_notes(conn, sid, session, name) for sid in by_strategy
            }
        except Exception as exc:  # no proposals, so no account can run this session
            for account, _ in live:
                stop(account["account_id"], session, exc)
            continue
        for account, ids in live:
            try:
                _run_account_day(
                    conn,
                    account,
                    session,
                    by_strategy[ids[0]],
                    exit_settings,
                    sizing_settings,
                    settings,
                    market,
                    notes_by_strategy[ids[0]],
                )
            except Exception as exc:  # one account failing does not stop the others
                stop(account["account_id"], session, exc)
                continue
            log(f"{session}: {account['account_id']} done")
            failures.saved(account["account_id"])
    return 1 if stopped else 0


def _sessions_to_do(conn, account, loaded):
    """The SUCCESS dates after the account's latest daily row, from its start date."""
    latest = store.latest_daily(conn, account.account_id)
    return [
        day
        for day in loaded
        if day >= account.start_date and (latest is None or day > latest.date)
    ]


def _propose(conn, session, strategy_ids, market, universe, reuse=False, held=None):
    """Each strategy proposes once for the session; a non-empty answer is saved.

    With reuse, a strategy that already has proposals stored for the session
    does not propose again. Each strategy gets the universe with its own settings
    over the market's, and the session's surveillance set (None when the session
    has no complete snapshot: nothing is excluded). held is {strategy id: the
    symbols its accounts hold}, for the strategy's notes.
    """
    surveillance = reader.surveillance(
        market["db_path"], session, market["index_symbol"], market["surveillance_lists"]
    )
    for strategy_id in sorted(strategy_ids):
        if reuse and store.proposals(conn, session, strategy_id, market=market["name"]):
            continue
        own = {**registry.universe(_STRATEGIES[strategy_id], universe), "surveillance": surveillance}
        found = _STRATEGIES[strategy_id].propose(session, market, own)
        if found:
            store.save_proposals(conn, strategy_id, session, found, market=market["name"])
        given = registry.given_notes(
            _STRATEGIES[strategy_id], session, market, own, found,
            (held or {}).get(strategy_id, ()),
        )
        if given:
            store.save_notes(conn, strategy_id, session, given, market["name"])


def _run_account_day(
    conn, account, session, proposals, exit_settings, sizing_settings, settings, market, notes
):
    """One account's session: load its state, run the Engine with the account's
    own costs, save the day."""
    account_id = account["account_id"]
    own_costs = store.account_costs(account)
    if own_costs is not None:
        settings = {**settings, "costs": own_costs}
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
        sizing_settings,
        settings,
        market,
        notes,
    )
    store.save_day(conn, account_id, session, changes)


if __name__ == "__main__":
    sys.exit(main())
