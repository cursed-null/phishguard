# PhishGuard Backend v3.1 — Complete Setup Guide

## Say this in your presentation

> PhishGuard is a phishing URL detector that gives a clear, explainable
> answer for any website: Safe, Suspicious, or Phishing, with a
> probability score and the reasons behind it. It is trained on the
> PhiUSIIL phishing URL dataset, compares Random Forest, Extra Trees
> and Logistic Regression, and keeps the best model by phishing
> F1-score. In v3 it is also a real product: users sign up for a plan
> — Free 5 checks a month, Pro 100, Premium 1,000 — and the first
> 100 users get double their limit. Tokens now actually buy extra scans: tick “Pay with 1 token” on the website and that check skips the monthly limit. One FastAPI backend serves the
> Chrome extension, this website, and later the mobile app, all on
> the same `/predict` endpoint.

---

## 1. What changed from Backend v3

| | v3 | v3.1 (this folder) |
|---|---|---|
| Model / verdicts | ExtraTrees, Safe / Suspicious / Phishing | **Unchanged** |
| `/predict` | Bearer token required; every success counts | **Bearer token still required — plus `use_token`** |
| Monthly limits | Free 5, Pro 100, Premium 1,000 | **Unchanged** |
| Early Bird | First 100 users: **double** (10 / 200 / 2,000) + badge | **Unchanged** |
| Tokens | Not supported by the backend | **NEW: `use_token: true` skips the 429 gate and is NOT counted** |
| Payment | **Not included** — plan change is a demo switch | **Unchanged** |

Backend v3 is untouched. **Do NOT run v3 and v3.1 at the same time — both use port 8000.** Use v3.1 for Website v4.1 (token bypass) and for Extension v3.1 (it sends `use_token: false` by default, so its counting is unchanged).

## 2. What is inside this folder

| File / folder | Role |
|---|---|
| `app.py` | FastAPI app: `/`, `/health`, `/auth/*`, `/predict` — **v3.1: `use_token` support** |
| `start-backend-v3.1.bat` | **Double-click starter** — creates `.venv`, installs, starts the API on port 8000 (Windows, no commands to type) |
| `auth.py` | Plans, PBKDF2 password hashing, token helpers |
| `db.py` | SQLite: `users`, `sessions`, `usage` tables |
| `detector.py` | Model bundle loader, verdict logic, lookalike check |
| `features.py` | ONE feature extractor — the 11 v2 URL features |
| `train_model.py` | Retraining (needs `data/` from Backend v2) |
| `reset_users.py` | Delete `users.db` to start over (testing only) |
| `requirements.txt` | Same as v2 — **no new dependencies** (accounts use stdlib only) |
| `models/phishing_model.joblib` | Trained production model (54 MB, included) |
| `data/README.md` | Dataset files are NOT in this folder — how to get them |
| `reports/` | Backend v2 training report (unchanged) |
| `README.md` | Short version of this guide |
| `COMPLETE_SETUP.md` | This file |

No `users.db` is shipped. It is created fresh on first start.

## 3. How to install

Requirements: Python 3.10 or newer.

**Before installing, check you are in the right folder:** run `dir` (or look in File Explorer) — you must see `app.py` and `requirements.txt` right there. If the only thing you see is another folder called `phishguard-backend-v3.1`, you are in the outer folder — see §3b above and fix it first, or the install will fail with "requirements.txt not found".

```powershell
cd phishguard-backend-v3.1

# Create the environment (first time only)
python -m venv .venv

# Install the dependencies
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On Mac / Linux use `.venv/bin/python -m pip install -r requirements.txt`
and `.venv/bin/python` / `.venv/bin/uvicorn` below.

**PowerShell blocked `.venv\Scripts\activate`?** That is the normal
Windows execution-policy error. Either use the full paths above
(no activation needed), or run once in that terminal:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`,
then `.venv\Scripts\activate`.

## 3b. If you see a folder inside a folder (nested-folder trap — read this first)

This is the mistake that caused the earlier "Could not import module app" and "requirements.txt not found" errors. It happens when the zip is extracted into a folder with the same name, so you get:

```
phishguard-backend-v3.1\
    phishguard-backend-v3.1\      <- the real files are in HERE
        app.py
        requirements.txt
        ...
```

**How to tell:** open the folder in File Explorer. If you see only one thing inside it — another folder called `phishguard-backend-v3.1` — and no `app.py`, you are in the outer folder. The commands will fail there.

**Fix it in 30 seconds (File Explorer, no commands):**

1. Double-click the inner `phishguard-backend-v3.1` folder to open it.
2. Select everything inside it: press `Ctrl + A`.
3. Cut it: press `Ctrl + X`.
4. Click the back arrow (or the `phishguard-backend-v3.1` name in the address bar) to go up one level, to the outer folder.
5. Paste: press `Ctrl + V`.
6. The inner folder is now empty — delete it.

Now the outer folder itself contains `app.py`, `requirements.txt`, `models`, and the rest, and everything in this guide works from there.

**Or skip the fix:** `start-backend-v3.1.bat` checks for this itself — if `app.py` is not next to it but is in the inner folder, it goes into the inner folder automatically. If it cannot find `app.py` at all, it stops and tells you plainly: "app.py was NOT found here — you are in the WRONG folder."

## 4. How to run the API

**Easiest (no commands to type):** copy `start-backend-v3.1.bat` into this folder and double-click it. It creates `.venv` if missing, installs `requirements.txt`, then starts the API. Leave the black window open.

Or in a terminal:

```powershell
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Then check it (public, no login needed):

```bash
curl http://127.0.0.1:8000/health
# {"status":"healthy","model_loaded":true,"model_version":"phishguard-backend-v2",
#  "model_name":"ExtraTrees","registered_users":0, ...}
```

Stop it with `Ctrl+C`. If port 8000 is busy, use `--port 8001` —
and change the API URL in the website's `app.js` to match.

## 5. Accounts — how they work

### Plans and limits

| Plan | Monthly limit | Early Bird (first 100 users) |
|---|---|---|
| Free | 5 checks | **10** |
| Pro | 100 checks | **200** |
| Premium | 1,000 checks | **2,000** |

- `signup_order` is assigned in registration order (1 = first user
  ever). `is_early_bird` is true when `signup_order <= 100`.
- Usage is counted per user per calendar month (UTC, month =
  `YYYY-MM`). It resets on the 1st of every month.
- Only **successful** predictions are counted. A blocked call
  (over the limit, 429) does not run the model and is not counted.
  A bad URL (422) is not counted either.

### Passwords and tokens

- Passwords are hashed with **PBKDF2-HMAC-SHA256, 200,000
  iterations, a random 16-byte salt per user** (`auth.py`).
  Stored as `pbkdf2_sha256$<iterations>$<salt>$<hash>`. Plain
  passwords are never stored, and never appear in logs.
- Login returns an **opaque random token** (`secrets.token_urlsafe`),
  stored in the `sessions` table, expiring after **7 days**. The
  client sends it as `Authorization: Bearer <token>`.
- No JWT library, no bcrypt library — stdlib only, so
  `requirements.txt` did not change.

### Endpoints

**POST /auth/signup** — `{email, password, plan?}` (plan defaults
to `free`). Returns `{token, user}`. Duplicate email → 409.
Password under 6 characters → 422.

```bash
curl -X POST http://127.0.0.1:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"free@test.com","password":"Test1234","plan":"free"}'
# {"status":"ok","token":"...","user":{"email":"free@test.com",
#  "plan":"free","signup_order":1,"is_early_bird":true,
#  "monthly_limit":10,"used_this_month":0,"remaining_this_month":10, ...}}
```

**POST /auth/login** — `{email, password}` → `{token, user}`.
Wrong email or password → 401.

**GET /auth/me** — Bearer token → `{user}` with plan, limit,
used, remaining, `resets_on` (1st of next month).

**POST /auth/plan** — Bearer token, `{plan}` → `{user}` with the
new plan and limit. **Demo switch only — no payment is taken.**
Real payment (Stripe etc.) is future work.

**POST /predict** — Bearer token **required**, `{url, use_token?}` →
the v2 verdict contract **plus** a `usage` block and `paid_with_token`:

- `use_token: false` (or absent) = v3 behaviour exactly: 429 at the limit, successful predictions count.
- `use_token: true` = **token check**: the 429 gate is skipped, the model runs even at the limit, monthly usage is NOT incremented, and the response has `"paid_with_token": true` with `usage` unchanged. A login token is still required (401 without one). The website spends 1 Token locally only after a successful token check.

```bash
# Token check, even at the monthly limit:
curl -X POST http://127.0.0.1:8000/predict \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <YOUR_TOKEN>" \
  -d '{"url": "https://www.google.com/", "use_token": true}'
# {"verdict":"Safe", ..., "paid_with_token": true,
#  "usage": {"used": 10, "limit": 10, "remaining": 0, ...}}  <- unchanged
```

```json
{
  "url": "https://www.google.com/",
  "verdict": "Safe",
  "probability": 0.0,
  "phishing_probability": 0.0,
  "indicators": ["Trusted domain — exact match on the approved list"],
  "decision_source": "trusted_domain_rule",
  "model_version": "phishguard-backend-v2",
  "usage": {
    "plan": "free", "is_early_bird": true,
    "used": 1, "limit": 10, "remaining": 9,
    "month": "2026-12", "resets_on": "2027-01-01"
  }
}
```

- No token / bad token → **401** ("Login required…"), model not run.
- Used up this month → **429** ("Monthly limit reached for your
  plan — upgrade to continue…"), model not run, not counted — unless
  `use_token` is true, in which case the check runs and is not counted.

## 6. Test it — what was verified live

### v3.1 token tests — verified LIVE on 2026-12-07 (this build)

The builder started Backend v3.1 on port 8000 (real model, real
SQLite) and drove it with a test script. **16/16 checks passed:**

| # | Test | Result |
|---|---|---|
| 1 | `GET /health` → 200, model loaded, ExtraTrees | PASS |
| 2 | Signup user 1, Free → order 1, Early Bird, limit **10** | PASS |
| 3 | 10 normal checks → usage counted 1, 2, … 10, `paid_with_token: false` | PASS |
| 4 | Normal check below the limit still counts (same as v3) | PASS |
| 5 | 11th normal check at the limit → **429** | PASS |
| 6 | Token check (`use_token: true`) at the limit → **200, Safe** | PASS |
| 7 | Token check at the limit → usage **unchanged 10/10**, `paid_with_token: true` | PASS |
| 8 | 2nd token check at the limit → **200, Phishing** (`goog1e-login.com`), usage still 10/10 | PASS |
| 9 | Signup user 2, Free → Early Bird, limit **10** | PASS |
| 10 | Token check below the limit → 200, `paid_with_token: true` | PASS |
| 11 | Token check below the limit → usage **stays 0/10** (no double-charge) | PASS |
| 12 | Normal check after that → usage **1/10** | PASS |
| 13 | Invalid token + `use_token: true` → **401** | PASS |
| 14 | No token at all → **401** | PASS |
| 15 | Bad URL → **422**, not counted (usage still 1/10) | PASS |
| 16 | `GET /auth/me` → user 2 usage still 1/10 after the 422 | PASS |

Test users were `free@test.com` and `free2@test.com` (both Early Bird Free, limit 10), in a throwaway test copy — no test accounts are shipped in this folder.

### v3 tests — verified live on 2026-12-06 (inherited, unchanged)

The builder ran the API on port 8001 and drove it with a test
script. **19/19 checks passed:**

| # | Test | Result |
|---|---|---|
| 1 | `GET /health` → 200, model loaded, ExtraTrees | PASS |
| 2 | `POST /predict` with no token → 401 | PASS |
| 3 | Signup user 1, Free → order 1, Early Bird, limit **10** | PASS |
| 4 | Signup returns a token (43 chars) | PASS |
| 5 | Duplicate signup → 409 | PASS |
| 6 | Wrong password login → 401 | PASS |
| 7 | Correct login → 200 + token | PASS |
| 8 | `GET /auth/me` → Free, limit 10, used 0 | PASS |
| 9 | User 1: 5 predictions → usage 1, 2, 3, 4, 5 | PASS |
| 10 | User 1 usage after 5 checks = 5/10 | PASS |
| 11 | Signup user 101 → **not** Early Bird, limit **5** | PASS |
| 12 | User 101 (Free, limit 5): 5 predictions OK | PASS |
| 13 | User 101, 6th prediction → **429** limit reached | PASS |
| 14 | User 101 usage stays 5/5 after the blocked call | PASS |
| 15 | User 101 upgrades to Pro → limit **100** | PASS |
| 16 | User 101 after upgrade: prediction OK, used 6/100 | PASS |
| 17 | User 1 (Early Bird) upgrades to Pro → limit **200** | PASS |
| 18 | Prediction with an invalid token → 401 | PASS |
| 19 | `/predict` response still has verdict + probability + usage | PASS |

The Website v2 code was also tested live against this backend
(5/5): signup → Early Bird limit 10, prediction Safe with usage
1/10, phishing URL → Phishing, `/auth/me` → used 2/10.

### Try it yourself

1. Start the API (step 4) and create the first account — it is
   the Early Bird:
   `{"email":"free@test.com","password":"Test1234","plan":"free"}`
2. Save the token it returns, then check a URL:
   ```bash
   curl -X POST http://127.0.0.1:8000/predict \
     -H "Content-Type: application/json" \
     -H "Authorization: Bearer <YOUR_TOKEN>" \
     -d '{"url": "https://www.google.com/"}'
   ```
3. Check `/auth/me` with the same token to see `used` go up.
4. To test the 429: create a 101st user (or use `reset_users.py`
   and create 101 test accounts), use up its 5 Free checks, and
   the 6th returns 429.
5. To test a token check: at the limit, repeat step 2 with
   `-d '{"url": "https://www.google.com/", "use_token": true}'` —
   it should return 200 with `"paid_with_token": true` and usage
   unchanged. Without `use_token` the same call returns 429.
5. To start over completely (fresh Early Bird):
   ```bash
   python reset_users.py --yes
   ```
   then restart the API.

## 7. Dataset and algorithm (unchanged from v2)

| | |
|---|---|
| **Dataset** | PhiUSIIL Phishing URL Dataset, UCI ID 967 — 235,370 rows after dedup: 100,520 phishing / 134,850 legitimate |
| **Algorithm** | ExtraTrees, 300 trees, `class_weight="balanced"` — beat Random Forest and Logistic Regression on validation phishing F1 |
| **Test results** | Reserved test set (46,632 URLs, unseen domains): accuracy 0.8218, phishing precision 0.8808, recall 0.6689, F1 0.7604, ROC-AUC 0.8495; HTTPS-only F1 0.8405 |
| **Features** | 10 URL features — IsHTTPS is extracted but **excluded**, so HTTPS alone never counts as safe |
| **Verdict tiers** | Safe < 0.35 · Suspicious 0.35–0.75 · Phishing ≥ 0.75 |

## 8. Troubleshooting

| Problem | What to do |
|---|---|
| `401` on `/predict` | You are not logged in, or the token expired (7 days). Log in again on the website — it stores a fresh token. |
| `429` on `/predict` | Monthly limit reached. Tick "Pay with 1 token" on the Scan page (Website v4.1 + Backend v3.1), upgrade your plan on the website (demo switch), or wait for the 1st of next month. |
| `Model not loaded` / 503 | `models/phishing_model.joblib` is missing. Copy it from Backend v2, then restart the API. |
| `Address already in use` on port 8000 | Another copy is running. Stop it, or start with `--port 8001` and change the API URL in the website's `app.js`. |
| `ModuleNotFoundError` | You are not using the venv. Use `.venv\Scripts\python.exe` / `.venv\Scripts\uvicorn`, or activate it first. |
| Extension now gets 401 | Expected if it is Extension v3 (sends no token). Extension v3.1 sends its login token and works with v3.1. |

## 9. Known limits (stated honestly)

- **No real payment.** Plan change is a demo switch anyone can
  call with a valid token. Do not charge real money with this code.
- **Local demo:** the API runs on `127.0.0.1:8000` and stores
  users in a local SQLite file. Hosting it publicly needs a
  server, restricted CORS, rate limiting, HTTPS, and a real
  payment system — plus a proper secret / session store.
- **Tokens are a website-side demo balance.** The backend does NOT store token balances server-side — it trusts the website to spend 1 Token per token check, and it does not check how many Tokens you have. Do not use this for real paid scans without a server-side token ledger.
- **Extension v3 gets 401** against this backend (it sends no
  token). Extension v3.1 sends its login token and works with v3.1.
- **URL-only detection**, as in v2: the model never fetches the
  page. Probabilities are raw model vote fractions, not calibrated.
- **No accuracy number is promised in advance.** The numbers in
  `reports/training_report.md` are the measured results of the
  v2 training run, unchanged in v3.

## 10. What is next

- **Mobile app:** same checker + login, same endpoints. (Extension v3.1 already sends its login token — done.)
- **Server-side token ledger:** store token balances on the backend so a token cannot be spent twice / invented in the browser.
- **Real payment:** Stripe (or similar) for Pro / Premium, so
  plan change is not just a demo switch.
- **Future detection layers:** domain age / WHOIS, Safe Browsing /
  PhishTank reputation, page-content checks — as extra signals.

**One-line summary for a report:**
> PhishGuard v3.1 is a FastAPI backend that scores any URL as Safe,
> Suspicious or Phishing with a probability and human-readable
> reasons, and now also has user accounts: sign up, log in, and
> check URLs up to your plan's monthly limit — Free 5, Pro 100,
> Premium 1,000, doubled for the first 100 users — and Tokens now buy extra scans past the monthly limit. It is trained on
> the PhiUSIIL dataset (UCI 967) with domain-grouped validation,
> compares Random Forest, Extra Trees and Logistic Regression,
> selects by phishing F1-score, and fixes the old HTTPS flaw by
> never letting HTTPS count as safe.
