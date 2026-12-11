"""PhishGuard backend v4.2 — Pakistani manual payments + unified scan tokens.

UNIFIED TOKENS (user correction 2026-12-11): tokens ARE the
subscription allowance. 1 successful scan = 1 token. There is no
separate token balance, no welcome-token pool and no token packs.
    Free     5 tokens/month    Early Bird Free     10
    Pro      100 tokens/month  Early Bird Pro      200  (Rs 799/month)
    Premium  1,000 tokens/month Early Bird Premium 2,000 (Rs 1,499/month)
Early Bird = first 100 registered users, double tokens.

Token rules:
- Signup (Free) starts with 5 tokens (10 Early Bird).
- Admin approval of a Pro payment sets token_balance to exactly
  100 (200 Early Bird); Premium approval sets 1,000 (2,000).
  Renewing the same paid plan also resets to the full allowance
  and extends expiry by 30 days.
- Every successful /predict consumes exactly 1 token, whether
  use_token is true or false (use_token is accepted only for API
  compatibility with older website/extension clients). Failed
  scans (401/422/503) consume nothing. At 0 tokens, /predict
  returns 429 and the model is not run.
- Monthly refill: on the first request in a new calendar month
  (UTC), token_balance refills to the current plan allowance.
  Unused tokens do NOT accumulate.
- Paid plan expiry (30 days): the account falls back to Free and
  token_balance resets to the Free allowance (5, or 10 Early
  Bird). Downgrading to Free does the same immediately.

Pakistani manual payments (unchanged from v4): NayaPay / JazzCash
/ Easypaisa / Raast orders, customer submits TRX ID, duplicate
TRX IDs are blocked, and only admin approval (ADMIN_API_KEY)
activates a paid plan. Account details come only from environment
variables; placeholders mean "not configured" and no fake numbers
are shown. International payment (Polar/Safepay) is NOT integrated
yet; a future webhook can reuse the same order/activation shape.

Hosting: Postgres when DATABASE_URL is set (Neon/Supabase),
SQLite fallback locally. CORS from ALLOWED_ORIGINS. PORT from the
environment (Render). /health reports database type, never the URL.

Endpoints:
    GET  /              service info (public)
    GET  /health        status + model_loaded (public)
    POST /auth/signup   {email, password} -> token + user (starts Free)
    POST /auth/login    {email, password} -> token + user
    GET  /auth/me       Bearer token -> plan, token_balance, token_allowance
    POST /auth/plan     Bearer token, {plan} -> downgrade to Free only (402 for paid)
    GET  /payments/config
    POST /payments/orders            create plan payment order
    GET  /payments/orders            my orders
    POST /payments/orders/{ref}/submit   submit TRX ID
    GET  /admin/payments             X-Admin-Key
    POST /admin/payments/{ref}/approve|reject
    POST /predict       Bearer token REQUIRED, {url, use_token?}
                        1 successful scan = 1 token

Passwords: PBKDF2-HMAC-SHA256, 200,000 iterations, per-user salt.
Sessions: opaque tokens, 7-day expiry.

Run:  uvicorn app:app --host 127.0.0.1 --port 8000
"""

import os
import re
from datetime import datetime, timedelta, timezone
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

from detector import PhishGuardDetector, SAFE_THRESHOLD, PHISHING_THRESHOLD
from db import DB_LABEL, DB_TYPE, count_users, get_connection, init_db
from auth import (
    PLANS,
    PLAN_PRICES_PKR,
    PAYMENT_METHODS,
    PAID_PLAN_DAYS,
    effective_plan,
    TOKEN_TTL_DAYS,
    current_month,
    hash_password,
    monthly_limit,
    token_allowance,
    new_token,
    next_reset_date,
    token_expiry,
    verify_password,
)

BASE_DIR = Path(__file__).resolve().parent
MODEL_FILE = BASE_DIR / "models" / "phishing_model.joblib"

app = FastAPI(
    title="PhishGuard API",
    description="Phishing URL detection with accounts — Safe / Suspicious / Phishing",
    version="4.2.0",
)

# CORS — who may call this API from a browser.
# Set ALLOWED_ORIGINS in the environment (Render dashboard) to
# your live website only, e.g.:
#   ALLOWED_ORIGINS=https://phishguard.netlify.app
# Comma-separated for more than one site. If it is not set, only
# local development is allowed — never "*" on a public server:
# "*" would let any website on the internet call your API.
_DEFAULT_ORIGINS = "http://127.0.0.1:8000,http://127.0.0.1:8002"
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

detector: PhishGuardDetector | None = None
load_error: str | None = None
try:
    detector = PhishGuardDetector(MODEL_FILE)
except Exception as exc:  # model not trained yet — /health reports it
    load_error = str(exc)

init_db()


# ---------- request bodies ----------

class URLRequest(BaseModel):
    url: HttpUrl
    # Accepted for API compatibility only. In v4.1 every successful
    # scan consumes exactly 1 unified subscription token, whether
    # use_token is true or false. A login (Bearer) token is required.
    use_token: bool = False


class SignupRequest(BaseModel):
    email: str
    password: str
    plan: str = "free"


class LoginRequest(BaseModel):
    email: str
    password: str


class PlanRequest(BaseModel):
    plan: str


class OrderRequest(BaseModel):
    order_type: str = "plan"  # only "plan" in v4.1 (no token packs)
    plan: str | None = None
    token_amount: int | None = None
    method: str = "nayapay"


class SubmitPaymentRequest(BaseModel):
    trx_id: str
    sender_name: str = ""
    sender_number: str = ""


class RejectRequest(BaseModel):
    reason: str = ""


# ---------- helpers ----------

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _usage_count(user_id: int) -> int:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT count FROM usage WHERE user_id = ? AND month = ?",
            (user_id, current_month()),
        ).fetchone()
        return int(row["count"]) if row else 0
    finally:
        conn.close()


def _row_get(row, key, default=None):
    try:
        return row[key]
    except Exception:
        return default


def _normalize_user(row) -> dict:
    """Apply unified-token rules lazily and return a fresh user dict.

    - Expired paid plan -> stored plan becomes Free, expiry cleared,
      token_balance resets to Free allowance (5 / Early Bird 10).
    - New calendar month (or token_month missing, e.g. migrated
      v4 account) -> token_balance refills to current plan
      allowance; unused tokens do not accumulate.
    - Balance is capped at the allowance (migrated separate-token
      balances above the allowance are capped, never carried over).
    """
    user = dict(row)
    is_early = bool(user["is_early_bird"])
    stored = user["plan"]
    eff = effective_plan(stored, user.get("plan_expires_at"))
    allowance = token_allowance(eff, is_early)
    balance = int(user.get("token_balance") or 0)
    month = current_month()
    updates = {}
    if stored in ("pro", "premium") and eff == "free":
        # Paid plan expired (or legacy paid plan with no expiry).
        updates["plan"] = "free"
        updates["plan_expires_at"] = None
        updates["token_balance"] = allowance
        updates["token_month"] = month
    elif user.get("token_month") != month:
        updates["token_balance"] = allowance
        updates["token_month"] = month
    elif balance > allowance:
        updates["token_balance"] = allowance
    elif balance < 0:
        updates["token_balance"] = 0
    if not updates:
        return user
    conn = get_connection()
    try:
        assignments = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE users SET {assignments} WHERE id = ?",
                     (*updates.values(), int(user["id"])))
        conn.commit()
        fresh = conn.execute("SELECT * FROM users WHERE id = ?", (int(user["id"]),)).fetchone()
        return dict(fresh)
    finally:
        conn.close()


def _user_public(row) -> dict:
    user = _normalize_user(row)
    is_early = bool(user["is_early_bird"])
    eff = effective_plan(user["plan"], user.get("plan_expires_at"))
    allowance = token_allowance(eff, is_early)
    balance = max(0, min(int(user.get("token_balance") or 0), allowance))
    return {
        "id": user["id"],
        "email": user["email"],
        "plan": eff,
        "stored_plan": user["plan"],
        "plan_expires_at": user.get("plan_expires_at"),
        "token_balance": balance,
        "token_allowance": allowance,
        "tokens_used_this_month": allowance - balance,
        "signup_order": user["signup_order"],
        "is_early_bird": is_early,
        "early_bird": is_early,
        # Compatibility aliases: monthly_limit/used/remaining are
        # the same numbers as token allowance/used/balance in v4.1.
        "monthly_limit": allowance,
        "used_this_month": allowance - balance,
        "remaining_this_month": balance,
        "month": current_month(),
        "resets_on": next_reset_date(),
    }


def _create_session(user_id: int) -> str:
    token = new_token()
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user_id, token_expiry().isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def _get_user_from_token(request: Request) -> dict:
    """Return the user row for a valid Bearer token, else raise 401."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Login required — send your token as 'Authorization: Bearer <token>'.",
        )
    token = auth[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Login required — empty token.")
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token = ?", (token,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Login required — invalid token. Please log in again.")
        expires = datetime.fromisoformat(row["expires_at"])
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires < datetime.now(timezone.utc):
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            raise HTTPException(status_code=401, detail="Your session has expired — please log in again.")
        user = conn.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
        if user is None:
            raise HTTPException(status_code=401, detail="Login required — user not found.")
        return _normalize_user(user)
    finally:
        conn.close()


# ---------- public endpoints ----------

@app.get("/")
def home():
    return {
        "message": "PhishGuard API is running",
        "status": "active",
        "version": "4.2.0",
        "verdict_tiers": {
            "safe_below": SAFE_THRESHOLD,
            "phishing_at_or_above": PHISHING_THRESHOLD,
        },
        "plans": {
            name: {
                "tokens_per_month": limit,
                "early_bird_tokens_per_month": limit * 2,
                "monthly_limit": limit,
                "early_bird_monthly_limit": limit * 2,
            }
            for name, limit in PLANS.items()
        },
        "tokens": "Unified subscription tokens: 1 successful scan = 1 token. Free 5, Pro 100, Premium 1000 per month; Early Bird double. No token packs.",
        "early_bird": "First 100 registered users get double tokens.",
        "prices_pkr_per_month": {"free": 0, **PLAN_PRICES_PKR},
        "payment_methods_pk": list(PAYMENT_METHODS),
        "international_payments": "not integrated yet (Polar planned later)",
        "endpoints": [
            "GET /health",
            "POST /auth/signup",
            "POST /auth/login",
            "GET /auth/me",
            "POST /auth/plan (downgrade to Free only; paid upgrade via payment order)",
            "GET /payments/config", "POST /payments/orders", "GET /payments/orders",
            "POST /payments/orders/{order_ref}/submit",
            "GET /admin/payments (X-Admin-Key)", "POST /admin/payments/{order_ref}/approve|reject",
            "POST /predict (Bearer token required) — {url, use_token?}; 1 successful scan = 1 token",
        ],
    }


@app.get("/health")
def health():
    return {
        "status": "healthy" if detector is not None else "model_not_loaded",
        "model_loaded": detector is not None,
        "model_version": detector.model_version if detector else None,
        "model_name": detector.model_name if detector else None,
        "model_file": str(MODEL_FILE),
        "load_error": load_error,
        "database": DB_TYPE,
        "accounts_db": DB_LABEL,
        "registered_users": count_users(),
    }


# ---------- auth endpoints ----------

@app.post("/auth/signup")
def signup(request: SignupRequest):
    email = request.email.strip().lower()
    # v4.1: everyone starts Free with 5 tokens (10 Early Bird). Paid plans activate only after an
    # approved manual payment — signup plan choice cannot grant Pro.
    plan = "free"
    if len(request.password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters.")
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")
    order = count_users() + 1
    is_early = 1 if order <= 100 else 0
    starting_tokens = token_allowance("free", bool(is_early))  # 5, Early Bird 10
    conn = get_connection()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, plan, created_at, signup_order, is_early_bird, token_balance, token_month)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    email,
                    hash_password(request.password),
                    plan,
                    datetime.now(timezone.utc).isoformat(),
                    order,
                    is_early,
                    starting_tokens,
                    current_month(),
                ),
            )
            conn.commit()
        except Exception:
            raise HTTPException(status_code=409, detail="That email is already registered. Log in instead.")
        user_id = cur.lastrowid
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    token = _create_session(user_id)
    return {
        "status": "ok",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": _user_public(user),
    }


@app.post("/auth/login")
def login(request: LoginRequest):
    email = request.email.strip().lower()
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    if user is None or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    token = _create_session(int(user["id"]))
    return {
        "status": "ok",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": _user_public(user),
    }


@app.get("/auth/me")
def me(request: Request):
    user = _get_user_from_token(request)
    return {"status": "ok", "user": _user_public(user)}


@app.post("/auth/plan")
def change_plan(request: Request, body: PlanRequest):
    user = _get_user_from_token(request)
    plan = body.plan.strip().lower()
    if plan not in PLANS:
        raise HTTPException(status_code=422, detail=f"Unknown plan '{plan}'. Choose free, pro or premium.")
    if plan != "free":
        raise HTTPException(status_code=402, detail=f"{plan.title()} costs Rs {PLAN_PRICES_PKR[plan]}/month. Create a payment order on the Pricing page and pay via NayaPay/JazzCash/Easypaisa/Raast; the plan activates after admin approval. Free self-upgrade is disabled in v4.1.")
    conn = get_connection()
    try:
        free_tokens = token_allowance("free", bool(user["is_early_bird"]))
        conn.execute(
            "UPDATE users SET plan = 'free', plan_expires_at = NULL, token_balance = ?, token_month = ? WHERE id = ?",
            (free_tokens, current_month(), user["id"]),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    finally:
        conn.close()
    return {
        "status": "ok",
        "message": "Downgraded to Free. Token balance reset to the Free allowance.",
        "user": _user_public(updated),
    }


# ---------- prediction (login required; 1 successful scan = 1 token) ----------

@app.post("/predict")
def predict_url(request: Request, body: URLRequest):
    user = _get_user_from_token(request)  # normalized: refill/expiry applied
    is_early = bool(user["is_early_bird"])
    eff_plan = effective_plan(user["plan"], user.get("plan_expires_at"))
    allowance = token_allowance(eff_plan, is_early)
    balance = int(user.get("token_balance") or 0)
    if detector is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Model not loaded. Run `python train_model.py` first "
                f"to create {MODEL_FILE}."
                + (f" Load error: {load_error}" if load_error else "")
            ),
        )
    if balance < 1:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Tokens finished — upgrade or wait for refill. "
                f"Your {eff_plan} plan"
                f"{' (Early Bird double tokens)' if is_early else ''} "
                f"gives {allowance} tokens/month and you have 0 left. "
                f"Tokens refill on {next_reset_date()}, or upgrade on the Pricing page "
                f"(Pro Rs 799 = 100 tokens, Premium Rs 1,499 = 1,000 tokens; Early Bird double)."
            ),
        )
    url = str(body.url)
    try:
        result = detector.predict(url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        # JSON detail (with CORS headers via HTTPException handling)
        # instead of a bare 500 text page. No token is charged.
        raise HTTPException(
            status_code=500,
            detail="Scan failed on the server. Your token was not charged; please try again.",
        ) from exc
    # Consume exactly 1 token only after a successful prediction,
    # regardless of use_token (API compatibility). Atomic guard so
    # two simultaneous scans cannot spend the same last token.
    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE users SET token_balance = token_balance - 1 WHERE id = ? AND token_balance >= 1",
            (int(user["id"]),),
        )
        if getattr(cur, "rowcount", 1) == 0:
            conn.rollback()
            raise HTTPException(status_code=429, detail="Tokens finished — upgrade or wait for refill.")
        # Keep usage table as a scan counter for history; the
        # authoritative remaining number is token_balance.
        conn.execute(
            "INSERT INTO usage (user_id, month, count) VALUES (?, ?, 1)"
            " ON CONFLICT(user_id, month) DO UPDATE SET count = usage.count + 1",
            (int(user["id"]), current_month()),
        )
        conn.commit()
        row = conn.execute("SELECT token_balance FROM users WHERE id = ?", (int(user["id"]),)).fetchone()
        balance_after = int(row["token_balance"])
    except HTTPException:
        raise
    except Exception as exc:
        # Roll back so a failed scan never charges a token, and
        # return JSON detail with CORS headers instead of bare 500.
        try:
            conn.rollback()
        except Exception:
            pass
        raise HTTPException(
            status_code=500,
            detail="Scan failed on the server. Your token was not charged; please try again.",
        ) from exc
    finally:
        conn.close()
    result["paid_with_token"] = True
    result["token_balance"] = balance_after
    result["token_allowance"] = allowance
    result["usage"] = {
        "plan": eff_plan,
        "plan_expires_at": user.get("plan_expires_at"),
        "token_balance": balance_after,
        "token_allowance": allowance,
        "is_early_bird": is_early,
        "used": allowance - balance_after,
        "limit": allowance,
        "remaining": balance_after,
        "month": current_month(),
        "resets_on": next_reset_date(),
    }
    return result


# ---------- Pakistani manual payments (v4.2) ----------
# Account details come ONLY from environment variables set by the
# owner in Render (or locally). Placeholders mean "not configured":
# the API then reports configured=false and never shows fake numbers.
#   PAYMENT_ACCOUNT_TITLE, PAYMENT_NAYAPAY_ACCOUNT,
#   PAYMENT_JAZZCASH_ACCOUNT, PAYMENT_EASYPAISA_ACCOUNT,
#   PAYMENT_RAAST_IBAN, ADMIN_API_KEY
# International (Polar/Paddle/Safepay) is NOT integrated in v4.1.
# Later, a Polar webhook can create/approve the same payment-order
# shape (method="polar") and reuse the activation logic below.

def _payment_accounts() -> dict:
    raw = {
        "nayapay": os.environ.get("PAYMENT_NAYAPAY_ACCOUNT", "YOUR_NAYAPAY_NUMBER_HERE"),
        "jazzcash": os.environ.get("PAYMENT_JAZZCASH_ACCOUNT", "YOUR_JAZZCASH_NUMBER_HERE"),
        "easypaisa": os.environ.get("PAYMENT_EASYPAISA_ACCOUNT", "YOUR_EASYPAISA_NUMBER_HERE"),
        "raast": os.environ.get("PAYMENT_RAAST_IBAN", "YOUR_RAAST_IBAN_HERE"),
    }
    title = os.environ.get("PAYMENT_ACCOUNT_TITLE", "YOUR_ACCOUNT_TITLE_HERE")
    out = {}
    for method, account in raw.items():
        account = (account or "").strip()
        configured = bool(account) and "YOUR_" not in account and "_HERE" not in account
        out[method] = {
            "method": method,
            "configured": configured,
            "account": account if configured else None,
            "account_title": title if configured and "YOUR_" not in title else None,
        }
    return out


def _order_public(row) -> dict:
    keys = ["order_ref", "order_type", "plan", "token_amount", "amount_pkr",
            "method", "trx_id", "sender_name", "sender_number", "status",
            "reject_reason", "created_at", "submitted_at", "approved_at", "expires_at"]
    return {k: _row_get(row, k) for k in keys}


def _expire_old_orders(conn):
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE payments SET status = 'expired' WHERE status = 'pending' AND expires_at < ?",
        (now,),
    )


def _require_admin(request: Request):
    expected = (os.environ.get("ADMIN_API_KEY") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Admin payments are disabled: set ADMIN_API_KEY in Render environment variables first.")
    provided = request.headers.get("X-Admin-Key", "")
    if not provided or not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid admin key.")


@app.get("/payments/config")
def payments_config():
    accounts = _payment_accounts()
    return {
        "status": "ok",
        "currency": "PKR",
        "prices_pkr_per_month": {"free": 0, **PLAN_PRICES_PKR},
        "token_allowances": {
            name: {"tokens": limit, "early_bird_tokens": limit * 2}
            for name, limit in PLANS.items()
        },
        "methods": accounts,
        "any_configured": any(v["configured"] for v in accounts.values()),
        "note": "Manual Pakistani payment: send exact amount, submit TRX ID, admin verifies in the wallet/bank app and approves. International payment is not integrated yet.",
    }


@app.post("/payments/orders")
def create_order(request: Request, body: OrderRequest):
    user = _get_user_from_token(request)
    method = body.method.strip().lower()
    if method not in PAYMENT_METHODS:
        raise HTTPException(status_code=422, detail="Choose nayapay, jazzcash, easypaisa or raast.")
    if body.order_type != "plan":
        raise HTTPException(
            status_code=422,
            detail="Token packs were removed in v4.1. Tokens are your subscription allowance: Free 5, Pro 100, Premium 1,000 per month (Early Bird double). Choose a plan order instead.",
        )
    plan = (body.plan or "").strip().lower()
    if plan not in PLAN_PRICES_PKR:
        raise HTTPException(status_code=422, detail="Choose pro (Rs 799, 100 tokens) or premium (Rs 1,499, 1,000 tokens).")
    amount = PLAN_PRICES_PKR[plan]
    # token_amount records the allowance this plan grants (Early
    # Bird double) for the order history; approval sets the
    # balance to exactly this allowance.
    token_amount = token_allowance(plan, bool(user["is_early_bird"]))
    now = datetime.now(timezone.utc)
    ref = "PG-" + secrets.token_hex(4).upper()
    conn = get_connection()
    try:
        _expire_old_orders(conn)
        conn.execute(
            "INSERT INTO payments (order_ref, user_id, order_type, plan, token_amount,"
            " amount_pkr, method, status, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (ref, int(user["id"]), body.order_type, plan, token_amount, amount,
             method, now.isoformat(), (now + timedelta(hours=48)).isoformat()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (ref,)).fetchone()
    finally:
        conn.close()
    account = _payment_accounts()[method]
    return {"status": "ok", "order": _order_public(row), "pay_to": account,
            "instructions": (
                f"Send exactly Rs {amount} via {method} to the configured account, "
                f"write order reference {ref} in the payment note if possible, "
                "then submit your TRX ID here. Your plan and its tokens activate only after admin approval."
                if account["configured"] else
                "Payment details are not configured yet by the owner. Do not send money to any number shown elsewhere; contact support."
            )}


@app.get("/payments/orders")
def my_orders(request: Request):
    user = _get_user_from_token(request)
    conn = get_connection()
    try:
        _expire_old_orders(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT * FROM payments WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (int(user["id"]),),
        ).fetchall()
    finally:
        conn.close()
    return {"status": "ok", "orders": [_order_public(r) for r in rows]}


@app.post("/payments/orders/{order_ref}/submit")
def submit_order(order_ref: str, request: Request, body: SubmitPaymentRequest):
    user = _get_user_from_token(request)
    trx = body.trx_id.strip()
    if len(trx) < 4:
        raise HTTPException(status_code=422, detail="Enter the transaction ID (TRX ID) from your wallet/bank app.")
    conn = get_connection()
    try:
        _expire_old_orders(conn)
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
        if row is None or int(row["user_id"]) != int(user["id"]):
            raise HTTPException(status_code=404, detail="Payment order not found.")
        if row["status"] != "pending":
            raise HTTPException(status_code=409, detail=f"Order is {row['status']}, it cannot be submitted again.")
        dup = conn.execute("SELECT order_ref FROM payments WHERE trx_id = ?", (trx,)).fetchone()
        if dup is not None:
            raise HTTPException(status_code=409, detail="This TRX ID has already been used for another order. Each transaction can be used only once.")
        try:
            conn.execute(
                "UPDATE payments SET trx_id = ?, sender_name = ?, sender_number = ?,"
                " status = 'submitted', submitted_at = ? WHERE order_ref = ?",
                (trx, body.sender_name.strip(), body.sender_number.strip(),
                 datetime.now(timezone.utc).isoformat(), order_ref),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise HTTPException(status_code=409, detail="This TRX ID has already been used.")
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
    finally:
        conn.close()
    return {"status": "ok", "order": _order_public(row),
            "message": "Submitted. Admin will verify amount + TRX ID in the wallet/bank app, then approve."}


@app.get("/admin/payments")
def admin_list_payments(request: Request, status: str = "submitted"):
    _require_admin(request)
    conn = get_connection()
    try:
        _expire_old_orders(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT p.*, u.email AS user_email FROM payments p JOIN users u ON u.id = p.user_id"
            " WHERE p.status = ? ORDER BY p.id DESC LIMIT 100",
            (status,),
        ).fetchall()
    finally:
        conn.close()
    orders = []
    for r in rows:
        o = _order_public(r)
        o["user_email"] = _row_get(r, "user_email")
        orders.append(o)
    return {"status": "ok", "orders": orders}


@app.post("/admin/payments/{order_ref}/approve")
def admin_approve(order_ref: str, request: Request):
    _require_admin(request)
    now = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        _expire_old_orders(conn)
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Payment order not found.")
        if row["status"] != "submitted":
            raise HTTPException(status_code=409, detail=f"Only submitted orders can be approved; this order is {row['status']}.")
        user = conn.execute("SELECT * FROM users WHERE id = ?", (int(row["user_id"]),)).fetchone()
        if row["order_type"] != "plan":
            raise HTTPException(status_code=409, detail="Legacy token-pack orders cannot be approved in v4.1; tokens are the subscription allowance now. Reject this order and ask the user to buy a plan.")
        if True:
            base = now
            current_exp = _row_get(user, "plan_expires_at")
            if user["plan"] == row["plan"] and current_exp:
                try:
                    exp = datetime.fromisoformat(str(current_exp))
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                    if exp > now:
                        base = exp
                except Exception:
                    pass
            new_exp = (base + timedelta(days=PAID_PLAN_DAYS)).isoformat()
            granted = token_allowance(row["plan"], bool(user["is_early_bird"]))
            conn.execute(
                "UPDATE users SET plan = ?, plan_expires_at = ?, token_balance = ?, token_month = ? WHERE id = ?",
                (row["plan"], new_exp, granted, current_month(), int(row["user_id"])),
            )
        conn.execute("UPDATE payments SET status = 'approved', approved_at = ? WHERE order_ref = ?",
                     (now.isoformat(), order_ref))
        conn.commit()
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (int(row["user_id"]),)).fetchone()
    finally:
        conn.close()
    return {"status": "ok", "order": _order_public(row), "user": _user_public(updated)}


@app.post("/admin/payments/{order_ref}/reject")
def admin_reject(order_ref: str, request: Request, body: RejectRequest):
    _require_admin(request)
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Payment order not found.")
        if row["status"] not in ("pending", "submitted"):
            raise HTTPException(status_code=409, detail=f"Order is {row['status']}, it cannot be rejected.")
        conn.execute("UPDATE payments SET status = 'rejected', reject_reason = ? WHERE order_ref = ?",
                     (body.reason.strip() or "Payment could not be verified.", order_ref))
        conn.commit()
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
    finally:
        conn.close()
    return {"status": "ok", "order": _order_public(row)}
