# PhishGuard — Chrome Extension v3.2

Spatial Depth 3D look, matching Website v6 — same login, same smart backend use (Option C: "backend only when unsure"), built on v3.1.

## What is new in v3.2 — theme only, no logic change

Cursed chose **Spatial Depth** on 2026-12-08 — the 5-star recommendation from the UI preview page — and asked for the extension in the same look as Website v6. So v3.2 is a **light 3D redesign of the v3.1 dark popup**:

- **Light, safe, professional** — white / very light blue-grey `#f8fafc`, trustworthy blue `#2563eb`, dark text `#0f172a`, exactly the Website v6 palette. Teacher (sir) feedback still applies: the dark hacker look made the site look like a hacking tool, not a defending/safe one — v3.2 does **not** go back to dark/neon.
- **Everything in 3D, gently** — 3D raised cards with layered shadows, 3D buttons (blue face, darker edge underneath, press down on click), content that pops toward you on hover. **Tilt is max 3°** (new `tilt.js`, mouse-only, off on touch and when `prefers-reduced-motion` is set) — half the website's 6°, on purpose: the popup is small (390 px wide, 300×300 px alert), so a big tilt would look messy and make text hard to read.
- **Popup** — light white 3D card, account bar, engine status, website card and result card all raised; Safe = soft green, Suspicious = soft amber, Phishing = soft red, same soft colours as the website. Also fixed: the risk progress bar now has real CSS (`.progress-background` / `.progress-bar` / `.risk-scale` were used in `popup.html` but never styled in v3.1).
- **Alert popup (300×300 px)** — now a light 3D card: white face, dark text, the verdict colour only as a top edge, icon circle and 3D buttons. Still unmistakable — red Phishing, yellow Suspicious, green Safe — and the **sounds are unchanged**: Phishing 3 loud beeps, Suspicious 1 soft beep, Safe silent, auto-dismiss ~4 s.
- **Warning page** — same red Phishing warning, as a clean light 3D card with a big 3D "Go back to safety" button, not a dark red page.
- **Options / Settings** — login, plan, usage, toggles — same light Bento / 3D cards and 3D buttons.
- **System fonts only, no external images/fonts/CDN, works offline.**

### What did NOT change (verified by diff — see "Files")
`detector.js`, `background.js`, `popup.js`, `options.js` and `warning.js` are **byte-identical to v3.1** (same md5). `content.js` differs **only** in `showAlert()` presentation (alert colours, card style, buttons, gentle tilt) — site signals, beep code, timers and messages are untouched. Same manifest permissions, same hosts, same Option C rule, same thresholds, same sounds, same 300×300 px popup, same badge, same 10-minute cache, same 7-day token.

## What is new in v3.1

### 1. Login — same account as the website
- **Options → Account:** log in (or sign up) with the same email + password you use on the website / Website v3.
- Only the **login token** is stored (`chrome.storage.local`, 7-day expiry). **Your password is never stored.**
- The popup shows your account: email, plan, Early Bird badge, and usage — e.g. `3 / 10 used this month`.
- Token lasts 7 days. After that the extension asks you to log in again.
- Without a login, Backend v3.1 answers 401 and the extension uses the local check only — it never silently pretends the ML model ran.

### 2. Smart backend use — Option C (backend only when unsure)
Auto-scan runs the **free local check first** (URL heuristic + site signals, in the browser only). Backend v3.1 `/predict` is called **only** when the local result is unsure:

| Local result | Backend called? |
|---|---|
| Clearly Safe — combined score < 0.25, no strong site signal | **No** — Safe, no usage counted |
| Borderline — 0.25–0.35 | **Yes** |
| Suspicious — 0.35–0.75 (incl. lookalike / shortener / IP flagged Suspicious) | **Yes** |
| Strong site signal — password form + brand mismatch, or password form + cross-domain form action | **Yes** — even if the combined score is already ≥ 0.75, a password-stealing form is too serious to trust the local check alone |
| Clearly Phishing — ≥ 0.75, no strong site signal | **No** — Phishing from the local check, the check is saved |
| Trusted domain (google.com, wikipedia.org, …) | **No** — never |

This is why auto-scan does **not** burn a Free account's 5 checks in the first 5 page loads. Most ordinary pages are clearly Safe and cost nothing.

**Manual Scan always calls the backend when you are logged in** — you asked for it, so it counts as 1 check. If you are not logged in, Manual Scan shows "Please log in in Settings" and returns the local result only.

### 3. 401 / 429 handling
- **401 (token missing / expired / invalid):** the token is cleared, the popup and Options say "Please log in again", the local check is used, and the extension does **not** retry in a loop.
- **429 (monthly limit reached):** the popup says "Monthly limit reached — upgrade to continue", backend calls stop until next month or a plan upgrade, and the local check still works. Blocked calls are not counted.
- **Backend offline:** local check only, as in v3.

## Plans (Backend v3.1 — unchanged)
Free 5 / month, Pro 100 / month, Premium 1,000 / month. First 100 registered users are Early Bird and get **double**: Free 10, Pro 200, Premium 2,000. Usage resets on the 1st of the month. Plan change in the backend is a demo switch — no real payment.

## What v3 already did (kept)
- Site + URL detection, 300×300 px alert popup (Phishing red + 3 alarm beeps, Suspicious yellow + 1 soft beep, Safe green, no sound, auto-dismiss ~4 s), badge, 10-minute cache, trusted-domain exact-match override, lookalike/typosquat check, offline local-heuristic fallback, 3-tier verdict Safe < 0.35 / Suspicious 0.35–0.75 / Phishing ≥ 0.75.
- Sound + popup toggles in Options, auto-scan toggle, thresholds, Test connection (now sends the token when logged in, and explains a 401/429 instead of just "offline").

## Files

| File | Role |
|---|---|
| `manifest.json` | MV3, **v3.2.0**. New file `tilt.js` (3D tilt, max 3°, mouse-only). Permissions: activeTab, tabs, webNavigation, storage (already present — no new permission), scripting. Hosts: `http://127.0.0.1:8000/*`, `http://*/*`, `https://*/*`. |
| `detector.js` | Shared detection + **new v3.1**: `getAuth/saveAuth/clearAuth`, `login`, `fetchMe`, `decideBackendNeeded()`, `analyzeUrlWithSite()`, limit flag, 401/429 handling, `tryBackend` with Bearer token. |
| `background.js` | Auto-scan via the smart scan (site signals first, then `analyzeUrlWithSite`); Manual Scan forces the backend. |
| `popup.html` / `popup.js` / `popup.css` | Toolbar popup + **account bar** (email / plan / usage, or "Not logged in"). Manual Scan messages for login/limit. **v3.2: `popup.css` rewritten (light Spatial Depth), `popup.html` adds `data-tilt` + `tilt.js`; `popup.js` byte-identical to v3.1.** |
| `options.html` / `options.js` | **Account card** (login / signup / logout / usage / Early Bird) + existing settings. **v3.2: `options.html` inline style rewritten (light 3D cards/buttons); `options.js` byte-identical to v3.1.** |
| `content.js` | v3.2: **presentation only** in `showAlert()` — light 3D card, coloured icon circle, 3D buttons, gentle 3° tilt. Site signals, alarm beeps, timers and messages unchanged. No page HTML/passwords ever leave the browser. |
| `warning.html` / `warning.js` | LEGACY full-page warning — kept, not used automatically. **v3.2: `warning.html` rewritten as a light 3D card; `warning.js` byte-identical to v3.1.** |
| `README.md` | This file. |
| `COMPLETE_SETUP.md` | Full setup, smart rule, login, dataset and algorithm. |

## How to load it (unpacked)

1. **Backend v3.1 must be running first** — `start-backend-v3.1.bat` in the `phishguard-backend-v3.1` folder, or `uvicorn app:app --host 127.0.0.1 --port 8000` in that folder. Check `http://127.0.0.1:8000/health` says healthy.
2. Remove or turn off Extension **v3.1** first (same name) — `chrome://extensions` → Remove on the v3.1 card.
3. Open Chrome → `chrome://extensions` → Developer mode ON.
4. Click **Load unpacked** and select this `extension-v3.2/` folder (the folder containing `manifest.json`).
5. Pin PhishGuard in the toolbar.
6. **Log in:** click the PhishGuard icon → Settings (or right-click the icon → Options) → Account → enter the same email + password as on the website → Log in. The Account card should show your plan and usage.

No build step, no bundler, no `npm install` — plain HTML/CSS/JS. **No backend change was needed.**

## How to test

| Test | Expected |
|---|---|
| `https://www.google.com/` (logged in) | Green SAFE, no backend call (trusted), no usage used |
| `https://www.wikipedia.org/` (logged in) | Green SAFE, no backend call (clearly Safe), usage unchanged |
| `https://goog1e-login.com/` (logged in) | Backend called (Suspicious local) → Phishing from the ML model, usage +1, source `backend_model+site_check` or `backend_model` |
| `http://192.168.1.1/login` (logged in) | Red Phishing, local check, **no backend call** (clearly Phishing), usage unchanged |
| `https://goog1e-login.com/` (logged out) | Yellow/Red from local check only, popup says "Log in in Settings to use the ML model" |
| Manual Scan on any page (logged in) | Backend called, usage +1, source `backend_model…` |
| Manual Scan (logged out) | Local result + "Manual Scan needs a login" message |
| Fake login page: password box + "PayPal" in the title, not paypal.com (logged in) | Backend called (strong site signal) → Red Phishing |
| Log out in Options, then visit a Suspicious URL | Local check only, login prompt, no backend call |
| Use up a Free limit (5 checks, or 10 Early Bird) then scan an unsure URL | "Monthly limit reached" message, local check only, no further backend calls |

## Test results (Node, stubbed fetch — backend was down at build time)

**19 PASS, 0 FAIL** (stubbed `fetch` + in-memory storage, re-run for v3.2 with `/tmp/test-v32.js`; the v3.1 list is identical because the logic is byte-identical):
clearly Safe → no backend call; clearly Phishing local → no backend call; Suspicious → backend called with `Authorization: Bearer <token>`, backend verdict + usage used; borderline 0.30 / clearly Safe 0.10 / clearly Phishing 0.85 decisions; strong site signal → backend called even at 0.85; no token + unsure → no backend call, `loginNeeded`; 401 → token cleared, login prompt; 429 → limit flag, then no further backend calls; manual Scan logged in → backend called; manual Scan logged out → login prompt, no call; `fetchMe` returns usage 3/10 Early Bird; login saves token and never stores the password; trusted google.com → no backend call.

**No live Backend v3.1 test was run for v3.2** — the backend was not running at build time. The logic files are byte-identical to v3.1, whose stubbed tests were 19/19 PASS (re-run for v3.2 — see below). Run the live test in COMPLETE_SETUP.md once Backend v3.1 is up.

## API contract (Backend v3.1)

```
POST http://127.0.0.1:8000/auth/login   {"email": "...", "password": "..."}
→ {"token": "...", "token_expires_in_days": 7, "user": {...}}
POST http://127.0.0.1:8000/auth/signup  {"email": "...", "password": "...", "plan": "free"}
→ same shape; first 100 users are Early Bird
GET  http://127.0.0.1:8000/auth/me     Authorization: Bearer <token>
→ {"user": {"email", "plan", "is_early_bird", "monthly_limit", "used_this_month", "remaining_this_month", "resets_on"}}
POST http://127.0.0.1:8000/predict     Authorization: Bearer <token>, {"url": "..."}
→ { verdict, probability, indicators, decision_source, model_version, usage: {used, limit, remaining} }
```
Safe < 0.35 / Suspicious 0.35–0.75 / Phishing ≥ 0.75, 3 s timeout.

## Known limits (honest, not hidden)
- **Token lasts 7 days** — after that, log in again in Options. There is no "remember me forever" in v3.1.
- **Manual Scan always counts** when logged in, even for a clearly Safe page — you asked for it, so it uses 1 check.
- **Clearly Phishing (local, ≥ 0.75) does not call the backend by design** — the local verdict is trusted to save checks. If the ML model would have disagreed, v3.1 will not know. A strong site signal is the exception and does call the backend.
- Site checks are **heuristics, not a full ML page classifier**.
- **Sound may be blocked by Chrome** until you have clicked or typed on the page once; the popup still shows.
- **3×3 inch is approximate**: 300 px at 96 dpi is 3.125 inch; physical size varies with DPI.
- Auto-scan runs on `onCompleted` — a very fast page can render briefly before the popup.
- The badge is per-tab, the cache lasts 10 minutes per URL, and the alert shows once per URL per session for Phishing/Suspicious.

## Test results for v3.2 (Node, stubbed fetch — backend was down at build time)

**19 PASS, 0 FAIL** (`node /tmp/test-v32.js`): clearly Safe → no backend call; clearly Phishing local → no backend call; Suspicious → backend called with `Authorization: Bearer <token>`, backend verdict + usage; borderline 0.30 / clearly Safe 0.10 / clearly Phishing 0.85 decisions; strong site signal → backend called even at 0.85; no token + unsure → no backend call, `loginNeeded`; 401 → token cleared, login prompt; 429 → limit flag, then no further backend calls; manual Scan logged in → backend called; manual Scan logged out → login prompt, no call; `fetchMe` returns usage 3/10 Early Bird; login saves token and never stores the password; trusted google.com → no backend call; verdict boundaries 0.34 Safe / 0.35 Suspicious / 0.75 Phishing; token TTL 7 days; **v3.2 theme check** — light palette `#f8fafc` / `#2563eb`, `tilt.js` MAX 3°, reduced-motion guard, manifest 3.2.0, no dark v3.1 colours left in theme files.

Plus: `node --check` OK on all 7 JS files, manifest JSON valid, **all HTML IDs identical to v3.1** (popup 21, options 23, warning 6 — checked by script), tilt probe: corner pointermove gives exactly `rotateY(3.00deg) rotateX(3.00deg)`, resets on leave.

**No live Backend v3.1 test was run** — run the live test in COMPLETE_SETUP.md §7 once Backend v3.1 is up. No Chrome load test was run in this workspace (no Chrome here) — load it unpacked in Chrome as in "How to load it" above.

## Known limits (v3.2, honest, not hidden)
- **Tilt is gentler than on the website on purpose** — max 3° in the small popup vs 6° on Website v6. On touch screens and with reduced motion there is no tilt at all; depth still shows through shadows and pressable buttons.
- **Trusted domains never call the backend, even on Manual Scan** — v3.1 logic, unchanged. (Google.com is trusted, so a Manual Scan there returns the trusted Safe result with no usage counted.)
- Everything else from v3.1's limits still applies (7-day token, Manual Scan always counts when logged in, clearly Phishing local ≥ 0.75 does not call the backend by design, heuristic site checks, Chrome may block sound until you click, 300 px is approximate, auto-scan runs on `onCompleted`).
- **No Chrome Web Store publishing** — publishing is postponed. Load unpacked only.
