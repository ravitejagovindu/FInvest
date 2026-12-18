"""The backend for the Android app: 32 APIs, all data through core.service.api.

Every API except POST /register, POST /login and POST /reset-password needs
the header Authorization: Bearer <token>; a missing or unknown token gets 401.
POST /jobs/run and POST /accounts/{id}/catch-up also start one script,
scripts.run_pass, in the background. POST /strategies/refresh runs
scripts.register_strategies and waits for it; POST /strategies/{id}/validate
starts a validation (core.backtesting.validation) in the background.
POST /markets/{name}/setup starts one market setup script (scripts.market_setup)
in the background; GET /markets/{name}/setup reads its state (any valid market name,
enabled or not); GET /markets/setup lists the names there are. All owner only.
The market-aware routes take ?market= (a body field on a POST); a missing one
means the home market.
"""

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, NamedTuple, Optional

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.service import api as door

from . import computed, settings as settings_module

SETTINGS = settings_module.load()  # refuses to start on a bad setting
DATA_DIR = SETTINGS.data_dir

BACKTEST_DIR = SETTINGS.backtest_dir

REPO_ROOT = Path(__file__).resolve().parent.parent
PASS_LOG = "pass.log"  # in the data folder's logs
VALIDATION_LOG = "validation.log"  # in the data folder's logs
SETUP_LOG = "setup.log"  # in the data folder's logs
REFRESH_SECONDS = 60  # the longest a refresh waits for the register step

_refreshing = threading.Lock()  # one refresh at a time

log = logging.getLogger("backend")


def _error(status, code, message):
    return JSONResponse(status_code=status, content={"code": code, "message": message})


class Signed(NamedTuple):
    """The signed-in user of a request (as the door returns it) and its token."""

    user: dict
    token: str


def _bearer(authorization):
    if not authorization:
        return None
    kind, _, token = authorization.strip().partition(" ")
    token = token.strip()
    if kind.lower() != "bearer" or not token:
        return None
    return token


def signed_in(authorization: Optional[str] = Header(default=None)) -> Signed:
    """The request's user, from its bearer token; 401 when missing or unknown."""
    token = _bearer(authorization)
    if token is None:
        raise StarletteHTTPException(401, "sign in first")
    try:
        user = door.whoami(DATA_DIR, token)
    except door.NotFound as exc:
        if exc.code == "not_signed_in":
            raise StarletteHTTPException(401, "sign in first") from None
        raise
    return Signed(user, token)


def current_user(signed: Signed = Depends(signed_in)) -> dict:
    return signed.user


app = FastAPI(title="FInvest backend")


@app.exception_handler(door.ServiceError)
async def _service_error(request: Request, exc: door.ServiceError):
    if isinstance(exc, door.NotFound):
        status = 401 if exc.code == "not_signed_in" else 404
    elif isinstance(exc, door.Refused):
        status = 403 if exc.code in ("owner_only", "not_owner") else 409
    else:
        status = 422
    return _error(status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def _bad_request(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    return _error(422, "invalid_request", f"{where}: {first.get('msg', 'invalid request')}")


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    code = {401: "not_signed_in", 404: "not_found", 405: "method_not_allowed"}.get(
        exc.status_code, "http_error")
    return _error(exc.status_code, code, str(exc.detail))


@app.exception_handler(Exception)
async def _unexpected(request: Request, exc: Exception):
    log.exception("unexpected error")
    return _error(500, "internal_error", "internal error")


def _account_with_figures(acct, user):
    account_id = acct["account_id"]
    return computed.account(
        acct,
        door.daily_values(DATA_DIR, user, account_id),
        door.open_positions(DATA_DIR, user, account_id),
    )


# Sign-in


class Register(BaseModel):
    username: str
    display_name: str
    password: str


class Login(BaseModel):
    username: str
    password: str


class ChangePassword(BaseModel):
    old_password: str
    new_password: str


class ResetPassword(BaseModel):
    username: str
    recovery_code: str
    new_password: str


@app.post("/register", status_code=201)
def register(body: Register):
    return door.register(DATA_DIR, body.username, body.display_name, body.password)


@app.post("/login")
def login(body: Login):
    return door.login(DATA_DIR, body.username, body.password)


@app.post("/reset-password")
def reset_password(body: ResetPassword):
    return door.reset_password(
        DATA_DIR, body.username, body.recovery_code, body.new_password
    )


@app.post("/logout")
def logout(signed: Signed = Depends(signed_in)):
    return door.logout(DATA_DIR, signed.token)


@app.get("/me")
def me(user: dict = Depends(current_user)):
    return user


@app.post("/change-password")
def change_password(body: ChangePassword, signed: Signed = Depends(signed_in)):
    return door.change_password(
        DATA_DIR, signed.token, body.old_password, body.new_password
    )


@app.post("/users/{username}/reset")
def reset_user(username: str, signed: Signed = Depends(signed_in)):
    return door.owner_reset_user(DATA_DIR, signed.token, username)


@app.get("/markets")
def markets(user: dict = Depends(current_user)):
    return door.market_list()


class SetupBody(BaseModel):
    action: str
    from_date: Optional[str] = Field(default=None, alias="from")
    to: Optional[str] = None


@app.get("/markets/setup")
def market_setup_names(user: dict = Depends(current_user)):
    """Owner only: every market name that is enabled, has a source or has data."""
    return door.setup_markets(DATA_DIR, user)


@app.get("/markets/{name}/setup")
def market_setup_state(name: str, user: dict = Depends(current_user)):
    """Owner only: the state of a market's setup (the door reads it)."""
    return door.setup_state(DATA_DIR, BACKTEST_DIR, user, name)


@app.post("/markets/{name}/setup", status_code=202)
def start_market_setup(name: str, body: SetupBody, user: dict = Depends(current_user)):
    """Owner only: start one setup script (create, fill or copy) in the background.
    The setup lock is held until the script ends; answers at once."""
    door.setup_allowed(DATA_DIR, user, name, body.action, body.from_date, body.to)
    if body.action != "fill" and BACKTEST_DIR is None:
        return _error(
            409, "no_backtest_dir",
            "the backend has no backtest data folder (FINVEST_BACKTEST_DIR is not set)",
        )
    data_dir = Path(DATA_DIR).resolve()
    script = {"create": "create_market_data", "fill": "fill_market_history",
              "copy": "copy_market_to_backtest"}[body.action]
    command = [
        sys.executable, "-m", f"scripts.market_setup.{script}", "--market", name,
        "--data-dir", str(data_dir),
        "--progress", str(data_dir / door.SETUP_PROGRESS_FILE),
    ]
    if body.action == "fill":
        command += ["--from", body.from_date, "--to", body.to]
    else:
        command += ["--backtest-dir", str(Path(BACKTEST_DIR).resolve())]
    lock = door.hold_setup_lock(DATA_DIR)
    try:
        process = _start_detached(command, SETUP_LOG)
    except Exception:
        lock.release()
        raise
    threading.Thread(target=_release_after, args=(process, lock), daemon=True).start()
    return {"started": True}


def _release_after(process, lock):
    """Let the setup lock go when the script ends."""
    try:
        process.wait()
    finally:
        lock.release()


@app.get("/cost-defaults")
def cost_defaults(market: Optional[str] = None, user: dict = Depends(current_user)):
    return door.cost_defaults(DATA_DIR, market)


# Accounts, strategies and the market status


@app.get("/accounts")
def list_accounts(user: dict = Depends(current_user)):
    return [_account_with_figures(a, user) for a in door.list_accounts(DATA_DIR, user)]


@app.get("/accounts/{account_id}")
def get_account(account_id: str, user: dict = Depends(current_user)):
    return _account_with_figures(door.get_account(DATA_DIR, user, account_id), user)


@app.get("/accounts/{account_id}/values")
def daily_values(account_id: str, since: Optional[str] = None,
                 user: dict = Depends(current_user)):
    return door.daily_values(DATA_DIR, user, account_id, since)


@app.get("/accounts/{account_id}/performance")
def performance(account_id: str, user: dict = Depends(current_user)):
    return door.account_performance(DATA_DIR, user, account_id)


@app.get("/accounts/{account_id}/positions")
def positions(account_id: str, user: dict = Depends(current_user)):
    return [computed.position(p) for p in door.open_positions(DATA_DIR, user, account_id)]


@app.get("/accounts/{account_id}/trades")
def trades(account_id: str, user: dict = Depends(current_user)):
    return [computed.trade(t) for t in door.closed_trades(DATA_DIR, user, account_id)]


@app.get("/accounts/{account_id}/suggestions")
def suggestions(account_id: str, user: dict = Depends(current_user)):
    return [computed.suggestion(t) for t in door.suggestions(DATA_DIR, user, account_id)]


@app.get("/strategies")
def strategies(market: Optional[str] = None, user: dict = Depends(current_user)):
    return door.strategies(DATA_DIR, user, market)


@app.get("/strategies/{strategy_id}")
def get_strategy(strategy_id: str, market: Optional[str] = None,
                 user: dict = Depends(current_user)):
    return door.get_strategy(DATA_DIR, user, strategy_id, market)


@app.get("/status")
def status(market: Optional[str] = None, user: dict = Depends(current_user)):
    return door.data_status(DATA_DIR, market)


class NewAccount(BaseModel):
    market: str
    name: str
    mode: str
    start_capital: float
    risk_per_trade_pct: float
    max_positions: int
    max_total_risk_pct: float
    max_sector_pct: float
    strategy_id: str
    start_date: Optional[str] = None
    costs: Optional[Dict[str, float]] = None


@app.post("/accounts", status_code=201)
def create_account(body: NewAccount, user: dict = Depends(current_user)):
    if body.mode == "live":  # rejected here, before the door is called
        return _error(409, "live_not_enabled", "live accounts are not enabled")
    created = door.create_account(DATA_DIR, user, **body.model_dump())
    return _account_with_figures(created, user)


@app.delete("/accounts/{account_id}")
def delete_account(account_id: str, user: dict = Depends(current_user)):
    return door.delete_account(DATA_DIR, user, account_id)


@app.get("/jobs")
def jobs(market: Optional[str] = None, user: dict = Depends(current_user)):
    return door.jobs(DATA_DIR, user, market_name=market)


def _start_pass(market_name, account_id=None):
    """Start scripts.run_pass for a market detached, its output appended to
    logs/pass.log. With account_id, the pass catches up that account only."""
    data_dir = Path(DATA_DIR).resolve()
    command = [
        sys.executable, "-m", "scripts.run_pass", "--data-dir", str(data_dir),
        "--market", market_name,
    ]
    if account_id is not None:
        command += ["--account", account_id]
    _start_detached(command, PASS_LOG)


def _start_detached(command, log_name):
    """Start a command detached (same Python, the repo root as working folder),
    its output appended to the data folder's logs/<log_name>. Returns the process."""
    logs = Path(DATA_DIR).resolve() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    options = {}
    if os.name == "nt":
        options["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    else:
        options["start_new_session"] = True
    with open(logs / log_name, "ab") as output:
        return subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            close_fds=True,
            **options,
        )


class MarketBody(BaseModel):
    market: Optional[str] = None


@app.post("/jobs/run", status_code=202)
def run_pass(body: Optional[MarketBody] = None, user: dict = Depends(current_user)):
    market_name = door.market_named(body.market if body else None).name
    door.run_pass_allowed(DATA_DIR, user, market_name)
    _start_pass(market_name)
    return {"started": True}


@app.post("/accounts/{account_id}/catch-up", status_code=202)
def catch_up(account_id: str, user: dict = Depends(current_user)):
    door.catch_up_allowed(DATA_DIR, user, account_id)
    market_name = door.get_account(DATA_DIR, user, account_id)["market"]
    _start_pass(market_name, account_id)
    return {"started": True}


@app.post("/jobs/clear-stuck")
def clear_stuck(body: Optional[MarketBody] = None, user: dict = Depends(current_user)):
    return door.clear_stuck_run(DATA_DIR, user, body.market if body else None)


# Strategy actions


@app.post("/strategies/refresh")
def refresh_strategies(user: dict = Depends(current_user)):
    """Run the register step (scripts.register_strategies) and wait for it, at
    most REFRESH_SECONDS; then the strategies as GET /strategies. 409 while
    another refresh runs."""
    if not _refreshing.acquire(blocking=False):
        return _error(409, "refresh_running", "a refresh is already running")
    try:
        command = [
            sys.executable, "-m", "scripts.register_strategies",
            "--data-dir", str(Path(DATA_DIR).resolve()),
        ]
        try:
            done = subprocess.run(
                command,
                cwd=REPO_ROOT,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=REFRESH_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return _error(
                504, "refresh_timeout",
                f"the strategy refresh did not finish in {REFRESH_SECONDS} seconds",
            )
        if done.returncode != 0:
            lines = [line for line in done.stdout.splitlines() if line.strip()]
            log.warning("register_strategies exited %s: %s", done.returncode, done.stdout)
            return _error(
                500, "refresh_failed",
                lines[-1] if lines else f"the strategy refresh exited {done.returncode}",
            )
    finally:
        _refreshing.release()
    return door.strategies(DATA_DIR, user)


class ValidationAccount(BaseModel):
    """The numbers of the accounts a validation creates (all required)."""
    start_capital: float
    risk_per_trade_pct: float
    max_positions: int
    max_total_risk_pct: float
    max_sector_pct: float


@app.post("/strategies/{strategy_id}/validate", status_code=202)
def validate_strategy(strategy_id: str, body: ValidationAccount, market: Optional[str] = None,
                      user: dict = Depends(current_user)):
    """Owner only: start a validation (backtest and validate) of a strategy in a
    market in the background, with the account numbers in the body."""
    market_name = door.market_named(market).name
    account = body.model_dump()
    door.validation_allowed(DATA_DIR, user, strategy_id, market_name, account)
    if BACKTEST_DIR is None:
        return _error(
            409, "no_backtest_dir",
            "the backend has no backtest data folder (FINVEST_BACKTEST_DIR is not set)",
        )
    _start_detached(
        [
            sys.executable, "-m", "core.backtesting.validation",
            "--strategy", strategy_id,
            "--market", market_name,
            "--backtest-dir", str(Path(BACKTEST_DIR).resolve()),
            "--live-dir", str(Path(DATA_DIR).resolve()),
            "--capital", str(account["start_capital"]),
            "--risk-per-trade", str(account["risk_per_trade_pct"]),
            "--max-positions", str(account["max_positions"]),
            "--max-total-risk", str(account["max_total_risk_pct"]),
            "--max-sector", str(account["max_sector_pct"]),
        ],
        VALIDATION_LOG,
    )
    return {"started": True}


@app.get("/strategies/{strategy_id}/validation")
def validation_progress(strategy_id: str, market: Optional[str] = None,
                        user: dict = Depends(current_user)):
    return door.validation_progress(DATA_DIR, user, strategy_id, market)


class StrategyStatus(BaseModel):
    backtest: Optional[str] = None
    paper: Optional[str] = None
    market: Optional[str] = None


@app.post("/strategies/{strategy_id}/status")
def set_strategy_status(strategy_id: str, body: StrategyStatus,
                        user: dict = Depends(current_user)):
    return door.set_status(
        DATA_DIR, user, strategy_id, backtest=body.backtest, paper=body.paper,
        market_name=body.market,
    )
