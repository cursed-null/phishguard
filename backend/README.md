# PhishGuard Backend v3.1 — with accounts + Tokens

Backend v3 (same ExtraTrees model, same verdicts, same accounts) **plus Tokens that actually buy extra scans**.

## Plans (per month)

| Plan | Limit | Early Bird (first 100 users) |
|---|---|---|
| Free | 5 checks | **10** |
| Pro | 100 checks | **200** |
| Premium | 1,000 checks | **2,000** |

First 100 registered users get **double** their monthly limit, plus
an Early Bird badge. Usage resets on the 1st of every month (UTC).

## Endpoints

| Endpoint | Auth | What it does |
|---|---|---|
| `GET /` | — | Service info + plan table |
| `GET /health` | — | Model loaded? Registered users? |
| `POST /auth/signup` | — | `{email, password, plan?}` → token + user |
| `POST /auth/login` | — | `{email, password}` → token + user |
| `GET /auth/me` | Bearer token | Your plan, limit, used, remaining |
| `POST /auth/plan` | Bearer token | Change plan (demo — **no payment taken**) |
| `POST /predict` | **Bearer token required** | Verdict + usage |

`/predict` without a valid token → **401**. Over your monthly
limit → **429** ("Monthly limit reached — upgrade to continue"),
and the model is not run and the call is not counted — unless
`use_token` is true: then the check runs, is not counted, and the
response has `"paid_with_token": true`.

## Quick start (VS Code, Windows)

```powershell
cd phishguard-backend-v3.1
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Then check `http://127.0.0.1:8000/health` — it should say `healthy`.

**PowerShell blocked the activate script?** Use
`.venv\Scripts\python.exe` and `.venv\Scripts\pip.exe` directly
(no activation needed), or run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first.

## Test accounts (create them yourself)

```bash
# 1st account = Early Bird, Free limit 10
curl -X POST http://127.0.0.1:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"free@test.com","password":"Test1234","plan":"free"}'
```

No `users.db` is shipped — it is created fresh on first start.
To start over (test the Early Bird rule again):
```bash
python reset_users.py --yes
```
then restart the API.

## Files

| File | Role |
|---|---|
| `app.py` | FastAPI app + auth + limit enforcement + `use_token` |
| `start-backend-v3.1.bat` | Double-click starter (Windows) — venv, install, run on port 8000 |
| `auth.py` | Plans, PBKDF2 password hashing, tokens |
| `db.py` | SQLite: users, sessions, usage |
| `detector.py` / `features.py` | Same ML detector as Backend v2 |
| `train_model.py` | Retraining (needs `data/` from Backend v2 — see `data/README.md`) |
| `models/phishing_model.joblib` | Trained model (54 MB, included) |
| `reset_users.py` | Delete `users.db` to start over (testing only) |
| `reports/` | Backend v2 training report (unchanged) |

## Security notes (read before any public use)

- Passwords are hashed with **PBKDF2-HMAC-SHA256, 200,000
  iterations, per-user salt** (stdlib only, no new dependency).
  Plain passwords are never stored.
- Tokens are opaque random tokens in SQLite, expiring after 7 days.
- **No real payment** is included — plan change is a demo switch.
- **Tokens are a website-side demo balance** (localStorage) — the backend does not store token balances server-side.
- The Chrome **extension v3.1** sends its login token and `use_token: false` by default, so it works with v3.1 and its counting is unchanged. Extension v3 (no token) still gets **401**.
- Backend v3 is untouched — **do not run v3 and v3.1 together, both use port 8000.**

Full guide: `COMPLETE_SETUP.md` — tiers, endpoints, test script,
troubleshooting, and the presentation paragraph.
