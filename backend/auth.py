"""PhishGuard backend v4.2 — accounts: plans, password hashing, unified scan tokens.

Unified scan tokens = subscription allowance (user correction
2026-12-11). 1 successful scan consumes exactly 1 token. There is
no separate token balance and no token packs:
    free     5 tokens/month   (Early Bird 10)
    pro      100 tokens/month (Early Bird 200)   Rs 799/month
    premium  1000 tokens/month (Early Bird 2000) Rs 1,499/month

Early Bird — first 100 registered users get DOUBLE tokens:
plus an Early Bird badge. signup_order is assigned in registration
order (1 = first user ever), is_early_bird = signup_order <= 100.

Password hashing: hashlib.pbkdf2_hmac, SHA-256, 200,000 iterations,
16-byte random salt per user. Stored as "pbkdf2_sha256$<iter>$<salt_hex>$<hash_hex>".
No plain passwords are ever stored. No new dependency is needed —
this is Python stdlib only, so requirements.txt does not change.

Tokens: opaque random tokens (secrets.token_urlsafe, 32 bytes),
stored in the sessions table, expiring after 7 days. The client
sends "Authorization: Bearer <token>". No JWT library is needed.
The secret is not needed for opaque tokens; PHISHGUARD_SECRET is
therefore not used in v3 — if a signed token is added later, it
must come from that env var.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

PLANS = {"free": 5, "pro": 100, "premium": 1000}
EARLY_BIRD_LIMIT = 100
TOKEN_TTL_DAYS = 7

# pbkdf2 parameters — 200,000 iterations is deliberately slow for
# an attacker, fast enough (well under a second) for one login.
_PBKDF2_ITERATIONS = 200_000


def token_allowance(plan: str, is_early_bird: bool) -> int:
    """Unified scan-token allowance for a plan, doubled for early birds."""
    base = PLANS.get(plan, PLANS["free"])
    return base * 2 if is_early_bird else base


# Backwards-compatible alias (older code/docs said "monthly limit";
# it is the same number as the token allowance in v4.1).
def monthly_limit(plan: str, is_early_bird: bool) -> int:
    return token_allowance(plan, is_early_bird)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt_hex, hash_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return hmac.compare_digest(digest.hex(), hash_hex)
    except Exception:
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=TOKEN_TTL_DAYS)


def current_month() -> str:
    """YYYY-MM for the current UTC month — usage resets on the 1st."""
    return datetime.now(timezone.utc).strftime("%Y-%m")


def next_reset_date() -> str:
    """1st day of next month, YYYY-MM-DD (UTC)."""
    now = datetime.now(timezone.utc)
    if now.month == 12:
        return f"{now.year + 1}-01-01"
    return f"{now.year}-{now.month + 1:02d}-01"


# --- Pakistani manual payments (v4.1) ---
PLAN_PRICES_PKR = {"pro": 799, "premium": 1499}
# No token packs in v4.1: tokens ARE the subscription allowance.
PAYMENT_METHODS = ("nayapay", "jazzcash", "easypaisa", "raast")
PAID_PLAN_DAYS = 30

def effective_plan(plan: str, plan_expires_at) -> str:
    """Paid plan only counts until plan_expires_at; then Free."""
    if plan not in ("pro", "premium"):
        return "free"
    if not plan_expires_at:
        return "free"
    try:
        exp = datetime.fromisoformat(str(plan_expires_at))
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
    except Exception:
        return "free"
    return plan if exp > datetime.now(timezone.utc) else "free"
