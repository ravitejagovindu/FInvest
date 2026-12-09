"""The backend for the Android app: 16 APIs, all data through core.service.api.

POST /jobs/run and POST /accounts/{id}/catch-up also start one script,
scripts.run_pass, in the background.
"""

import hmac
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.service import api as door

from . import computed, settings as settings_module

SETTINGS = settings_module.load()  # refuses to start on a bad setting
DATA_DIR = SETTINGS.data_dir

REPO_ROOT = Path(__file__).resolve().parent.parent
PASS_LOG = "pass.log"  # in the data folder's logs

log = logging.getLogger("backend")


def _error(status, code, message):
    return JSONResponse(status_code=status, content={"code": code, "message": message})


def require_key(x_api_key: Optional[str] = Header(default=None)):
    if x_api_key is None or not hmac.compare_digest(
        x_api_key.encode(), SETTINGS.api_key.encode()
    ):
        raise StarletteHTTPException(401, "a valid X-API-Key header is required")


# The key check exists only when auth is on; with auth off there is no key dependency.
app = FastAPI(
    title="FInvest backend",
    dependencies=[Depends(require_key)] if SETTINGS.auth_enabled else [],
)


@app.exception_handler(door.ServiceError)
async def _service_error(request: Request, exc: door.ServiceError):
    status = 404 if isinstance(exc, door.NotFound) else 409 if isinstance(
        exc, door.Refused) else 422
    return _error(status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def _bad_request(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
    return _error(422, "invalid_request", f"{where}: {first.get('msg', 'invalid request')}")


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException):
    code = {401: "unauthorized", 404: "not_found", 405: "method_not_allowed"}.get(
        exc.status_code, "http_error")
    return _error(exc.status_code, code, str(exc.detail))


@app.exception_handler(Exception)
async def _unexpected(request: Request, exc: Exception):
    log.exception("unexpected error")
    return _error(500, "internal_error", "internal error")


def _account_with_figures(acct):
    account_id = acct["account_id"]
    return computed.account(
        acct,
        door.daily_values(DATA_DIR, account_id),
        door.open_positions(DATA_DIR, account_id),
    )


@app.get("/accounts")
def list_accounts():
    return [_account_with_figures(a) for a in door.list_accounts(DATA_DIR)]


@app.get("/accounts/{account_id}")
def get_account(account_id: str):
    return _account_with_figures(door.get_account(DATA_DIR, account_id))


@app.get("/accounts/{account_id}/values")
def daily_values(account_id: str, since: Optional[str] = None):
    return door.daily_values(DATA_DIR, account_id, since)


@app.get("/accounts/{account_id}/performance")
def performance(account_id: str):
    acct = door.get_account(DATA_DIR, account_id)
    daily = door.daily_values(DATA_DIR, account_id)
    nifty = []
    if daily:
        nifty = door.benchmark(DATA_DIR, daily[0]["date"], daily[-1]["date"])
    return computed.performance(acct, daily, nifty)


@app.get("/accounts/{account_id}/positions")
def positions(account_id: str):
    return [computed.position(p) for p in door.open_positions(DATA_DIR, account_id)]


@app.get("/accounts/{account_id}/trades")
def trades(account_id: str):
    return [computed.trade(t) for t in door.closed_trades(DATA_DIR, account_id)]


@app.get("/accounts/{account_id}/suggestions")
def suggestions(account_id: str):
    return [computed.suggestion(t) for t in door.suggestions(DATA_DIR, account_id)]


@app.get("/strategies")
def strategies():
    return door.strategies(DATA_DIR)


@app.get("/strategies/{strategy_id}")
def get_strategy(strategy_id: str):
    return door.get_strategy(DATA_DIR, strategy_id)


@app.get("/status")
def status():
    return door.data_status(DATA_DIR)


class NewAccount(BaseModel):
    name: str
    mode: str
    start_capital: float
    risk_per_trade_pct: float
    max_positions: int
    max_total_risk_pct: float
    max_sector_pct: float
    strategy_id: str
    start_date: Optional[str] = None


@app.post("/accounts", status_code=201)
def create_account(body: NewAccount):
    if body.mode == "live":  # rejected here, before the door is called
        return _error(409, "live_not_enabled", "live accounts are not enabled")
    created = door.create_account(DATA_DIR, **body.model_dump())
    return _account_with_figures(created)


@app.delete("/accounts/{account_id}")
def delete_account(account_id: str):
    return door.delete_account(DATA_DIR, account_id)


@app.get("/jobs")
def jobs():
    return door.jobs(DATA_DIR)


def _start_pass(account_id=None):
    """Start scripts.run_pass detached, its output appended to logs/pass.log.
    With account_id, the pass catches up that account only."""
    data_dir = Path(DATA_DIR).resolve()
    logs = data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    options = {}
    if os.name == "nt":
        options["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    else:
        options["start_new_session"] = True
    command = [sys.executable, "-m", "scripts.run_pass", "--data-dir", str(data_dir)]
    if account_id is not None:
        command += ["--account", account_id]
    with open(logs / PASS_LOG, "ab") as output:
        subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            close_fds=True,
            **options,
        )


@app.post("/jobs/run", status_code=202)
def run_pass():
    door.run_pass_allowed(DATA_DIR)
    _start_pass()
    return {"started": True}


@app.post("/accounts/{account_id}/catch-up", status_code=202)
def catch_up(account_id: str):
    door.catch_up_allowed(DATA_DIR, account_id)
    _start_pass(account_id)
    return {"started": True}


@app.post("/jobs/clear-stuck")
def clear_stuck():
    return door.clear_stuck_run(DATA_DIR)
