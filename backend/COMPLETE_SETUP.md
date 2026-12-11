# PhishGuard Backend v4.1 — Complete Setup

Pakistani manual payment version with **unified subscription tokens**.
International payment (Polar/Paddle) and Safepay automatic checkout
are **NOT integrated yet** — the order/activation design is ready to
add them later (a future webhook can approve the same order shape).

## Unified tokens = subscription (final, 2026-12-11)

**1 successful scan = 1 token.** There is no separate token balance
and there are no token packs to buy.

| Plan | Price | Tokens/month | Early Bird tokens/month |
|---|---|---:|---:|
| Free | Rs 0 | **5** | **10** |
| Pro | **Rs 799/month** | **100** | **200** |
| Premium | **Rs 1,499/month** | **1,000** | **2,000** |

Early Bird = first 100 registered users, double tokens.

Exact token behaviour:
- Signup starts Free with **5 tokens** (Early Bird **10**).
- Admin approval of Pro **sets token balance to exactly 100**
  (Early Bird **200**). Premium approval sets **1,000** (Early Bird
  **2,000**). It does not add on top of the old balance.
- Renewing the same paid plan resets balance to the full allowance
  and extends expiry by 30 days.
- Every successful `POST /predict` consumes exactly **1 token**,
  whether `use_token` is true or false (`use_token` is accepted only
  for compatibility with older website/extension clients).
- Failed scans (401 login, 422 bad URL, 503 model) consume nothing.
- At **0 tokens**, `/predict` returns HTTP 429 ("Tokens finished —
  upgrade or wait for refill") and the model is not run.
- **Monthly refill:** on the first request in a new calendar month
  (UTC), balance refills to the current plan allowance. Unused
  tokens do **not** accumulate.
- **Expiry:** paid plans last 30 days from admin approval. After
  expiry the account falls back to Free and balance resets to
  **5** (Early Bird **10**). Downgrading to Free does the same
  immediately.
- `GET /auth/me` returns `plan`, `is_early_bird`/`early_bird`,
  `token_balance`, `token_allowance`, plus compatibility aliases
  `monthly_limit` (= allowance), `used_this_month`
  (= allowance − balance), `remaining_this_month` (= balance).

Migration from v4: existing accounts keep their plan/expiry. On
first v4.1 request their balance is set/capped to their current
plan allowance above (a v4 Pro user who showed 5 welcome tokens
now correctly shows 100, or 200 Early Bird). Legacy token-pack
orders still in the database cannot be approved in v4.1 — reject
them and ask the user to buy a plan.

## How payment works
1. User signs up (always Free, 5/10 tokens) and logs in.
2. User chooses Pro/Premium + method (NayaPay / JazzCash /
   Easypaisa / Raast) on Website v7.1.
3. Backend creates an order: reference `PG-XXXXXXXX`, exact amount,
   status `pending`, expires in 48 hours. `token_amount` on the
   order records the allowance the plan grants.
4. Website shows the configured receiving account (from Render env
   vars). If placeholders remain, it shows
   **"payment details not configured yet"** — never fake numbers.
5. User sends the exact amount, submits TRX ID + sender details.
   Status becomes `submitted`. Each TRX ID can be used only once
   (duplicate returns HTTP 409).
6. Owner verifies amount + TRX ID **inside the wallet/bank app**
   (never screenshot alone), then approves on Website v7.1
   `admin.html` or via curl below.
7. Only on approval does the plan activate for 30 days and the
   token balance get set to the plan allowance. Rejected/expired
   orders activate nothing.
8. `POST /auth/plan` can only downgrade to Free. Paid self-upgrade
   returns HTTP 402.

## Detector, dataset, algorithm
- Dataset: **PhiUSIIL Phishing URL Dataset, UCI 967**
  (235,370 rows after dedup: 100,520 phishing / 134,850 legitimate).
- Algorithm: **ExtraTrees** (300 trees), 10 model features from
  11 extracted URL features; IsHTTPS excluded so HTTPS alone is
  never treated as Safe. Model: `models/phishing_model.joblib`.
- Verdicts: Safe <0.35, Suspicious 0.35–<0.75, Phishing >=0.75.
- Measured reserved-test: accuracy 0.8218, phishing F1 0.7604,
  precision 0.8808, recall 0.6689. Probabilities are raw model
  votes, not calibrated; about a third of phishing URLs are missed
  by the model alone, so lookalike/brand rules sit on top.

## Environment variables (Render → Environment)
Set in Render only. Never share secret values in chat/GitHub.
```
DATABASE_URL=<Neon Postgres URL>
ALLOWED_ORIGINS=https://YOUR-SITE.netlify.app
ADMIN_API_KEY=<long random secret you invent>
PAYMENT_ACCOUNT_TITLE=YOUR_ACCOUNT_TITLE_HERE
PAYMENT_NAYAPAY_ACCOUNT=YOUR_NAYAPAY_NUMBER_HERE
PAYMENT_JAZZCASH_ACCOUNT=YOUR_JAZZCASH_NUMBER_HERE
PAYMENT_EASYPAISA_ACCOUNT=YOUR_EASYPAISA_NUMBER_HERE
PAYMENT_RAAST_IBAN=YOUR_RAAST_IBAN_HERE
```
Replace placeholders with your real receiving details **in Render**,
not in code. If `ADMIN_API_KEY` is unset, admin endpoints are
disabled (503). There is no default admin key.

## Admin approval (curl alternative to admin.html)
```bash
curl -H "X-Admin-Key: YOUR_ADMIN_KEY" \
  "https://phishguard-3nep.onrender.com/admin/payments?status=submitted"
curl -X POST -H "X-Admin-Key: YOUR_ADMIN_KEY" \
  https://phishguard-3nep.onrender.com/admin/payments/PG-XXXXXXXX/approve
curl -X POST -H "X-Admin-Key: YOUR_ADMIN_KEY" -H "Content-Type: application/json" \
  -d '{"reason":"Payment could not be verified."}' \
  https://phishguard-3nep.onrender.com/admin/payments/PG-XXXXXXXX/reject
```

## Update your live Render backend (step by step)
1. In your GitHub repo, replace the contents of the **`backend`**
   folder with this Backend v4.1 folder's contents.
2. **Keep `backend/models/phishing_model.joblib`** (54 MB) in the
   repo. The included `.gitignore` does NOT hide it — do not add a
   `backend/models/*.joblib` line back, or Render will report
   `model_not_loaded` again.
3. Do not commit `users.db`, `.env`, or secret keys.
4. Commit + Push in GitHub Desktop. Check Changes includes the
   model file if it changed / was missing.
5. Render: Root Directory must be exactly `backend`.
   Start: `uvicorn app:app --host 0.0.0.0 --port $PORT`.
6. Render → Environment: set the variables above, including
   `ALLOWED_ORIGINS` = your exact Netlify origin, no trailing `/`.
7. Manual Deploy → Deploy latest commit. Wait, then open
   `https://phishguard-3nep.onrender.com/health` — must say
   `healthy`, `model_loaded: true`, and `/` must say version
   `4.1.0`. `database: postgres` is recommended; SQLite on Render
   can be wiped on restart, losing accounts, tokens and orders.

## Local run
```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
set ADMIN_API_KEY=<your local test key>
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Or double-click `start-backend-v4.1.bat`.

## Honest limits
- Manual approval is not instant and has fraud risk: always verify
  amount + TRX ID in your wallet/bank app before approving.
- No Safepay/Polar/Paddle yet. Safepay needs a proper current bank
  account + NTN (NayaPay is an EMI wallet, not a bank account).
  International customers cannot auto-pay yet; Polar is the planned
  later addition. No earnings are guaranteed.
- Unused tokens do not roll over; monthly refill replaces balance.
