# PhishGuard — Defensive Phishing Detection System

> **Know before you click.** PhishGuard checks a URL *and* the page behind it, and gives a clear verdict — **Safe / Suspicious / Phishing** — with a score and reasons, before you trust it.

A defensive cybersecurity project: a Chrome extension, a FastAPI machine-learning backend, and a multi-page web app, all sharing one `/predict` API. Built to protect users from phishing URLs and fake login pages — not to attack anyone.

**Live demo:** add a 2-minute video link here once recorded — website scan of `google.com` (Safe) and `goog1e-login.com` (Phishing), plus the extension popup.
**Screenshots:** add 3 here — Home page checker, a Phishing result, the extension popup (red / yellow / green).

---

## What it protects

Phishing is still the most common way accounts get stolen: a link that looks almost right, a login page that looks almost real. PhishGuard's job is to catch that *before* the user types a password.

- **URL check:** 11 URL features (domain length, subdomains, obfuscation, digits, `?` / `=` counts, IP-as-domain, TLD length, HTTPS — see below).
- **Site check (extension):** the page itself — e.g. a password form on a page whose brand doesn't match the domain. A Safe-looking URL with a password-stealing form is still flagged Phishing.
- **Clear verdict, not a black box:** Safe `< 0.35`, Suspicious `0.35–0.75`, Phishing `≥ 0.75`, with a score and human-readable reasons.

## How it works

```
Chrome extension (v3.2) ─┐
                         ├─► POST /predict ─► FastAPI backend (v3.1) ─► ExtraTrees model
Website (v6) ────────────┘        ▲  (login token required)        + lookalike / brand layer
                                  └─ accounts, monthly limits, tokens
```

- **Backend:** FastAPI, Python. One `/predict` endpoint used by the extension, the website, and the Flutter mobile app v2.
- **Extension:** Manifest V3, v3.2.0. Auto-scans pages, 300×300 px popup — red + 3 alarm beeps for Phishing, yellow + 1 soft beep for Suspicious, green, no sound, auto-dismiss for Safe. Local check first; it only calls the backend when the local check is unsure (Suspicious / borderline), so it doesn't burn the user's monthly limit. Login in the extension, token stored only (password never stored, 7-day expiry). Spatial Depth 3D look, matching Website v6.
- **Website:** v6, 9 pages (Home, Scan, Pricing, Tokens, Account, About, Details, Login, Signup). Light, clean, shopping-style design — white/blue, checker first on Home — after teacher feedback that the earlier dark hacker theme looked like a *hacking* site, not a *safety* site. Spatial Depth 3D: Bento grid, cards that tilt with the mouse, 3D buttons.
- **Accounts & limits:** Free 5 checks/month, Pro 100/month, Premium 1,000/month. First 100 users (Early Bird) get double: 10 / 200 / 2,000. Tokens: 1 token = 1 extra scan past the monthly limit (5 welcome tokens; packs 10 / 50 / 100, demo only, no real payment yet).
- **Mobile app:** Flutter v2, Android + iPhone, same account, limits, and tokens as the website and extension. Paste a link to check it; share-to-check from another app is not in v2 yet (that is the v3 step), and a real iPhone build needs a Mac with Xcode.

## Model — measured results, honestly

| | |
|---|---|
| **Dataset** | PhiUSIIL Phishing URL Dataset (UCI ID 967) — 235,370 URLs after dedup: 100,520 phishing / 134,850 legitimate |
| **Model** | ExtraTrees, 300 trees (chosen over Random Forest / Logistic Regression on phishing F1) |
| **Test set** | 46,632 URLs, domains never seen in training (reserved test) |
| **Accuracy** | **0.8218** |
| **Phishing precision** | **0.8808** |
| **Phishing recall** | **0.6689** |
| **Phishing F1** | **0.7604** |
| **ROC-AUC** | **0.8495** |
| **HTTPS-only subset** | F1 0.8405, accuracy 0.9149 |

Full numbers: `backend/reports/training_report.md` (+ `training_report.json`).

**Honest limits — these matter, and I don't hide them:**
- Recall ~0.67 means about a third of phishing URLs are missed by the model alone — that's why a lookalike/brand layer sits on top of it.
- Probabilities are raw model votes, not calibrated.
- `IsHTTPS` is deliberately **not** a model feature — HTTPS alone never counts as Safe (see "Two bugs I fixed" below).
- Token balance is currently website-side (localStorage); the backend trusts the website to spend 1 token per token check. No server-side token ledger yet, no real payment.

## Two bugs I fixed (the thinking, not just the building)

**1. The HTTPS flaw.** The first model treated HTTPS as a safety signal. Attackers use HTTPS too. I removed `IsHTTPS` as a feature and retrained — HTTPS-only F1 rose to 0.8405. Lesson: a feature that looks helpful can be the flaw.

**2. Tokens double-charging.** Tokens were advertised as "1 token = 1 extra scan", but at the monthly limit the Check button was disabled (backend 429 before the model ran), and below the limit one scan cost *both* a monthly check *and* a token. Backend v3.1 adds `use_token` to `/predict`: a token check skips the 429 gate, doesn't count toward monthly usage, returns `paid_with_token: true`, and the website only spends the token after a successful check. Tested live: 16/16 backend, 7/7 website.

## Project structure (for the public repo)

```
phishguard/
  backend/      — FastAPI + ExtraTrees model (v3.1: app.py, detector.py, features.py,
                  auth.py, models/phishing_model.joblib, reports/training_report.md)
  extension/    — Chrome extension v3.2 (Manifest V3)
  website/      — Website v6 (9 pages, app.js, nav.js, styles.css, tilt.js)
  backend/reports/ — training_report.md + demo_test_results.json
  README.md     — this file
```

Clean out before publishing: no `__pycache__`, no `.venv`, no `users.db`, no test accounts, no zips inside zips, and no nested folder with the same name inside itself (flat folders only).

## Run it locally

1. **Backend:** in `backend/`, create a venv, `pip install -r requirements.txt`, run the starter (or `uvicorn app:app --host 127.0.0.1 --port 8000`). Check `http://127.0.0.1:8000/health` — healthy, version 3.1.0.
2. **Website:** double-click the website starter (serves port **8002** — not 8001, where an old version may still run), open `http://127.0.0.1:8002/`, sign up.
3. **Extension:** `chrome://extensions` → Developer mode → Load unpacked → pick the `extension/` folder. Log in in Settings with the same account.
4. Try it: `google.com` → Safe; `goog1e-login.com` → Phishing. **Never test by visiting a fake phishing domain in the browser** — those domains don't resolve; paste the URL into the checker / backend instead.

## Ethics / scope

Built for defence only. No live phishing sites, no real credentials, no attacks on real systems. Test URLs are fake examples or from public datasets only (PhiUSIIL / PhishTank / URLhaus feeds, sent to `/predict`, never hosted as a scam page). The local demo login page does nothing and sends/saves no data.

## Skills

Python · FastAPI · scikit-learn (ExtraTrees) · Chrome Extensions (Manifest V3) · JavaScript · SQLite · threat modelling · testing & measurement

## What's next

Share-to-check in App v3 · server-side token ledger · calibrated probabilities · higher recall without losing precision.
