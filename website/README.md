# PhishGuard Website v6 — Spatial Depth 3D

A light, professional, **3D** website for PhishGuard, on **Backend v3.1**.

**Why v6 looks different:** cursed chose **Spatial Depth** — the 5-star recommendation from the UI preview page (2026-12-08). It keeps v5's Safe & Smooth look that his teacher (sir) asked for — light background, trustworthy blue, soft verdict colours, nothing that looks like a hacking tool — and adds real 3D depth on top: a Bento Grid layout on Home (checker as the big tile, stats / features / pricing as smaller tiles), 3D buttons that press down when clicked, and 3D cards that tilt toward the mouse and lift on hover. Everything in 3D, still safe and professional.

**Pages:** Home (`index.html`), Scan (`scan.html`), Pricing (`pricing.html`), Tokens (`tokens.html`), Account (`account.html`), About (`about.html`), Details (`details.html`), Log in (`login.html`), Sign up (`signup.html`).

**What stayed the same:** all v5 function. Same 9 pages, same top menu, same `app.js` and `nav.js` (byte-identical to v5 — login/signup, token in localStorage, `POST /predict` with `{url, use_token}`, usage, Early Bird, plans, tokens). Tokens still work: 1 token = 1 extra scan past the monthly limit, with Backend v3.1. New file: `tilt.js` — pointer tilt only, no logic, no API calls.

**Plans:** Free 5/month, Pro 100/month, Premium 1,000/month. First 100 users (Early Bird) get double: 10 / 200 / 2,000.

**Model:** ExtraTrees (300 trees) trained on PhiUSIIL, UCI 967 — 235,370 rows. Reserved test accuracy 0.8218, phishing F1 0.7604. Safe &lt; 0.35, Suspicious 0.35–0.75, Phishing ≥ 0.75.

## Run it

1. Start **Backend v3.1** first (see COMPLETE_SETUP.md — watch out for the nested-folder trap: `app.py` may be in `phishguard-backend-v3.1\phishguard-backend-v3.1\`). Do not run Backend v3 and v3.1 together — both use port 8000.
2. Double-click `start-website-v6.bat` in this folder (serves port **8002** — not 8001, where the old v3 server may still run), or run `python -m http.server 8002` and open `http://127.0.0.1:8002/`.
3. Sign up, then paste a URL on the Scan page — or try one from the Home page. Move your mouse over the cards and buttons to feel the 3D tilt and press.

No build step, no npm, no CDN. Plain HTML / CSS / JavaScript.

See COMPLETE_SETUP.md for the full guide, test URLs, and honest limits.
