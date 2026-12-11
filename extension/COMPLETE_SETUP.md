# PhishGuard v3.2 — Complete Setup Guide
## Chrome Extension (folder version)

This is PhishGuard Extension **v3.2.0** — Spatial Depth 3D look matching Website v6, same login to Backend v3.1 + smart backend use (Option C: backend only when unsure) as v3.1. The user chose Spatial Depth on 2026-12-08 and "build both" (Website v6 + Extension v3.2) on 2026-12-08 21:43 PKT.

## 0a. What changed from v3.1 (theme only — no logic change)
- Light Spatial Depth 3D theme: white `#f8fafc`, blue `#2563eb`, soft verdict colours — same palette as Website v6, sir-safe, no dark hacker look.
- 3D raised cards, 3D pressable buttons, gentle tilt **max 3°** (new `tilt.js`, mouse-only, off on touch / reduced motion). The 300×300 px alert is now a light 3D card; sounds unchanged (Phishing 3 beeps, Suspicious 1 soft beep, Safe silent).
- `detector.js`, `background.js`, `popup.js`, `options.js`, `warning.js` are byte-identical to v3.1. `content.js` differs only in the alert's colours/style/tilt. Same permissions, same Option C rule, same thresholds, same 7-day token.

## 0. What you need
- Google Chrome
- Backend v3.1 running (see step 1) — the extension needs it for the ML model. Without it, or without a login, the extension still works with its local check only.
- This folder, extracted (not the zip itself): `phishguard-extension-v3.2/`

## 1. Start Backend v3.1 first (no commands to type, if you use the starter file)
1. Copy `start-backend-v3.1.bat` (sent with Backend v3.1) **into** the `phishguard-backend-v3.1` folder.
2. Double-click it. Leave the black window open.
3. Open `http://127.0.0.1:8000/health` in Chrome — it should say healthy.
   - If you prefer commands: in the `phishguard-backend-v3.1` folder, `python -m venv .venv`, `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then `.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000`. Note: PowerShell needs `.\` before a relative path, and the commands must be run **inside** `phishguard-backend-v3.1`, not in its parent folder.
   - Backend v2, v3, v3.1 and v3.2 cannot run at the same time — all use port 8000. Stop the others first.

## 2. Load the extension in Chrome
1. Remove or turn off Extension **v3.1** first — `chrome://extensions` → Remove on the v3.1 card (same name).
2. `chrome://extensions` → Developer mode ON (top right).
3. Click **Load unpacked** and select the `phishguard-extension-v3.2` folder (the folder containing `manifest.json`).
4. Pin PhishGuard in the toolbar.

## 3. Log in (the new v3.1 step)
1. Click the PhishGuard icon → **Settings** (or right-click the icon → Options).
2. At the top, **Account — Backend v3.1 Login**: enter the **same email + password you use on the website** and click **Log in**.
   - New here? Pick a plan (Free / Pro / Premium) and click **Sign up** instead. The first 100 users are Early Bird and get double limits.
3. The Account card should now show your email, plan, Early Bird badge if you have one, and usage, e.g. `3 / 10 used this month`, plus the reset date.
4. Your password is sent once to log in and is **never stored** — only the token is saved, for 7 days. After 7 days, log in again.
5. **Log out** is in the same card. After logging out, backend checks are off until you log in again.

## 4. How the smart backend rule works (Option C)
Auto-scan (on every page load) runs the free local check first — URL heuristic + site signals, all inside the browser. Backend v3.1 is called **only** when the local result is unsure:

- **Clearly Safe, score < 0.25, no strong site signal → no backend call.** No usage counted.
- **Borderline, 0.25–0.35 → backend called.**
- **Suspicious, 0.35–0.75 → backend called.** This includes a lookalike / shortener / IP URL flagged Suspicious.
- **Strong site signal → backend called**, even if the combined score is already ≥ 0.75. Strong means: password form + page claims a brand it is not, OR password form + form sends data to a different domain. A password-stealing form is too serious to trust the local check alone.
- **Clearly Phishing, ≥ 0.75, no strong site signal → no backend call.** The local verdict stands and the check is saved.
- **Trusted domain (google.com, wikipedia.org, …) → never calls the backend.**

When the backend is called, its verdict wins and the result shows `decision_source: backend_model` (or `backend_model+site_check` when site signals were added) plus your usage (`used / limit`).

**Manual Scan** (the Scan button in the toolbar popup) **always calls the backend when you are logged in** — it counts as 1 check even for a clearly Safe page. If you are not logged in, it shows "Manual Scan needs a login" and returns the local result only.

## 5. What happens at 401 / 429 / offline?
- **401 — login expired / invalid / missing:** the token is cleared, the popup and Options say "Please log in again", the local check is used, and the extension does **not** keep retrying.
- **429 — monthly limit reached:** the popup says "Monthly limit reached — upgrade to continue", backend calls stop until next month or a plan upgrade, and the local check still works. Blocked calls are not counted.
- **Backend offline / not running:** local check only, popup says the backend was not called. Start Backend v3.1 (step 1) and log in again.

## 6. Which dataset / algorithm is used?

### ML model (backend) — dataset = PhiUSIIL Phishing URL Dataset
- **Name:** PhiUSIIL Phishing URL Dataset
- **Source:** UCI Machine Learning Repository, ID 967
- **Size used for training:** 235,370 rows after dedup — 100,520 phishing / 134,850 legitimate
- **Features (11 extracted, 10 used by the model):** DomainLength, IsDomainIP, TLDLength, NoOfSubDomain, HasObfuscation, NoOfObfuscatedChar, ObfuscationRatio, NoOfDegitsInURL, NoOfEqualsInURL, NoOfQMarkInURL, IsHTTPS. IsHTTPS is extracted but **excluded** from the model, so HTTPS alone is never treated as Safe.

### ML model (backend) — algorithm
- **Winner:** **ExtraTrees**, 300 trees, class_weight balanced
- **Reserved test (46,632 URLs, domains never seen in training):** accuracy 0.8218, phishing precision 0.8808, recall 0.6689, F1 0.7604, ROC-AUC 0.8495
- **HTTPS-only subset:** F1 0.8405, accuracy 0.9149
- **Honest limits:** probabilities are raw model votes, not calibrated; recall ~0.67 means about a third of phishing URLs are missed by the model alone, so the lookalike/brand layer and the site check sit on top of it.

### Extension local fallback — NO dataset, NO ML
- The local heuristic is rule-based (IP host, punycode, shortener, suspicious TLD, lookalike/typosquat, suspicious words, …). It is used when the backend is not called, not logged in, at the limit, or offline. It is **not** a trained model.

### Site check (v3) — also NO dataset, NO ML
- Heuristic weights: password input +0.18, login form +0.10, form sends data to another domain +0.25, page claims a brand it is not +0.30, hidden credential inputs +0.12, many external links/forms +0.08, foreign favicon +0.05. Strong rule: password form + brand mismatch or cross-domain action → at least 0.80 (Phishing).

> URL is scored by an ExtraTrees model trained on the PhiUSIIL dataset (UCI 967) — **only when the smart rule calls the backend**. The loaded page is also checked in the browser, and no page HTML, form contents or passwords ever leave the browser.

## 7. Live test (2 minutes, once Backend v3.1 is up)
1. Start Backend v3.1 (step 1) and log in in the extension (step 3). Note your usage, e.g. `0 / 10`.
2. Visit `https://www.google.com/` — green SAFE popup, no sound, usage **unchanged** (trusted).
3. Visit `https://www.wikipedia.org/` — green SAFE, usage **unchanged** (clearly Safe, no backend call).
4. Visit `https://goog1e-login.com/` — backend called (Suspicious local) → Phishing from the ML model, usage **+1**.
5. Click the PhishGuard icon → **Scan Website** on any page while logged in — backend called, usage **+1**.
6. Log out in Options, visit `https://goog1e-login.com/` again — local check only, popup says log in, usage unchanged.
7. Log back in. If you ever see "Monthly limit reached", that is the 429 path working — the local check still works.

## 8. Troubleshooting
- **"Please log in again" / 401:** your token expired (7 days) or was cleared. Log in again in Options → Account.
- **"Monthly limit reached" / 429:** you have used your Free 5 (10 Early Bird) / Pro 100 (200) / Premium 1,000 (2,000) checks this month. Upgrade the plan on the website (demo switch, no payment) or wait until the 1st. The local check still works.
- **Popup says "local check only" on every page:** you are not logged in, or the backend is down, or the page was clearly Safe/Phishing so the backend was deliberately not called. Check the Account card in Options.
- **Backend health page does not load:** Backend v3.1 is not running — run `start-backend-v3.1.bat` in the `phishguard-backend-v3.1` folder and leave its window open. Do not run Backend v2/v3 at the same time (port 8000 clash).
- **Two PhishGuard icons:** you still have v3.1 loaded as well as v3.2. Remove v3.1 in `chrome://extensions`.
- **No sound on a Phishing popup:** Chrome blocks sound until you have clicked/typed on the page once; check the Alarm sound toggle in Options. The popup still shows.

## 9. Files in this folder
`manifest.json` (v3.2.0), `background.js`, `content.js`, `detector.js`, `popup.html`, `popup.js`, `popup.css`, `tilt.js` (new — 3D tilt, max 3°), `options.html`, `options.js`, `warning.html`, `warning.js`, `README.md`, `COMPLETE_SETUP.md`.

## 10. What changed from v3.1 to v3.2
| Area | v3.0 | v3.1 |
|---|---|---|
| Look | Dark navy popup, dark warning page, dark Options | Light Spatial Depth 3D — white `#f8fafc`, blue `#2563eb`, 3D cards/buttons, tilt max 3°, matches Website v6 |
| Logic | v3.1 (Option C, 401/429, site+URL, sounds, cache) | **Unchanged — byte-identical JS** (see README) |
| Alert popup | Solid red / yellow / green 300×300 px box | Light 3D card, verdict colour as top edge + icon circle + 3D buttons; same sounds, same 300×300 px |
| Warning page | Dark red full page | Light 3D card, red top edge, big 3D "Go back" button |
| Backend | — | **Unchanged — no backend change needed (Backend v3.1)** |
| Site + URL detection, 300×300 px popup, alarm sounds, badge, cache | Yes | **Unchanged** |
