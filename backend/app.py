"""PhishGuard backend v3.1 — FastAPI app with accounts + Tokens.

v3.1 = Backend v3 (same ExtraTrees model, same /predict verdict
contract, same accounts and monthly subscription limits) + Tokens
that actually buy extra scans past the monthly limit.

NEW in v3.1 — POST /predict accepts {"url": ..., "use_token": true}:
a login token is still REQUIRED (401 without/invalid token, as in
v3). When use_token is true, the monthly-limit 429 gate is SKIPPED,
the model runs, monthly usage is NOT incremented, and the response
carries usage unchanged plus "paid_with_token": true. The website
spends 1 token locally (localStorage) only after a successful
token check. When use_token is false/absent, behaviour is exactly
v3: 429 at the limit, successful predictions count toward the
monthly limit. 503 (model not loaded) and 422 (bad URL) are
unchanged. Tokens are a website-side demo balance (localStorage);
the backend does NOT store token balances server-side — it trusts
the website to spend 1 token per token check. No real payment.

Plans (per month): Free 5, Pro 100, Premium 1000.
Early Bird: the first 100 registered users get DOUBLE their limit
(Free 10, Pro 200, Premium 2000) + an Early Bird badge.

Endpoints:
    GET  /              service info (public)
    GET  /health        status + model_loaded + model_version (public)
    POST /auth/signup   {email, password, plan?} -> token + user
    POST /auth/login    {email, password} -> token + user
    GET  /auth/me       Bearer token -> user + plan + usage
    POST /auth/plan     Bearer token, {plan} -> change plan (demo, no payment)
    POST /predict       Bearer token REQUIRED, {url, use_token?} -> verdict + usage

/predict requires a token: missing/invalid token -> 401, and the
model is NOT run. Monthly count >= limit -> 429
("Monthly limit reached for your plan — upgrade to continue"),
and the model is NOT run and the call is NOT counted — UNLESS
use_token is true (see above): then the 429 gate is skipped and
the check is not counted. Otherwise the model runs, the count is
incremented, and the response carries usage: {used, limit,
remaining, plan} plus "paid_with_token".

IMPORTANT — extension: Extension v3.1 sends its login token and
use_token=false by default, so its monthly counting is unchanged
against Backend v3.1. Extension v3 (no token) still gets 401.
Backend v3 stays untouched for extension use.

Passwords: pbkdf2_hmac SHA-256, 200,000 iterations, per-user salt
(see auth.py). Tokens: opaque random tokens in SQLite sessions,
7-day expiry. No real payment is included — POST /auth/plan is a
demo switch; payment (Stripe etc.) is future work.

Usage resets on the 1st of every month (UTC, month = YYYY-MM).

Run:  uvicorn app:app --host 127.0.0.1 --port 8000
"""

import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, HttpUrl

from detector import PhishGuardDetector, SAFE_THRESHOLD, PHISHING_THRESHOLD
from db import DB_PATH, count_users, get_connection, init_db
from auth import (
    PLANS,
    TOKEN_TTL_DAYS,
    current_month,
    hash_password,
    monthly_limit,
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
    version="3.1.0",
)

# CORS: the website calls this API from file:// or 127.0.0.1:8001.
# Local demo setting; restrict allow_origins when hosting publicly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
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
    # True = pay with 1 website Token instead of a monthly check:
    # skip the 429 limit gate and do NOT increment monthly usage.
    # A login (Bearer) token is still required. Default False = v3 behaviour.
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


def _user_public(row) -> dict:
    is_early = bool(row["is_early_bird"])
    limit = monthly_limit(row["plan"], is_early)
    used = _usage_count(row["id"])
    return {
        "id": row["id"],
        "email": row["email"],
        "plan": row["plan"],
        "signup_order": row["signup_order"],
        "is_early_bird": is_early,
        "monthly_limit": limit,
        "used_this_month": used,
        "remaining_this_month": max(0, limit - used),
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
        return dict(user)
    finally:
        conn.close()


# ---------- public endpoints ----------

@app.get("/")
def home():
    return {
        "message": "PhishGuard API is running",
        "status": "active",
        "version": "3.1.0",
        "verdict_tiers": {
            "safe_below": SAFE_THRESHOLD,
            "phishing_at_or_above": PHISHING_THRESHOLD,
        },
        "plans": {
            name: {
                "monthly_limit": limit,
                "early_bird_monthly_limit": limit * 2,
            }
            for name, limit in PLANS.items()
        },
        "early_bird": "First 100 registered users get double their monthly limit.",
        "endpoints": [
            "GET /health",
            "POST /auth/signup",
            "POST /auth/login",
            "GET /auth/me",
            "POST /auth/plan",
            "POST /predict (Bearer token required) — {url, use_token?}; use_token=true skips the monthly limit and is not counted",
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
        "accounts_db": str(DB_PATH),
        "registered_users": count_users(),
    }


# ---------- auth endpoints ----------

@app.post("/auth/signup")
def signup(request: SignupRequest):
    email = request.email.strip().lower()
    plan = request.plan.strip().lower()
    if plan not in PLANS:
        raise HTTPException(status_code=422, detail=f"Unknown plan '{plan}'. Choose free, pro or premium.")
    if len(request.password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters.")
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")
    order = count_users() + 1
    is_early = 1 if order <= 100 else 0
    conn = get_connection()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, plan, created_at, signup_order, is_early_bird)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    email,
                    hash_password(request.password),
                    plan,
                    datetime.now(timezone.utc).isoformat(),
                    order,
                    is_early,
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
    conn = get_connection()
    try:
        conn.execute("UPDATE users SET plan = ? WHERE id = ?", (plan, user["id"]))
        conn.commit()
        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    finally:
        conn.close()
    return {
        "status": "ok",
        "message": f"Plan changed to {plan} (demo switch — no payment was taken).",
        "user": _user_public(updated),
    }


# ---------- prediction (token required, usage counted unless use_token) ----------

@app.post("/predict")
def predict_url(request: Request, body: URLRequest):
    user = _get_user_from_token(request)
    is_early = bool(user["is_early_bird"])
    limit = monthly_limit(user["plan"], is_early)
    used = _usage_count(int(user["id"]))
    # Token check: skip the monthly-limit gate entirely. A login
    # token is still required (checked above); only the *monthly*
    # limit is bypassed, and the check is not counted below.
    if not body.use_token and used >= limit:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Monthly limit reached for your plan — upgrade to continue. "
                f"You have used {used}/{limit} checks this month "
                f"(plan: {user['plan']}{' — Early Bird double limit' if is_early else ''}). "
                f"Usage resets on {next_reset_date()}. "
                f"Tick 'Pay with 1 token' on the Scan page to use a Token instead."
            ),
        )
    if detector is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Model not loaded. Run `python train_model.py` first "
                f"to create {MODEL_FILE}."
                + (f" Load error: {load_error}" if load_error else "")
            ),
        )
    url = str(body.url)
    try:
        result = detector.predict(url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # Count the check only after a successful prediction — and
    # NOT at all for a token check (paid with a Token instead).
    if body.use_token:
        used_after = used
    else:
        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO usage (user_id, month, count) VALUES (?, ?, 1)"
                " ON CONFLICT(user_id, month) DO UPDATE SET count = count + 1",
                (int(user["id"]), current_month()),
            )
            conn.commit()
            used_after = used + 1
        finally:
            conn.close()
    result["paid_with_token"] = bool(body.use_token)
    result["usage"] = {
        "plan": user["plan"],
        "is_early_bird": is_early,
        "used": used_after,
        "limit": limit,
        "remaining": max(0, limit - used_after),
        "month": current_month(),
        "resets_on": next_reset_date(),
    }
    return result
