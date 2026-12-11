# PhishGuard Website v6 — Complete Setup Guide (Spatial Depth 3D)

## Say this in your presentation

> PhishGuard is a phishing URL detector that gives a clear, explainable
> answer for any website: Safe, Suspicious, or Phishing, with a
> probability score and the reasons behind it. It is trained on the
> PhiUSIIL phishing URL dataset, compares Random Forest, Extra Trees
> and Logistic Regression, and keeps the best model by phishing
> F1-score. It is also a real product: users sign up for a plan
> — Free 5 checks a month, Pro 100, Premium 1,000 — and the first
> 100 users get double their limit. Tokens give you extra scans
> beyond your monthly limit, one token for one scan — and in v4.1
> with Backend v3.1 they really do: a token check skips the
> monthly limit and is not counted. One FastAPI
> backend serves the Chrome extension, this website, and the
> Flutter mobile app, all on the same `/predict` endpoint.
>
> Website v6 is the Spatial Depth redesign: the same safe, light
> look, now with real 3D depth — a Bento Grid home page, cards
> that tilt toward your mouse, and buttons that press down when
> you click them.

---

## 1. What changed in v6 — and why

On 2026-12-08 cursed looked at 4 UI designs, then 5 fully-3D designs, on a preview page. He asked for the recommendation with 5 stars. The recommendation was **Spatial Depth** — light Minimal SaaS + Bento Grid, with real 3D depth — and he said yes to rebuilding the website in it.

| | v5 (Safe & Smooth) | v6 (Spatial Depth 3D, this folder) |
|---|---|---|
| Theme | Light: white / light blue-grey `#f8fafc`, blue `#2563eb` | **Same light colours — still safe, still professional, still what sir asked for. No dark / hacker look.** |
| Layout | Hero 2 columns, then 4 stat cards, 3 feature cards | **Bento Grid on Home: the checker is the big tile, the example result is a tall tile, stats / features / pricing are smaller tiles of different sizes** |
| Cards | Flat white cards, soft shadow, 0.2s hover lift | **3D cards: layered shadows (near + mid + far), top highlight edge, pointer tilt up to 6° toward the mouse, lift on hover. Result card pops in 3D when it appears.** |
| Buttons | Blue, flat, hover lift 1px | **3D buttons: a raised face, a darker edge underneath, a soft far shadow. Hover lifts them; pressing pushes them down flat — like a real button.** |
| Shield | Small blue shield, flat | **Same blue shield, with a soft 3D drop shadow; it lifts and tilts slightly on hover** |
| Verdicts | Soft green / amber / red cards | **Same soft colours — only the depth changed. Safe green, Suspicious amber, Phishing red, with deeper 3D shadows** |
| Motion | 0.2s hover lift + loading spinner | **Pointer tilt (mouse only), result pop-in, button press. Tilt is OFF on touch screens and when `prefers-reduced-motion` is set.** |
| Function | Login, `/predict` with `use_token`, plans, tokens | **Unchanged — `app.js` and `nav.js` are byte-identical to v5. New file `tilt.js` only adds tilt; it makes no API calls and changes no logic.** |

What v6 is NOT: it is not the dark hacker look from v3/v4. The teacher said that look made the site look like a hacking website, not a defending / safe website — v6 keeps the light, safe look and only adds depth.

## 2. What is inside this folder

| File | Role |
|---|---|
| `index.html` | Home: Bento Grid hero (checker big tile + example Safe result tile), trust strip, stats, how it works, why PhishGuard, pricing preview, footer |
| `scan.html` | Dedicated Scan page: URL checker, 3D result card, 11 demo URL buttons, recent checks |
| `pricing.html` | Subscriptions: Free / Pro / Premium 3D cards, Early Bird double badge, upgrade/downgrade buttons (`POST /auth/plan`, demo) |
| `tokens.html` | Tokens: balance, packs 10 / 50 / 100 (demo, no payment), how tokens work, token history |
| `account.html` | Account / Dashboard: profile, plan, usage bar, tokens left, scan-history table, settings, logout |
| `about.html` | About: mission, who it is for, what it is / is not, how the project is built |
| `details.html` | Details / How It Works: 11 features table, dataset, algorithm, measured results, honest limits |
| `login.html` | Log in page (email + password) |
| `signup.html` | Sign up page (email + password, plan choice) |
| `styles.css` | Spatial Depth styles — rewritten for v6. Plain CSS, no framework, no CDN |
| `tilt.js` | NEW: pointer tilt for `[data-tilt]` cards (mouse only, max 6°, off on touch / reduced-motion). No logic, no API calls |
| `app.js` | Byte-identical to v5: auth, token in localStorage, `POST /predict`, `/auth/me`, usage, plan change, demo URLs, scan history, token balance |
| `nav.js` | Byte-identical to v5: highlights the current page in the top nav |
| `start-website-v6.bat` | Double-click starter, serves port 8002, handles a nested folder |
| `README.md` | Short version of this guide |
| `COMPLETE_SETUP.md` | This file |

No build step. No `npm install`. Plain HTML / CSS / JavaScript. No external images, fonts or CDN — shield is a small blue inline SVG, so the site works offline.

---

## 3. How to run it

### Step 1 — Start Backend v3.1 first

Backend v3.1 is in `phishguard-backend-v3.1` — **not Backend v3**. v6 needs v3.1 for token bypass; against v3 a token check still counts and still gets 429 at the limit. **Do not run v3 and v3.1 at the same time — both use port 8000.** Easiest: double-click `start-backend-v3.1.bat` inside the backend folder and leave its window open. **Watch out for the nested-folder trap** the user hit on 2026-12-06: the downloaded folder can contain another folder with the same name, and `app.py` and `requirements.txt` are in the *inner* folder, not the outer one. If `pip install -r requirements.txt` says "No such file" or uvicorn says "Could not import module app", run `dir` — if you do not see `app.py`, go one folder deeper:

```powershell
cd "C:\Users\wasif faraz\OneDrive\Desktop\phishing_url_detector\phishguard-backend-v3.1\phishguard-backend-v3.1"
dir
```

Then, from that inner folder (your `.venv` is in the outer folder, so use `..\`):

```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Leave that terminal running. Check `http://127.0.0.1:8000/health` says `healthy` and `model_loaded: true`, and `/` says version `3.1.0`. This website needs **Backend v3.1** (v2 has no accounts, so signup would fail; v3 has no token bypass).

### Step 2 — Open the website

- **Double-click `start-website-v6.bat`** in this folder — it serves port **8002** and opens `http://127.0.0.1:8002/` in Chrome, or
- In this folder, run `python -m http.server 8002` and open `http://127.0.0.1:8002/`
- **Do NOT use port 8001** — the old Website v3 server may still be running there, and opening 8001 shows the old single-page v3, not v6. **Stop Website v5 / v4.1 first** — they also use port 8002, so only one website can run at a time.

The API address is at the top of `app.js` (`API_BASE_URL = 'http://127.0.0.1:8000'`). Change it there if the backend runs on another host or port.

### Step 3 — Sign up and check a URL

1. Click **Sign up**, enter an email and a password (at least 6 characters), pick a plan (Free is the default), and submit. The **first account you create is the Early Bird** — Free limit 10 instead of 5. You also get a 5-token welcome bonus.
2. You are taken to your **Account** dashboard, which shows your email, plan, and usage.
3. Go to **Scan**, paste a URL and click **Check** — or click a demo button. The result card pops in 3D and shows the verdict, % score, reasons, and your usage after that check.
4. **Feel the 3D:** move your mouse slowly over the Home tiles, the stat cards, and the plan cards — they tilt toward your cursor. Press a blue button and watch it push down. On a phone / touch screen there is no tilt (touch has no hover), but the buttons still press and the cards still lift.

---

## 4. Plans and tokens — how they work

### Plans (counted by the backend, per calendar month)

| Plan | Monthly limit | Early Bird (first 100 users) |
|---|---|---|
| Free | 5 checks | **10** |
| Pro | 100 checks | **200** |
| Premium | 1,000 checks | **2,000** |

- Usage is counted by the **backend**, per user per calendar month (UTC). It resets on the 1st of every month.
- Only successful checks are counted. A blocked check (over the limit) does not run the model and is not counted.
- Your token is stored in the browser's **localStorage** and expires after **7 days** — then log in again. Logging out clears it.
- **No real payment.** The "Choose Pro / Premium" buttons call `POST /auth/plan` on Backend v3.1 — a demo switch. Real payment (Stripe etc.) is future work.

### Tokens (they work, with Backend v3.1)

- **1 token = 1 extra scan — and it really bypasses the limit now.** On the Scan page, tick "Pay with 1 token instead of a monthly check". The website sends `{url, use_token: true}`; Backend v3.1 skips the 429 limit gate, runs the model, and does **not** count the check toward your monthly limit. The token is spent only *after* a successful check, and the result line says "Paid with 1 token." A token check below the limit also does not count — so it never double-charges you.
- **At the limit, Check stays enabled** when the token checkbox is ticked and your balance is ≥ 1. Untick it (or run out of tokens) and Check is disabled again at the limit.
- **Welcome bonus:** every new visitor gets **5 tokens**, saved in this browser (localStorage key `phishguard_tokens`).
- **Packs:** 10 / 50 / 100 tokens on the Tokens page — demo only, no payment is taken. Clicking a pack adds the tokens straight away and logs it in Token history.
- **Balance** is shown on the Tokens page and in your Account dashboard. **Token history** is shown on the Tokens page (localStorage, max 50 entries).
- **Honest limit — read this before a demo:** token balance is still stored in **this browser only** (localStorage, key `phishguard_tokens`), not on the server. Backend v3.1 trusts the website to spend 1 Token per token check and does not check your balance server-side. Packs are still demo-only, no payment is taken. And token bypass needs **Backend v3.1** — against the older Backend v3 a token check still counts and still gets 429 at the limit.

### What happens when the limit is reached

The page shows **"Monthly limit reached — upgrade to continue"**. If you have tokens, tick **"Pay with 1 token"** and Check stays enabled — the check runs and is not counted. Without a token, upgrade your plan on the Pricing page, or wait for the 1st. Demo buttons also use 1 check each (or 1 token if the box is ticked), so use them sparingly on a Free account.

---

## 5. How it works — the full flow

```
You sign up / log in (login.html / signup.html)
        |
        |  token saved in localStorage (7 days)
        v
You paste a URL and click Check (scan.html, or Home -> Scan)
        |
        |  POST /predict {"url": "..."} + Authorization: Bearer <token>
        v
Backend v3.1: 1. token valid?  No  -> 401 (log in again)
             2. use_token? Yes -> skip the limit gate, run the model,
                do NOT count, return paid_with_token: true
             2. used < limit? No  -> 429 (limit reached, model NOT run)
             3. run the model -> verdict + usage {used, limit, remaining}
        |
        v
Website shows: verdict badge, %, reasons, decision_source,
model_version, and your usage after this check. The check is
also saved to your persistent scan history (localStorage).
```

The same `/predict` endpoint powers the Chrome extension, this website, and the Flutter mobile app. The detector is built once and reused everywhere — the website adds no new detection code of its own.

---

## 6. Test it

### Test URLs — paste these into the checker, do NOT visit them

The fake phishing domains do **not** exist as real websites — the detector scores the URL text itself, so paste them, do not open them in a tab (you will only get "site can't be reached").

Phishing — expect red:
```
https://goog1e-login.com
https://paypal-secure-verify.xyz/login
http://185.220.101.45/secure/login?user=test
https://secure-apple-support.com/verify
```

Suspicious — expect yellow:
```
https://bit.ly/3example
https://google.com.evil.com/login
```

Safe — expect green:
```
https://www.google.com
https://www.wikipedia.org
https://www.microsoft.com
https://www.example.com
```

### 2-minute demo

1. Start Backend v3.1, open the website on port 8002, sign up as `free@test.com` / `Test1234` (first account = Early Bird).
2. On the Scan page, click `www.google.com` (Safe, green) and `goog1e-login.com` (Phishing, red) — watch the usage go 1/10, then 2/10, and both checks appear in Recent checks and in Account > Scan history. Watch the result card pop in 3D.
3. Move your mouse over the Home tiles and the plan cards — they tilt toward your cursor. Press a button — it pushes down.
4. On the Tokens page, click "Get 10 tokens" — balance goes 5 → 15. On Scan, tick "Pay with 1 token", check a URL, and watch the balance drop by 1 **and** the monthly usage stay the same.
5. **Token-at-the-limit test:** use up the Free limit (10 checks for the Early Bird account), then tick "Pay with 1 token" and check another URL — it should succeed, say "Paid with 1 token", and usage should stay 10/10. Untick the box and the same check should give 429.
6. On the Pricing page, click **Choose Pro** — the badge and limit change to Pro 200 (Early Bird double).
7. Log out, sign up as a second user, and compare — no Early Bird badge, Free limit 5.

### What was tested for v6 (2026-12-08, build time)

- **`app.js` and `nav.js` byte-identical to v5** (verified with `diff`); `node --check` passes for `app.js`, `nav.js`, and new `tilt.js`.
- **Stubbed logic checks 8/8 pass:** `predictUrl` sends `{url, use_token}`, POST `/predict`, 401 / 429 handling, Early Bird, token balance in localStorage, verdict thresholds 0.35 / 0.75, Safe / Suspicious / Phishing strings.
- **Tilt checks 4/4 pass:** max tilt 6°, `pointer: fine` gate (mouse only), `prefers-reduced-motion` gate, pointer-leave reset.
- **HTML parse, all 9 pages: no unclosed tags.** All IDs `app.js` needs are present (none missing, none added). Every page links to all 9 pages and loads `styles.css` + `tilt.js`.
- **Served live on port 8002: 13/13 files returned 200** (all 9 pages, `styles.css`, `app.js`, `nav.js`, `tilt.js`); Home shows "Know before you click." and 19 `data-tilt` elements on Home.
- **No live Backend v3.1 test was run for v6** — Backend v3.1 was not running at build time (`curl http://127.0.0.1:8000/health` failed). The v4.1 live test against Backend v3.1 (7/7, token-at-limit, usage unchanged) still stands for the identical `app.js`; run the 2-minute demo above once Backend v3.1 is up to confirm end-to-end in Chrome. The tilt effect was verified by reading `tilt.js` and the CSS only, not by moving a mouse in Chrome — try it yourself on Home and Pricing.

---

## 7. Dataset and algorithm (unchanged from v1–v5)

| | |
|---|---|
| **Dataset** | PhiUSIIL Phishing URL Dataset, UCI ID 967 — 235,370 rows after dedup: 100,520 phishing / 134,850 legitimate |
| **Algorithm** | ExtraTrees, 300 trees, `class_weight="balanced"` — beat Random Forest and Logistic Regression on validation phishing F1 |
| **Test results** | Reserved test set (46,632 URLs, unseen domains): accuracy 0.8218, phishing precision 0.8808, recall 0.6689, F1 0.7604, ROC-AUC 0.8495; HTTPS-only F1 0.8405 |
| **Features** | 10 URL features — IsHTTPS extracted but **excluded**, so HTTPS alone never counts as safe |
| **Verdict tiers** | Safe < 0.35 · Suspicious 0.35–0.75 · Phishing ≥ 0.75 |

## 8. Troubleshooting

| Problem | What to do |
|---|---|
| "Log in first" / 401 on every check | Your token expired (7 days) or the backend was reset (`reset_users.py` deletes all users). Log in again — or sign up again if the database was reset. |
| "Monthly limit reached" | You used up this month's checks. Tick "Pay with 1 token" (needs Backend v3.1) to keep checking, upgrade on the Pricing page, or wait for the 1st. |
| "Backend offline" | Backend v3.1 is not running. Start it (§3, Step 1) and check `/health`. |
| Wrong backend? | Website v6 needs **Backend v3.1**. Backend v2 has no `/auth/*` endpoints — signup will fail. Backend v3 has no token bypass — token checks still count there. |
| Token balance is 0 / missing | Tokens live in this browser's localStorage. A different browser, private window, or cleared site data starts again at the 5-token welcome bonus. |
| I changed the backend port | Change `API_BASE_URL` at the top of `app.js` to match. |
| Page looks plain / no styling | Open the site through `http.server` (§3, Step 2) or double-click `index.html` from the *same* folder as `styles.css` — if `styles.css` is in a different folder, the page has no styling. |
| Cards do not tilt | Tilt needs a mouse. On a phone / touch screen there is no tilt by design. On a computer, check you are on port 8002 (v6), not 8001 (old v3) — and that `tilt.js` is in the same folder as the pages. |
| Motion feels too much | Turn on "Reduce motion" in your computer's accessibility settings — v6 turns tilt and the result pop-in off automatically. |

## 9. Known limits (stated honestly)

- **Tilt is mouse-only.** Touch screens get the 3D shadows and button press, but no pointer tilt — there is no hover on touch.
- **No real payment.** Anyone with a valid token can switch to Premium for free, and anyone can click a token pack for free. Do not charge real money.
- **Tokens are a website-side demo balance.** They are stored in localStorage, not on the backend — the backend trusts the website to spend them. With Backend v3.1 they do bypass the monthly limit; with Backend v3 they do not.
- **Local demo:** the API runs on `127.0.0.1:8000`, users live in a local SQLite file, tokens in localStorage. Hosting publicly needs a server, restricted CORS, HTTPS, a real payment system, and a proper session store.
- **URL-only:** the model never fetches the page. The extension v3's page-content checks are not in this website.
- **Demo URLs:** the fake phishing domains mostly do not resolve as real websites — test them with the demo buttons (URL text to `/predict`), not by opening them in a tab.

## 10. What is next

- **Server-side token ledger:** store token balances on the backend so tokens cannot be invented in the browser.
- **Real payment:** Stripe (or similar) for Pro / Premium and for token packs.
- **Password reset / email verification:** not in v6 — a user who forgets their password cannot recover the account yet (reset the database with `reset_users.py --yes` in a demo).
- **Same Spatial Depth look for the Flutter app:** App v1 uses the flat v5 look; a v2 could carry the 3D cards and buttons over.

**One-line summary for a report:**
> PhishGuard Website v6 is the Spatial Depth 3D rebuild of the v5 Safe & Smooth website — the same light, professional, teacher-safe look, now with a Bento Grid home page, 3D cards that tilt toward the mouse, and 3D buttons that press down, with the same signup, login and monthly limits (Free 5, Pro 100, Premium 1,000, doubled for the first 100 users) plus a token system that works (1 token = 1 extra scan past the monthly limit, with Backend v3.1), on the same ExtraTrees model trained on the PhiUSIIL dataset (UCI 967), with the same Safe / Suspicious / Phishing verdicts and the same `/predict` endpoint as the Chrome extension and the Flutter app.
