# PhishGuard — 2-Minute Demo Video Script

Record your screen only — no face needed. Upload to YouTube as **Unlisted**, then paste the link at the top of `README.md` where it says "Live demo".

**Before recording (5 minutes):**
1. Start Backend v3.1 first — Terminal 1: `uvicorn app:app --host 127.0.0.1 --port 8000` — check `http://127.0.0.1:8000/health` says healthy, version 3.1.0.
2. Start Website v6 — Terminal 2: `python -m http.server 8002` in the `phishguard-website-v6` folder — open `http://127.0.0.1:8002/`.
3. Log in to Website v6 with your account (first account is Early Bird: Free 10 checks + 5 tokens).
4. Load Extension v3.2 in Chrome (`chrome://extensions`, remove v3.1 first, Load unpacked the v3.2 folder) and log in there with the same account.
5. Close extra tabs. Turn off notifications. Use a fresh Free account if you want the usage bar to start at 0/10.
6. **Do not visit the fake phishing domains in the browser** — they do not resolve. Paste them into the checker / demo buttons only, exactly as in this script.

**Total: about 2 minutes. Speak the words in bold, do the actions in plain text.**

---

## 0:00–0:20 — Website v6, Safe check

**"Hi, this is PhishGuard. It checks any link before you click it, and tells you if it is Safe, Suspicious, or Phishing."**

- On Home, show the checker first. Paste `www.google.com` and click Check.
- Point at the green result: **"Safe — with a score and the reasons why."**

## 0:20–0:50 — Phishing check

**"Now a link that looks almost real."**

- On the Scan page, click the demo button for `goog1e-login.com`.
- Point at the red result card popping in: **"Phishing. See the score, the reasons, and the usage going up by one."**
- Say: **"The model was trained on 235,370 real URLs, and it gives a score, not just a yes or no."**

## 0:50–1:20 — Extension v3.2

**"The same check, right in the browser."**

- Show the Extension v3.2 popup (300×300): **"Green for Safe, yellow for Suspicious, red with an alarm for Phishing."**
- Show the warning page briefly: **"If a page is Phishing, it warns you before you type a password — and it checks the page itself, not just the URL."**

## 1:20–2:00 — App v2 + close

**"And the same account works on your phone."**

- Show App v2 on your phone (or emulator): paste a link, tap Check, show the same verdict.
- Close with: **"One backend, three ways to use it — website, extension, and app. PhishGuard: know before you click."**

---

## After recording

1. Watch it once. Cut any long pause — the whole thing should stay under 2:30.
2. Upload to YouTube as **Unlisted**. Title: `PhishGuard — Know Before You Click (2-min demo)`.
3. Description (copy/paste):
   > PhishGuard is a defensive phishing detector: ExtraTrees ML backend (PhiUSIIL, 235,370 URLs, accuracy 0.82, phishing F1 0.76), FastAPI, Chrome extension, website and Flutter app on one /predict API. Safe / Suspicious / Phishing with a score and reasons. Built for defence only — test URLs are fake examples, never real phishing sites.
4. Paste the YouTube link into `README.md` (top, "Live demo") and into the GitHub repo description when you create it.
5. Take 3 screenshots while you record — Home checker, the red Phishing result, the extension popup — and add them to the README where the placeholders are.

## If something goes wrong while recording

- Website says "Backend offline": Backend v3.1 is not running on port 8000. Start Terminal 1 first, then refresh.
- A check gives an unexpected verdict: say the score out loud and keep going — honest measured results are the point, and the README already reports accuracy 0.8218, not 100%.
- Extension popup shows the local check only: you are not logged in, or Backend v3.1 is down. Log in in Options and check port 8000.
