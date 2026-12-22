"""PhishGuard backend v4.7.1 — Brevo verified-Gmail sender
(free, no domain needed) or Resend, 6-digit email confirmation code,
password reset,
admin TOTP 2FA, optional Redis rate limiting and Postgres RLS,
on top of v4.5 (Google login, Turnstile, manual NayaPay payments,
unified scan tokens). Every v4.6 feature is env-gated: with none
of the new env vars set, behaviour is exactly v4.5.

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
    POST /auth/google   {id_token} -> token + user (Continue with Google)
    GET  /auth/config   which optional features are configured (booleans only)
    POST /auth/verify-code         {email, code} -> token + user
    POST /auth/resend-code         {email} (enumeration-safe)
    POST /auth/verify-email        {token} (legacy v4.6 link, still honoured)
    POST /auth/resend-verification {email} (legacy name; sends a code)
    POST /auth/forgot-password     {email} (enumeration-safe)
    POST /auth/reset-password      {token, new_password}
    GET  /auth/me       Bearer token -> plan, token_balance, token_allowance
    POST /auth/plan     Bearer token, {plan} -> downgrade to Free only (402 for paid)
    GET  /payments/config
    POST /payments/orders            create plan payment order
    GET  /payments/orders            my orders
    POST /payments/orders/{ref}/submit   submit TRX ID
    GET  /admin/payments             X-Admin-Key
    GET  /admin/users                X-Admin-Key (no passwords, ever)
    GET  /admin/audit-log            X-Admin-Key (admin action history)
    POST /admin/payments/{ref}/approve|reject
    POST /predict       Bearer token REQUIRED, {url, use_token?}
                        1 successful scan = 1 token

Passwords: PBKDF2-HMAC-SHA256, 200,000 iterations, per-user salt.
Sessions: opaque tokens, 7-day expiry.
Email (v4.7.1): Brevo transactional API with a verified Gmail
sender (free, no domain) when BREVO_API_KEY + EMAIL_FROM_ADDRESS
are set, or Resend when RESEND_API_KEY is set. EMAIL_PROVIDER=
brevo|resend forces a provider; default is brevo if its key is
set, else resend if its key is set, else unconfigured. New manual
email/password signups then get NO session until they enter the
6-digit confirmation code emailed to them (10-minute expiry, max
5 attempts, 30-second resend cooldown; only a salted PBKDF2 hash
of the code is stored). Password reset (30min single-use link,
SHA-256 hash stored) is unchanged. Existing users are
grandfathered verified; Google accounts are verified, no code.
NOTE: Brevo may rewrite the visible From to an @brevosend.com
address for a verified Gmail sender; replies go to the Gmail
(replyTo). The Resend test sender onboarding@resend.dev can only
email the Resend account owner. Either way, a real second-Gmail
code test is REQUIRED before mandatory codes go public. A verified
own domain later gives a branded sender on both providers.
Admin (v4.6): X-Admin-Key plus, when ADMIN_TOTP_SECRET is set, a
valid X-Admin-TOTP authenticator code. Failed admin auth is
audit-logged (reason only, never the key/code).
Rate limiting (v4.6): Upstash Redis REST when configured, with
automatic fallback to the in-memory limiter on any Redis error —
never unlimited.
RLS (v4.6): user-scoped queries use DATABASE_URL_APP (restricted
role + app.user_id session setting) when set; see rls_setup.sql.

Run:  uvicorn app:app --host 127.0.0.1 --port 8000
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import struct
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, HttpUrl
from starlette.responses import JSONResponse

from detector import PhishGuardDetector, SAFE_THRESHOLD, PHISHING_THRESHOLD
from db import DB_LABEL, DB_TYPE, count_users, get_app_connection, get_connection, init_db, rls_mode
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

# API docs are OFF in production by default (security hardening
# v4.4): /docs, /redoc and /openapi.json return 404 unless the
# owner explicitly sets ENABLE_API_DOCS=true (local dev only).
_ENABLE_DOCS = os.environ.get("ENABLE_API_DOCS", "").strip().lower() in ("1", "true", "yes")
app = FastAPI(
    title="PhishGuard API",
    description="Phishing URL detection with accounts — Safe / Suspicious / Phishing",
    version="4.7.1",
    docs_url="/docs" if _ENABLE_DOCS else None,
    redoc_url="/redoc" if _ENABLE_DOCS else None,
    openapi_url="/openapi.json" if _ENABLE_DOCS else None,
)

# ---------- security headers + request body size cap ----------
# Added BEFORE CORS middleware below so CORS stays outermost and
# its headers are present even on 413/429 error responses.
_MAX_BODY_BYTES = int(os.environ.get("MAX_BODY_BYTES", "16384"))

@app.middleware("http")
async def security_headers_and_body_cap(request: Request, call_next):
    length = request.headers.get("content-length")
    if length:
        try:
            too_big = int(length) > _MAX_BODY_BYTES
        except ValueError:
            too_big = False
        if too_big:
            response = JSONResponse(
                status_code=413,
                content={"detail": "Request body too large."},
            )
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    # This is a JSON API: no scripts/styles/frames of its own.
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return response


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
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)
    plan: str = Field(default="free", max_length=32)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class GoogleLoginRequest(BaseModel):
    # Google Identity Services ID token (JWT). Long but bounded;
    # the 16 KB body cap also applies.
    id_token: str = Field(max_length=8192)


class VerifyEmailRequest(BaseModel):
    token: str = Field(default="", max_length=256)


class VerifyCodeRequest(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=16)


class ResendCodeRequest(BaseModel):
    email: str = Field(default="", max_length=254)
    # Accepted for API compatibility; not enforced (the Website
    # v7.6 code step has no CAPTCHA widget). Rate limiting +
    # cooldown + attempt cap protect these endpoints instead.
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ResendVerificationRequest(BaseModel):
    email: str = Field(default="", max_length=254)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(default="", max_length=254)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ResetPasswordRequest(BaseModel):
    token: str = Field(default="", max_length=256)
    new_password: str = Field(default="", max_length=128)


class PlanRequest(BaseModel):
    plan: str = Field(max_length=32)


class OrderRequest(BaseModel):
    order_type: str = Field(default="plan", max_length=32)  # only "plan" (no token packs)
    plan: str | None = Field(default=None, max_length=32)
    token_amount: int | None = None
    method: str = Field(default="nayapay", max_length=32)


class SubmitPaymentRequest(BaseModel):
    trx_id: str = Field(max_length=64)
    sender_name: str = Field(default="", max_length=100)
    sender_number: str = Field(default="", max_length=32)


class RejectRequest(BaseModel):
    reason: str = Field(default="", max_length=500)


# ---------- helpers ----------

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# ---------- rate limiting (v4.4, Redis option v4.6) ----------
# Default: in-memory sliding window, per client IP (plus email for
# login). Honest limit: counters live in this process only — they
# reset on restart and are per-instance.
# v4.6: when UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN are
# set, counters live in Upstash Redis (shared across instances and
# restarts) via its REST pipeline API — no extra dependency. Keys
# are SHA-256 hashes, so no raw IP/email is stored in Redis. ANY
# Redis error falls back to the in-memory limiter for that request:
# a Redis outage must never mean "unlimited".
# Limits are env-configurable as "count/window_seconds" so tests
# (and the owner) can tune them without code changes:
#   RATE_LIMIT_LOGIN=10/300  RATE_LIMIT_SIGNUP=5/3600
#   RATE_LIMIT_PREDICT=60/60 RATE_LIMIT_ADMIN=30/300
# Defaults are generous for a human/demo (login 10 tries per
# 5 minutes per IP+email stops password guessing without locking
# out a person who mistypes; predict 60/min is far above manual
# checking; signup 5/hour/IP slows fake-account farming).
_RATE_BUCKETS: dict[str, deque] = defaultdict(deque)
_RATE_LOCK = threading.Lock()

def _client_ip(request: Request) -> str:
    # Render sits behind a proxy: the real client is the first
    # X-Forwarded-For entry. Fall back to the socket peer locally.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"

def _rate_limit_backend() -> str:
    if (os.environ.get("UPSTASH_REDIS_REST_URL") or "").strip() and \
            (os.environ.get("UPSTASH_REDIS_REST_TOKEN") or "").strip():
        return "redis"
    return "memory"


def _redis_rate_limit(bucket: str, ip: str, extra: str, count: int, window: int):
    """True if allowed, raises 429 if over, raises on Redis error
    (caller then falls back to the in-memory limiter)."""
    base = (os.environ.get("UPSTASH_REDIS_REST_URL") or "").strip().rstrip("/")
    token = (os.environ.get("UPSTASH_REDIS_REST_TOKEN") or "").strip()
    digest = hashlib.sha256(f"{bucket}:{ip}:{extra}".encode()).hexdigest()[:32]
    key = "pg:rl:" + digest
    body = json.dumps([["INCR", key],
                       ["EXPIRE", key, window, "NX"],
                       ["TTL", key]]).encode()
    req = urllib.request.Request(
        base + "/pipeline", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=3) as resp:
        results = json.loads(resp.read().decode("utf-8", "replace"))
    hits = int(results[0]["result"])
    ttl = int(results[2]["result"])
    if hits > count:
        retry = ttl if ttl > 0 else window
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Please wait {retry} seconds and try again.",
            headers={"Retry-After": str(retry)},
        )
    return True


def _rate_limit(request: Request, bucket: str, env_name: str,
                default_count: int, default_window: int, extra: str = ""):
    raw = os.environ.get(env_name, "").strip()
    count, window = default_count, default_window
    if raw:
        try:
            c, w = raw.split("/", 1)
            count, window = max(1, int(c)), max(1, int(w))
        except Exception:
            pass
    if _rate_limit_backend() == "redis":
        try:
            _redis_rate_limit(bucket, _client_ip(request), extra, count, window)
            return
        except HTTPException:
            raise  # genuine 429 from Redis — not a Redis failure
        except Exception:
            pass  # Redis unreachable/broken: fall back to memory below
    key = f"{bucket}:{_client_ip(request)}:{extra}"
    now = time.monotonic()
    with _RATE_LOCK:
        hits = _RATE_BUCKETS[key]
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= count:
            retry = max(1, int(window - (now - hits[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests. Please wait {retry} seconds and try again.",
                headers={"Retry-After": str(retry)},
            )
        hits.append(now)

# ---------- Cloudflare Turnstile CAPTCHA (v4.4) ----------
# Active only when TURNSTILE_SECRET_KEY is set in the environment
# (Render). When set, signup/login FAIL CLOSED: missing token ->
# 400, invalid/unverifiable token -> 403. When unset, verification
# is skipped so local dev/tests and the pre-Turnstile live site
# keep working — /payments/config reports captcha_configured so
# the owner can confirm it is really on. The secret must NEVER be
# in GitHub/chat; the website only gets the public site key.
_TURNSTILE_VERIFY_URL = os.environ.get(
    "TURNSTILE_VERIFY_URL",
    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
)

def _verify_turnstile(request: Request, token: str | None):
    secret = (os.environ.get("TURNSTILE_SECRET_KEY") or "").strip()
    if not secret:
        return  # CAPTCHA not configured yet — documented in SECURITY.md
    if not token:
        raise HTTPException(status_code=400,
                            detail="CAPTCHA verification is required. Please complete the CAPTCHA and try again.")
    data = urllib.parse.urlencode({
        "secret": secret,
        "response": token,
        "remoteip": _client_ip(request),
    }).encode()
    try:
        req = urllib.request.Request(_TURNSTILE_VERIFY_URL, data=data)
        with urllib.request.urlopen(req, timeout=5) as resp:
            result = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        raise HTTPException(status_code=403,
                            detail="CAPTCHA verification failed. Please try again.")
    if not result.get("success"):
        raise HTTPException(status_code=403,
                            detail="CAPTCHA verification failed. Please try again.")

# ---------- Continue with Google (v4.5) ----------
# Google Identity Services ID-token flow: the browser gets a
# Google-signed ID token and posts it here ONCE. The backend
# verifies it server-side with the google-auth library (signature
# against Google's public keys, audience == GOOGLE_CLIENT_ID,
# issuer, expiry) and then issues PhishGuard's own 7-day session
# token. The Google token is never stored and never used again.
# No client secret is needed for this flow and none is stored.
# GOOGLE_CLIENT_ID is the PUBLIC web client ID (same value as in
# website config.js); it lives in Render Environment so the owner
# can change it without a code edit. Unset -> 503, honest.
# Only email + sub (Google's stable user id) are used. Name and
# profile picture claims are NOT stored.
# GOOGLE_TOKENINFO_URL is a TEST-ONLY override (stub server in the
# test suite, same pattern as TURNSTILE_VERIFY_URL). Leave it
# unset in production so the google-auth library path is used.

def _verify_google_id_token(id_token: str, client_id: str) -> dict:
    """Return verified Google claims or raise HTTPException 401."""
    tokeninfo_url = (os.environ.get("GOOGLE_TOKENINFO_URL") or "").strip()
    if tokeninfo_url:
        # Test stub path: still check audience/issuer/expiry here.
        try:
            url = tokeninfo_url + "?" + urllib.parse.urlencode({"id_token": id_token})
            with urllib.request.urlopen(url, timeout=5) as resp:
                claims = json.loads(resp.read().decode("utf-8", "replace"))
        except Exception:
            raise HTTPException(status_code=401,
                                detail="Google sign-in could not be verified. Please try again.")
        if claims.get("aud") != client_id:
            raise HTTPException(status_code=401,
                                detail="Google sign-in could not be verified. Please try again.")
        if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            raise HTTPException(status_code=401,
                                detail="Google sign-in could not be verified. Please try again.")
        try:
            if int(claims.get("exp") or 0) < int(time.time()):
                raise HTTPException(status_code=401,
                                    detail="Google sign-in expired. Please try again.")
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=401,
                                detail="Google sign-in could not be verified. Please try again.")
        return claims
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
        claims = google_id_token.verify_oauth2_token(
            id_token, google_requests.Request(), client_id)
    except Exception:
        raise HTTPException(status_code=401,
                            detail="Google sign-in could not be verified. Please try again.")
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status_code=401,
                            detail="Google sign-in could not be verified. Please try again.")
    return claims

def _auth_provider(row) -> str:
    """google / password / linked — derived, never exposes google_sub.

    has_password=1 means the user chose a PhishGuard password
    (email signup). Google-created accounts have has_password=0
    and an unusable random hash. Both set -> "linked" (email
    signup first, Google linked later with same verified email).
    """
    has_google = bool(_row_get(row, "google_sub"))
    has_password = _row_get(row, "has_password", 1)
    has_password = True if has_password is None else bool(has_password)
    if has_google and has_password:
        return "linked"
    if has_google:
        return "google"
    return "password"

# ---------- admin audit log (v4.4) ----------
# Records WHO did WHAT to payments/users, never the admin key and
# never password material. detail is a short human string only.
def _audit(conn, request: Request, action: str, order_ref: str | None, detail: str):
    conn.execute(
        "INSERT INTO admin_audit_log (action, order_ref, detail, ip, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (action, order_ref, detail[:500], _client_ip(request),
         datetime.now(timezone.utc).isoformat()),
    )


# ---------- email confirmation code + password reset (v4.7.1) ----------
# Optional, env-gated: active only when an email provider is
# configured (Brevo BREVO_API_KEY+EMAIL_FROM_ADDRESS, or Resend
# RESEND_API_KEY; EMAIL_PROVIDER=brevo|resend forces one)
# (Render Environment, never GitHub/chat). When it is NOT set,
# signup/login behave exactly as v4.5 and the four email endpoints
# return an honest 503. When it IS set:
# - new email/password signups start email_verified=0, get a
#   6-digit confirmation code by email and NO session token;
# - login is refused (403 EMAIL_NOT_VERIFIED) until the correct
#   code is entered via POST /auth/verify-code (which then issues
#   the normal login-shaped session);
# - password reset links live 30 minutes, single-use, and kill
#   every existing session for that user.
# Existing users are grandfathered verified (db.py default 1) and
# Google sign-in counts as verified, so nobody is locked out by
# turning email on. Codes: only a salted PBKDF2 hash is stored
# (email_codes table), 10-minute expiry, max 5 attempts, 30s
# resend cooldown, newest code only. Reset tokens: the raw token
# goes only in the email link; the database stores its SHA-256
# hash, so a database leak does not hand out usable links.
# The legacy v4.6 verify-email link endpoint is still honoured
# for links already sent, but new signups/resends send codes.
# Email-send failures are logged safely (context + provider
# status only — never the code, token, API key or recipient).
# RESEND_API_URL / BREVO_API_URL are test-only overrides (stub
# server, same pattern as TURNSTILE_VERIFY_URL / GOOGLE_TOKENINFO_URL).

_VERIFY_TOKEN_TTL_HOURS = 24
_RESET_TOKEN_TTL_MINUTES = 30
_CODE_TTL_MINUTES = 10
_CODE_MAX_ATTEMPTS = 5
_CODE_RESEND_COOLDOWN_SECONDS = 30
_CODE_PBKDF2_ITERATIONS = 60000

logger = logging.getLogger("phishguard.email")


def _log_email_failure(context: str, exc: Exception):
    """Safe email-failure log: context + error type + provider
    HTTP status only. NEVER logs the confirmation code, reset
    token, API key, recipient address or provider body (which
    could echo request data)."""
    status = getattr(exc, "code", None) or getattr(exc, "status", None)
    logger.warning(
        "email_send_failed context=%s provider=%s error_type=%s provider_status=%s",
        context, _email_provider() or "none", type(exc).__name__, status)


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _email_provider():
    """Selected provider name ("brevo"/"resend") or None.

    EMAIL_PROVIDER=brevo|resend forces that provider. Otherwise
    default: brevo when BREVO_API_KEY is set, else resend when
    RESEND_API_KEY is set, else None (unconfigured). An unknown
    EMAIL_PROVIDER value means unconfigured (fail honest, never
    silently send through the wrong account)."""
    forced = _env("EMAIL_PROVIDER").lower()
    if forced in ("brevo", "resend"):
        return forced
    if forced:
        return None
    if _env("BREVO_API_KEY"):
        return "brevo"
    if _env("RESEND_API_KEY"):
        return "resend"
    return None


def _sender_parts():
    """(sender_name, sender_address) from env.

    Name: EMAIL_FROM_NAME, else the name in EMAIL_FROM
    ("PhishGuard <a@b>"), else "PhishGuard".
    Address: EMAIL_FROM_ADDRESS, else the address parsed from
    EMAIL_FROM (angle-bracket or bare), else ""."""
    raw = _env("EMAIL_FROM")
    name = _env("EMAIL_FROM_NAME")
    address = _env("EMAIL_FROM_ADDRESS")
    if raw:
        m = re.match(r"^\s*(.*?)\s*<([^<>\s]+@[^<>\s]+)>\s*$", raw)
        if m:
            name = name or m.group(1).strip().strip('"')
            address = address or m.group(2).strip()
        elif "@" in raw and " " not in raw:
            address = address or raw
    return (name or "PhishGuard"), address


def _email_configured() -> bool:
    """True only when the selected provider has key + sender.

    Brevo needs BREVO_API_KEY and a verified sender address
    (EMAIL_FROM_ADDRESS, or EMAIL_FROM). Resend needs
    RESEND_API_KEY; its sender falls back to the test sender
    onboarding@resend.dev when EMAIL_FROM is unset (owner-only,
    see docs)."""
    provider = _email_provider()
    if provider == "brevo":
        return bool(_env("BREVO_API_KEY") and _sender_parts()[1])
    if provider == "resend":
        return bool(_env("RESEND_API_KEY"))
    return False


def _site_url() -> str:
    return (os.environ.get("SITE_URL") or
            "https://phishguard-checker.netlify.app").strip().rstrip("/")


def _post_email_json(url: str, body: dict, headers: dict):
    """POST JSON to the provider. Raises on any failure; the
    provider response body is never read into logs/errors."""
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={**headers,
                 "Content-Type": "application/json",
                 "User-Agent": "PhishGuard-Backend/4.7.1"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status >= 400:
                err = RuntimeError(f"email provider returned {resp.status}")
                err.status = resp.status  # for safe logging (status only)
                raise err
            resp.read()
    except urllib.error.HTTPError as exc:
        err = RuntimeError(f"email provider returned {exc.code}")
        err.status = exc.code  # for safe logging (status only)
        raise err from None


def _send_email_brevo(to_email: str, subject: str, html: str, text: str):
    """Brevo transactional email with a verified sender (e.g. a
    Gmail verified in Brevo — free, no domain needed). Brevo may
    rewrite the visible From to an @brevosend.com address; the
    replyTo below makes replies go to the verified Gmail."""
    name, address = _sender_parts()
    url = _env("BREVO_API_URL") or "https://api.brevo.com/v3/smtp/email"
    _post_email_json(url, {
        "sender": {"name": name, "email": address},
        "to": [{"email": to_email}],
        "replyTo": {"name": name, "email": address},
        "subject": subject,
        "htmlContent": html,
        "textContent": text,
    }, {"api-key": _env("BREVO_API_KEY"), "accept": "application/json"})


def _send_email_resend(to_email: str, subject: str, html: str, text: str):
    url = _env("RESEND_API_URL") or "https://api.resend.com/emails"
    sender = _env("EMAIL_FROM") or "PhishGuard <onboarding@resend.dev>"
    _post_email_json(url, {
        "from": sender,
        "to": to_email,
        "subject": subject,
        "html": html,
        "text": text,
    }, {"Authorization": f"Bearer {_env('RESEND_API_KEY')}"})


def _send_email(to_email: str, subject: str, html: str, text: str):
    """Send one email via the selected provider. Raises on failure."""
    provider = _email_provider()
    if provider == "brevo" and _email_configured():
        _send_email_brevo(to_email, subject, html, text)
    elif provider == "resend" and _email_configured():
        _send_email_resend(to_email, subject, html, text)
    else:
        raise RuntimeError("email provider is not configured")


def _create_auth_token(user_id: int, purpose: str, ttl: timedelta) -> str:
    """Store only the token's SHA-256 hash; return the raw token
    (which goes in the email link and nowhere else)."""
    raw = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO auth_tokens (user_id, purpose, token_hash, expires_at, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (int(user_id), purpose,
             hashlib.sha256(raw.encode()).hexdigest(),
             (now + ttl).isoformat(), now.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()
    return raw


def _send_verification_email(user_id: int, email: str):
    raw = _create_auth_token(user_id, "verify_email",
                             timedelta(hours=_VERIFY_TOKEN_TTL_HOURS))
    link = f"{_site_url()}/verify-email.html?token={raw}"
    _send_email(
        email,
        "Verify your PhishGuard email",
        f"<p>Welcome to PhishGuard.</p>"
        f"<p>Please verify your email address by opening this link "
        f"(valid for {_VERIFY_TOKEN_TTL_HOURS} hours, one use only):</p>"
        f'<p><a href="{link}">{link}</a></p>'
        f"<p>If you did not create a PhishGuard account, ignore this email.</p>",
        f"Welcome to PhishGuard.\n\n"
        f"Verify your email address by opening this link "
        f"(valid for {_VERIFY_TOKEN_TTL_HOURS} hours, one use only):\n{link}\n\n"
        f"If you did not create a PhishGuard account, ignore this email.",
    )


def _hash_confirmation_code(code: str, salt_hex: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", code.encode(), bytes.fromhex(salt_hex),
        _CODE_PBKDF2_ITERATIONS).hex()


def _issue_confirmation_code(user_id: int, email: str,
                             enforce_cooldown: bool = False) -> bool:
    """Create + email a fresh 6-digit code. Returns True if a new
    code was emailed. With enforce_cooldown, returns False (and
    sends nothing) when the previous code was issued <30s ago —
    the caller still answers with the same generic message, so
    this leaks nothing about whether the account exists.
    Only the newest code works: older unused codes are
    invalidated. The raw code exists only in the email."""
    now = datetime.now(timezone.utc)
    conn = get_connection()
    try:
        latest = conn.execute(
            "SELECT created_at FROM email_codes WHERE user_id = ?"
            " ORDER BY id DESC LIMIT 1", (int(user_id),)).fetchone()
        if enforce_cooldown and latest is not None:
            try:
                created = datetime.fromisoformat(str(latest["created_at"]))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if (now - created).total_seconds() < _CODE_RESEND_COOLDOWN_SECONDS:
                    return False
            except Exception:
                pass
        code = f"{secrets.randbelow(1000000):06d}"
        salt_hex = secrets.token_hex(16)
        conn.execute(
            "UPDATE email_codes SET used_at = ?"
            " WHERE user_id = ? AND used_at IS NULL",
            (now.isoformat(), int(user_id)))
        cur = conn.execute(
            "INSERT INTO email_codes"
            " (user_id, code_hash, code_salt, expires_at, attempts, created_at)"
            " VALUES (?, ?, ?, ?, 0, ?)",
            (int(user_id), _hash_confirmation_code(code, salt_hex), salt_hex,
             (now + timedelta(minutes=_CODE_TTL_MINUTES)).isoformat(),
             now.isoformat()))
        code_id = cur.lastrowid
        conn.commit()
    finally:
        conn.close()
    try:
        _send_email(
            email,
            "Your PhishGuard confirmation code",
            f"<p>Welcome to PhishGuard.</p>"
            f"<p>Your 6-digit confirmation code is:</p>"
            f"<p style=\"font-size:28px;letter-spacing:6px\"><b>{code}</b></p>"
            f"<p>Enter it on the PhishGuard sign-up page within "
            f"{_CODE_TTL_MINUTES} minutes to finish creating your account. "
            f"Never share this code with anyone.</p>"
            f"<p>If you did not create a PhishGuard account, ignore this email.</p>",
            f"Welcome to PhishGuard.\n\n"
            f"Your 6-digit confirmation code is: {code}\n\n"
            f"Enter it on the PhishGuard sign-up page within "
            f"{_CODE_TTL_MINUTES} minutes to finish creating your account. "
            f"Never share this code with anyone.\n\n"
            f"If you did not create a PhishGuard account, ignore this email.",
        )
    except Exception:
        # The user never saw this code: invalidate it so no unknown
        # valid code is left floating. created_at stays, so the
        # resend cooldown still applies.
        try:
            conn = get_connection()
            try:
                if code_id is not None:
                    conn.execute(
                        "UPDATE email_codes SET used_at = ? WHERE id = ?",
                        (datetime.now(timezone.utc).isoformat(), int(code_id)))
                else:  # Postgres wrapper returns lastrowid only for users/payments
                    conn.execute(
                        "UPDATE email_codes SET used_at = ?"
                        " WHERE user_id = ? AND used_at IS NULL",
                        (datetime.now(timezone.utc).isoformat(), int(user_id)))
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass
        raise
    return True


def _invalidate_confirmation_codes(conn, user_id: int):
    conn.execute(
        "UPDATE email_codes SET used_at = ?"
        " WHERE user_id = ? AND used_at IS NULL",
        (datetime.now(timezone.utc).isoformat(), int(user_id)))


def _send_reset_email(user_id: int, email: str):
    raw = _create_auth_token(user_id, "reset_password",
                             timedelta(minutes=_RESET_TOKEN_TTL_MINUTES))
    link = f"{_site_url()}/reset-password.html?token={raw}"
    _send_email(
        email,
        "Reset your PhishGuard password",
        f"<p>Someone asked to reset the password for this PhishGuard account.</p>"
        f"<p>Open this link to choose a new password "
        f"(valid for {_RESET_TOKEN_TTL_MINUTES} minutes, one use only):</p>"
        f'<p><a href="{link}">{link}</a></p>'
        f"<p>If this was not you, ignore this email — your password stays unchanged.</p>",
        f"Someone asked to reset the password for this PhishGuard account.\n\n"
        f"Open this link to choose a new password "
        f"(valid for {_RESET_TOKEN_TTL_MINUTES} minutes, one use only):\n{link}\n\n"
        f"If this was not you, ignore this email — your password stays unchanged.",
    )


def _consume_auth_token(conn, raw_token: str, purpose: str):
    """Validate + single-use-consume a token inside the caller's
    transaction. Returns the token row, or None if the token is
    missing/invalid/expired/already used. The conditional UPDATE
    (used_at IS NULL) makes double-use lose the race."""
    raw = (raw_token or "").strip()
    if not raw:
        return None
    digest = hashlib.sha256(raw.encode()).hexdigest()
    row = conn.execute(
        "SELECT * FROM auth_tokens WHERE token_hash = ? AND purpose = ?",
        (digest, purpose),
    ).fetchone()
    if row is None or _row_get(row, "used_at"):
        return None
    try:
        expires = datetime.fromisoformat(str(row["expires_at"]))
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
    except Exception:
        return None
    if expires < datetime.now(timezone.utc):
        return None
    cur = conn.execute(
        "UPDATE auth_tokens SET used_at = ? WHERE id = ? AND used_at IS NULL",
        (datetime.now(timezone.utc).isoformat(), int(row["id"])),
    )
    if getattr(cur, "rowcount", 1) == 0:
        return None
    return row


def _require_email_configured():
    if not _email_configured():
        raise HTTPException(
            status_code=503,
            detail="Email is not configured yet. Ask the owner to set BREVO_API_KEY + EMAIL_FROM_ADDRESS (or RESEND_API_KEY) in Render environment variables.")


# ---------- feature config flags (v4.6) ----------
# Booleans/labels only — never a key, secret or URL with a password.
def _config_flags() -> dict:
    return {
        "email_configured": _email_configured(),
        "email_provider": _email_provider() if _email_configured() else None,
        "confirmation_code_required": _email_configured(),
        "confirmation_code_expires_in_minutes": _CODE_TTL_MINUTES,
        "google_login_configured": bool((os.environ.get("GOOGLE_CLIENT_ID") or "").strip()),
        "captcha_configured": bool((os.environ.get("TURNSTILE_SECRET_KEY") or "").strip()),
        "admin_2fa_configured": bool((os.environ.get("ADMIN_TOTP_SECRET") or "").strip()),
        "rate_limit_backend": _rate_limit_backend(),
        "rls_mode": rls_mode(),
    }


# ---------- admin TOTP two-factor (v4.6) ----------
# Standard RFC 6238 TOTP (SHA-1, 30-second step, 6 digits, +/-1
# step for clock skew) using only the standard library — the same
# codes Google Authenticator / Authy / 1Password generate. Active
# only when ADMIN_TOTP_SECRET (base32, see generate_admin_totp.py)
# is set in Render Environment; then every admin call needs BOTH
# X-Admin-Key and a valid X-Admin-TOTP code.

def _valid_totp(code: str, secret_b32: str) -> bool:
    provided = (code or "").strip()
    if len(provided) != 6 or not provided.isdigit():
        return False
    cleaned = re.sub(r"\s+", "", (secret_b32 or "")).upper()
    cleaned += "=" * (-len(cleaned) % 8)
    try:
        key = base64.b32decode(cleaned)
    except Exception:
        return False
    counter = int(time.time()) // 30
    for offset in (-1, 0, 1):
        digest = hmac.new(key, struct.pack(">Q", counter + offset),
                          hashlib.sha1).digest()
        start = digest[-1] & 0x0F
        value = struct.unpack(">I", digest[start:start + 4])[0] & 0x7FFFFFFF
        if secrets.compare_digest(f"{value % 1000000:06d}", provided):
            return True
    return False


def _audit_admin_auth_failed(request: Request, reason: str):
    """Best-effort audit of a failed admin attempt. Records the
    reason only — never the provided key or code."""
    try:
        conn = get_connection()
        try:
            _audit(conn, request, "admin_auth_failed", None, reason)
            conn.commit()
        finally:
            conn.close()
    except Exception:
        pass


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
        "email_verified": bool(user.get("email_verified")
                               if user.get("email_verified") is not None else 1),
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
        "version": "4.7.1",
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
            "POST /auth/login", "POST /auth/google",
            "GET /auth/config",
            "POST /auth/verify-code", "POST /auth/resend-code",
            "POST /auth/verify-email (legacy link)", "POST /auth/resend-verification (legacy name, sends code)",
            "POST /auth/forgot-password", "POST /auth/reset-password",
            "GET /auth/me",
            "POST /auth/plan (downgrade to Free only; paid upgrade via payment order)",
            "GET /payments/config", "POST /payments/orders", "GET /payments/orders",
            "POST /payments/orders/{order_ref}/submit",
            "GET /admin/payments (X-Admin-Key)", "POST /admin/payments/{order_ref}/approve|reject",
            "GET /admin/users (X-Admin-Key) — email/plan/tokens only, never passwords",
            "GET /admin/audit-log (X-Admin-Key)",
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
        "version": "4.7.1",
        **_config_flags(),
    }


# ---------- auth endpoints ----------

@app.post("/auth/signup")
def signup(http_request: Request, request: SignupRequest):
    _rate_limit(http_request, "signup", "RATE_LIMIT_SIGNUP", 5, 3600)
    _verify_turnstile(http_request, request.turnstile_token)
    email = request.email.strip().lower()
    # v4.1: everyone starts Free with 5 tokens (10 Early Bird). Paid plans activate only after an
    # approved manual payment — signup plan choice cannot grant Pro.
    plan = "free"
    # v4.4: minimum 8 for NEW signups. Existing accounts with
    # shorter passwords can still log in (login has no length rule).
    if len(request.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")
    order = count_users() + 1
    is_early = 1 if order <= 100 else 0
    starting_tokens = token_allowance("free", bool(is_early))  # 5, Early Bird 10
    # v4.7: with email configured, new accounts start unverified
    # and get no session until they enter the 6-digit code.
    # Without email configured, signup is exactly v4.5.
    email_on = _email_configured()
    conn = get_connection()
    try:
        try:
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, plan, created_at, signup_order, is_early_bird, token_balance, token_month, email_verified)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    email,
                    hash_password(request.password),
                    plan,
                    datetime.now(timezone.utc).isoformat(),
                    order,
                    is_early,
                    starting_tokens,
                    current_month(),
                    0 if email_on else 1,
                ),
            )
            conn.commit()
        except Exception:
            raise HTTPException(status_code=409, detail="That email is already registered. Log in instead.")
        user_id = cur.lastrowid
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()
    if email_on:
        # Account is kept even if sending fails — the user can ask
        # for a fresh code via /auth/resend-code. NO session token
        # is issued until the correct code is entered.
        try:
            _issue_confirmation_code(int(user_id), email)
            message = ("Account created. We sent a 6-digit confirmation code "
                       "to your email — enter it below to finish signing up.")
        except Exception as exc:
            _log_email_failure("signup_confirmation_code", exc)
            message = ("Account created, but the confirmation code email could "
                       "not be sent just now. Please wait a moment and use "
                       "Resend code to get a new code.")
        return {
            "status": "ok",
            "verification_required": True,
            "email": email,
            "code_expires_in_minutes": _CODE_TTL_MINUTES,
            "resend_cooldown_seconds": _CODE_RESEND_COOLDOWN_SECONDS,
            "message": message,
            "user": _user_public(user),
        }
    token = _create_session(user_id)
    return {
        "status": "ok",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": _user_public(user),
    }


@app.post("/auth/login")
def login(http_request: Request, request: LoginRequest):
    _rate_limit(http_request, "login", "RATE_LIMIT_LOGIN", 10, 300,
                extra=request.email.strip().lower())
    _verify_turnstile(http_request, request.turnstile_token)
    email = request.email.strip().lower()
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    if user is None or not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    if _email_configured() and not _row_get(user, "email_verified", 1):
        raise HTTPException(
            status_code=403,
            detail={"code": "EMAIL_NOT_VERIFIED",
                    "message": "Please confirm your email before logging in. "
                               "Enter the 6-digit confirmation code sent to "
                               "your email, or resend a fresh code."})
    token = _create_session(int(user["id"]))
    return {
        "status": "ok",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": _user_public(user),
    }


@app.post("/auth/google")
def google_login(http_request: Request, request: GoogleLoginRequest):
    """Continue with Google: verify ID token, find/link/create user.

    Linking rule: an existing email/password account is linked to
    Google only when Google reports the SAME email as verified —
    nobody can take over an account with an unverified address.
    New Google users start Free with Early Bird tokens like email
    signups. Turnstile is not required here: Google's own sign-in
    checks replace it (documented in SECURITY.md).
    """
    _rate_limit(http_request, "google-login", "RATE_LIMIT_GOOGLE", 20, 300)
    client_id = (os.environ.get("GOOGLE_CLIENT_ID") or "").strip()
    if not client_id:
        raise HTTPException(
            status_code=503,
            detail="Google login is not configured yet. Use email and password, or ask the owner to set GOOGLE_CLIENT_ID.")
    claims = _verify_google_id_token(request.id_token.strip(), client_id)
    email = str(claims.get("email") or "").strip().lower()
    sub = str(claims.get("sub") or "").strip()
    if not email or not sub or not EMAIL_RE.match(email):
        raise HTTPException(status_code=401,
                            detail="Google sign-in did not include a usable email. Please try again.")
    verified = claims.get("email_verified")
    if verified is not True and str(verified).lower() != "true":
        raise HTTPException(status_code=403,
                            detail="Your Google email is not verified. Verify it with Google first, or sign up with email and password.")
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE google_sub = ?", (sub,)).fetchone()
        created = False
        linked = False
        if user is None:
            existing = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if existing is not None:
                if _row_get(existing, "google_sub"):
                    raise HTTPException(status_code=409,
                                        detail="This email is already linked to a different Google account. Log in with email and password instead.")
                # Google reports this email verified, so linking
                # also verifies the PhishGuard account.
                conn.execute("UPDATE users SET google_sub = ?, email_verified = 1 WHERE id = ?",
                             (sub, int(existing["id"])))
                conn.commit()
                linked = True
                user = conn.execute("SELECT * FROM users WHERE id = ?",
                                    (int(existing["id"]),)).fetchone()
            else:
                order = count_users() + 1
                is_early = 1 if order <= 100 else 0
                starting_tokens = token_allowance("free", bool(is_early))
                # Unusable random password: schema stays NOT NULL and
                # the Google user has no known PhishGuard password.
                unusable = secrets.token_urlsafe(48)
                try:
                    cur = conn.execute(
                        "INSERT INTO users (email, password_hash, plan, created_at, signup_order, is_early_bird, token_balance, token_month, google_sub, has_password, email_verified)"
                        " VALUES (?, ?, 'free', ?, ?, ?, ?, ?, ?, 0, 1)",
                        (email, hash_password(unusable),
                         datetime.now(timezone.utc).isoformat(), order, is_early,
                         starting_tokens, current_month(), sub),
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise HTTPException(status_code=409,
                                        detail="That email is already registered. Log in instead.")
                created = True
                user = conn.execute("SELECT * FROM users WHERE id = ?",
                                    (cur.lastrowid,)).fetchone()
        if not _row_get(user, "email_verified", 1):
            conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?",
                         (int(user["id"]),))
            conn.commit()
            user = conn.execute("SELECT * FROM users WHERE id = ?",
                                (int(user["id"]),)).fetchone()
        if created or linked:
            try:
                _audit(conn, http_request,
                       "google_account_created" if created else "google_account_linked",
                       None, f"Google sign-in for user_id {user['id']}")
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
        user_id = int(user["id"])
        public = _user_public(user)
    finally:
        conn.close()
    token = _create_session(user_id)
    return {
        "status": "ok",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": public,
    }


@app.get("/auth/config")
def auth_config():
    """Which optional features are on (booleans/labels only)."""
    return {"status": "ok", **_config_flags()}


@app.post("/auth/verify-code")
def verify_code(http_request: Request, request: VerifyCodeRequest):
    """Enter the 6-digit email confirmation code (v4.7).

    Success marks the account verified and returns the normal
    login-shaped session. Wrong/expired/exhausted codes are
    rejected; attempts are capped per code. Error wording does
    not reveal whether the account exists."""
    _require_email_configured()
    email = request.email.strip().lower()
    code = (request.code or "").strip()
    _rate_limit(http_request, "verify-code", "RATE_LIMIT_VERIFY_CODE",
                10, 600, extra=email)
    generic = "That code is wrong or has expired. Check the newest email, or resend a fresh code."
    if not re.fullmatch(r"\d{6}", code):
        raise HTTPException(status_code=400, detail=generic)
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?",
                            (email,)).fetchone()
        if user is None or _row_get(user, "email_verified", 1):
            raise HTTPException(status_code=400, detail=generic)
        row = conn.execute(
            "SELECT * FROM email_codes WHERE user_id = ? AND used_at IS NULL"
            " ORDER BY id DESC LIMIT 1", (int(user["id"]),)).fetchone()
        if row is None:
            raise HTTPException(status_code=400, detail=generic)
        try:
            expires = datetime.fromisoformat(str(row["expires_at"]))
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
        except Exception:
            expires = datetime.now(timezone.utc)
        if expires < datetime.now(timezone.utc):
            conn.execute("UPDATE email_codes SET used_at = ? WHERE id = ?",
                         (datetime.now(timezone.utc).isoformat(), int(row["id"])))
            conn.commit()
            raise HTTPException(
                status_code=400,
                detail="That confirmation code has expired. Resend a fresh code and enter the newest one.")
        attempts = int(_row_get(row, "attempts", 0) or 0)
        if attempts >= _CODE_MAX_ATTEMPTS:
            conn.execute("UPDATE email_codes SET used_at = ? WHERE id = ?",
                         (datetime.now(timezone.utc).isoformat(), int(row["id"])))
            conn.commit()
            raise HTTPException(
                status_code=429,
                detail="Too many wrong code attempts. Resend a fresh code and try again.")
        expected = str(row["code_hash"])
        actual = _hash_confirmation_code(code, str(row["code_salt"]))
        if not secrets.compare_digest(expected, actual):
            attempts += 1
            if attempts >= _CODE_MAX_ATTEMPTS:
                conn.execute(
                    "UPDATE email_codes SET attempts = ?, used_at = ? WHERE id = ?",
                    (attempts, datetime.now(timezone.utc).isoformat(), int(row["id"])))
                conn.commit()
                raise HTTPException(
                    status_code=429,
                    detail="Too many wrong code attempts. Resend a fresh code and try again.")
            conn.execute("UPDATE email_codes SET attempts = ? WHERE id = ?",
                         (attempts, int(row["id"])))
            conn.commit()
            left = _CODE_MAX_ATTEMPTS - attempts
            raise HTTPException(
                status_code=400,
                detail=f"That confirmation code is wrong. {left} "
                       f"{'try' if left == 1 else 'tries'} left before you must resend a fresh code.")
        cur = conn.execute(
            "UPDATE email_codes SET used_at = ? WHERE id = ? AND used_at IS NULL",
            (datetime.now(timezone.utc).isoformat(), int(row["id"])))
        if getattr(cur, "rowcount", 1) == 0:
            conn.rollback()
            raise HTTPException(status_code=400, detail=generic)
        conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?",
                     (int(user["id"]),))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id = ?",
                            (int(user["id"]),)).fetchone()
        user_id = int(user["id"])
        public = _user_public(user)
    finally:
        conn.close()
    token = _create_session(user_id)
    return {
        "status": "ok",
        "message": "Email confirmed. Welcome to PhishGuard.",
        "token": token,
        "token_expires_in_days": TOKEN_TTL_DAYS,
        "user": public,
    }


@app.post("/auth/resend-code")
def resend_code(http_request: Request, request: ResendCodeRequest):
    """Resend the 6-digit confirmation code (v4.7).

    Enumeration-safe: the exact same generic response whether or
    not the account exists / is already verified / is inside the
    30-second cooldown / email sending failed. Only the per-IP+
    email rate limit (applied before any lookup) can return 429."""
    _require_email_configured()
    email = request.email.strip().lower()
    _rate_limit(http_request, "resend-code", "RATE_LIMIT_RESEND_CODE",
                5, 3600, extra=email)
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?",
                            (email,)).fetchone()
    finally:
        conn.close()
    if user is not None and not _row_get(user, "email_verified", 1):
        try:
            _issue_confirmation_code(int(user["id"]), email,
                                     enforce_cooldown=True)
        except Exception as exc:
            _log_email_failure("resend_confirmation_code", exc)
    return {"status": "ok",
            "code_expires_in_minutes": _CODE_TTL_MINUTES,
            "resend_cooldown_seconds": _CODE_RESEND_COOLDOWN_SECONDS,
            "message": "If that account still needs confirmation, we have "
                       "sent a new 6-digit code. Check your inbox "
                       "(and spam folder)."}


@app.post("/auth/verify-email")
def verify_email(request: VerifyEmailRequest):
    _require_email_configured()
    conn = get_connection()
    try:
        row = _consume_auth_token(conn, request.token, "verify_email")
        if row is None:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail="This verification link is invalid, expired or already used. "
                       "Please resend the verification email.")
        conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?",
                     (int(row["user_id"]),))
        conn.commit()
        user = conn.execute("SELECT * FROM users WHERE id = ?",
                            (int(row["user_id"]),)).fetchone()
    finally:
        conn.close()
    return {"status": "ok",
            "message": "Email verified. You can now log in.",
            "user": _user_public(user) if user is not None else None}


@app.post("/auth/resend-verification")
def resend_verification(http_request: Request, request: ResendVerificationRequest):
    _require_email_configured()
    email = request.email.strip().lower()
    _rate_limit(http_request, "resend-verification",
                "RATE_LIMIT_RESEND_VERIFICATION", 3, 3600, extra=email)
    _verify_turnstile(http_request, request.turnstile_token)
    # Enumeration-safe: the same response whether or not the
    # account exists / is already verified.
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    if user is not None and not _row_get(user, "email_verified", 1):
        try:
            # v4.7: legacy endpoint name, but it now sends a
            # 6-digit confirmation code like /auth/resend-code.
            _issue_confirmation_code(int(user["id"]), email,
                                     enforce_cooldown=True)
        except Exception as exc:
            _log_email_failure("resend_confirmation_code", exc)
    return {"status": "ok",
            "message": "If that account still needs confirmation, we have "
                       "sent a new 6-digit code. Check your inbox "
                       "(and spam folder)."}


@app.post("/auth/forgot-password")
def forgot_password(http_request: Request, request: ForgotPasswordRequest):
    _require_email_configured()
    email = request.email.strip().lower()
    _rate_limit(http_request, "forgot-password",
                "RATE_LIMIT_FORGOT_PASSWORD", 3, 3600, extra=email)
    _verify_turnstile(http_request, request.turnstile_token)
    # Enumeration-safe: the same response whether or not the
    # account exists.
    conn = get_connection()
    try:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()
    if user is not None:
        try:
            _send_reset_email(int(user["id"]), email)
        except Exception as exc:
            # Same public response either way (enumeration-safe),
            # but log safely so delivery failures are diagnosable.
            _log_email_failure("password_reset_email", exc)
    return {"status": "ok",
            "message": "If an account exists for that email, "
                       "a password reset email has been sent."}


@app.post("/auth/reset-password")
def reset_password(request: ResetPasswordRequest):
    _require_email_configured()
    if len(request.new_password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters.")
    conn = get_connection()
    try:
        row = _consume_auth_token(conn, request.token, "reset_password")
        if row is None:
            conn.rollback()
            raise HTTPException(
                status_code=400,
                detail="This password reset link is invalid, expired or already used. "
                       "Please request a new one.")
        user_id = int(row["user_id"])
        conn.execute(
            "UPDATE users SET password_hash = ?, has_password = 1, email_verified = 1"
            " WHERE id = ?",
            (hash_password(request.new_password), user_id),
        )
        # A reset must kick out every existing session: whoever
        # held an old token no longer gets in.
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        _invalidate_confirmation_codes(conn, user_id)
        conn.commit()
    finally:
        conn.close()
    return {"status": "ok",
            "message": "Password changed. Please log in with your new password."}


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
    # User-scoped: restricted RLS connection when configured (v4.6).
    conn = get_app_connection(int(user["id"]))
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
    _rate_limit(request, "predict", "RATE_LIMIT_PREDICT", 60, 60)
    if len(str(body.url)) > 2048:
        raise HTTPException(status_code=422, detail="URL is too long (maximum 2048 characters).")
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
    # User-scoped: restricted RLS connection when configured (v4.6).
    conn = get_app_connection(int(user["id"]))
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
    _rate_limit(request, "admin", "RATE_LIMIT_ADMIN", 30, 300)
    expected = (os.environ.get("ADMIN_API_KEY") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Admin endpoints are disabled: set ADMIN_API_KEY in Render environment variables first.")
    provided = request.headers.get("X-Admin-Key", "")
    if not provided or not secrets.compare_digest(provided, expected):
        _audit_admin_auth_failed(request, "bad_admin_key")
        raise HTTPException(status_code=401, detail="Invalid admin key.")
    # v4.6: when ADMIN_TOTP_SECRET is set, the key alone is not
    # enough — a current authenticator code is also required.
    totp_secret = (os.environ.get("ADMIN_TOTP_SECRET") or "").strip()
    if totp_secret:
        code = request.headers.get("X-Admin-TOTP", "")
        if not code.strip():
            _audit_admin_auth_failed(request, "missing_admin_totp")
            raise HTTPException(status_code=401,
                                detail="Admin two-factor code required. Send the current code from your authenticator app as X-Admin-TOTP.")
        if not _valid_totp(code, totp_secret):
            _audit_admin_auth_failed(request, "bad_admin_totp")
            raise HTTPException(status_code=401, detail="Invalid admin two-factor code.")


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
        **_config_flags(),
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
    # User-scoped: restricted RLS connection when configured (v4.6).
    # Under RLS, _expire_old_orders only touches this user's orders.
    conn = get_app_connection(int(user["id"]))
    try:
        _expire_old_orders(conn)
        # Duplicate-request guard (v4.4): double-click / retry of the
        # same plan+method while an order is still pending returns
        # the EXISTING pending order instead of creating a second
        # one the customer might pay against twice.
        existing = conn.execute(
            "SELECT * FROM payments WHERE user_id = ? AND plan = ? AND method = ?"
            " AND status = 'pending' ORDER BY id DESC LIMIT 1",
            (int(user["id"]), plan, method),
        ).fetchone()
        if existing is not None:
            conn.commit()
            account = _payment_accounts()[method]
            return {"status": "ok", "order": _order_public(existing), "pay_to": account,
                    "duplicate": True,
                    "instructions": (
                        f"You already have a pending order {existing['order_ref']} for this plan. "
                        f"Send exactly Rs {amount} via {method} to the configured account, "
                        "then submit your TRX ID on that order. Do not pay twice."
                        if account["configured"] else
                        "Payment details are not configured yet by the owner. Do not send money to any number shown elsewhere; contact support."
                    )}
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
    conn = get_app_connection(int(user["id"]))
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
    # User-scoped (v4.6): under RLS another user's order is simply
    # invisible (404), and a duplicate TRX from another user is
    # still blocked by the UNIQUE constraint -> 409 below.
    conn = get_app_connection(int(user["id"]))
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


@app.get("/admin/users")
def admin_list_users(request: Request, limit: int = 500):
    """Owner-only user list: email, plan, tokens — NEVER passwords.

    Passwords are stored only as PBKDF2 hashes and are not selected
    here at all: the SELECT below lists explicit columns and
    password_hash is deliberately not one of them, so no password
    material can appear in the response, even to the admin.
    """
    _require_admin(request)
    limit = max(1, min(int(limit or 500), 500))
    _audit_conn = get_connection()
    try:
        _audit(_audit_conn, request, "admin_users_list", None,
               f"Listed registered users (limit {limit})")
        _audit_conn.commit()
    finally:
        _audit_conn.close()
    conn = get_connection()
    try:
        total_row = conn.execute(
            "SELECT COUNT(*) AS total FROM users"
        ).fetchone()
        total = int(_row_get(total_row, "total") or 0)
        rows = conn.execute(
            "SELECT id, email, plan, created_at, signup_order,"
            " is_early_bird, token_balance, token_month, plan_expires_at, google_sub, has_password, email_verified"
            " FROM users ORDER BY signup_order ASC, id ASC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    users = []
    for r in rows:
        public = _user_public(r)  # normalizes expiry/refill, no password fields
        users.append({
            "id": public["id"],
            "email": public["email"],
            "plan": public["plan"],
            "stored_plan": public["stored_plan"],
            "token_balance": public["token_balance"],
            "token_allowance": public["token_allowance"],
            "is_early_bird": public["is_early_bird"],
            "signup_order": public["signup_order"],
            "created_at": _row_get(r, "created_at"),
            "plan_expires_at": public["plan_expires_at"],
            # Derived only: "google" if a Google account is linked,
            # else "password". The google_sub value itself and all
            # password material are never returned.
            "auth_provider": _auth_provider(r),
            "email_verified": public["email_verified"],
        })
    return {"status": "ok", "total": total, "count": len(users), "users": users}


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
        _audit(conn, request, "payment_approved", order_ref,
               f"Approved {row['plan']} Rs {row['amount_pkr']} for user_id {row['user_id']}")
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
        _audit(conn, request, "payment_rejected", order_ref,
               f"Rejected {row['plan']} Rs {row['amount_pkr']} for user_id {row['user_id']}")
        conn.commit()
        row = conn.execute("SELECT * FROM payments WHERE order_ref = ?", (order_ref,)).fetchone()
    finally:
        conn.close()
    return {"status": "ok", "order": _order_public(row)}


@app.get("/admin/audit-log")
def admin_audit_log(request: Request, limit: int = 100):
    """Recent admin actions (approvals, rejections, users-list views).

    Never contains the admin key or password material.
    """
    _require_admin(request)
    limit = max(1, min(int(limit or 100), 500))
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, action, order_ref, detail, ip, created_at"
            " FROM admin_audit_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        conn.close()
    entries = [{
        "id": r["id"], "action": r["action"], "order_ref": r["order_ref"],
        "detail": r["detail"], "ip": r["ip"], "created_at": r["created_at"],
    } for r in rows]
    return {"status": "ok", "count": len(entries), "entries": entries}
