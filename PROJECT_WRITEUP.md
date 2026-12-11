# PhishGuard — Project Writeup (one page)

**PhishGuard — Defensive phishing detection system.** Chrome extension + FastAPI ML backend + multi-page web app, sharing one `/predict` API. Paste a URL, get a clear verdict — Safe / Suspicious / Phishing — with a score and reasons, before you trust the link.

## The problem

Phishing is how most accounts get stolen: a link that looks almost right, a login page that looks almost real. Existing detectors I looked at scored the URL only, treated HTTPS as safe, and gave no explanation. I wanted something a normal person could actually use — in the browser, on a website — that explains itself.

## What I built

- **Backend (v3.1):** FastAPI + ExtraTrees model (300 trees), trained on PhiUSIIL (UCI 967), 235,370 URLs. One `/predict` endpoint for the extension, website, and mobile app v2. Accounts with hashed passwords, monthly limits (Free 5 / Pro 100 / Premium 1,000; first 100 users double), and tokens — 1 token = 1 extra scan past the limit.
- **Extension (v3.2):** Manifest V3. Checks the URL *and* the page (a Safe-looking URL with a password-stealing form is still Phishing). 300×300 popup: red + alarm for Phishing, yellow for Suspicious, green, silent, for Safe. Smart about the limit: local check first, backend only when unsure. Spatial Depth 3D look, matching Website v6.
- **Website (v6):** 9 pages — Home, Scan, Pricing, Tokens, Account, About, Details, Login, Signup. Redesigned light and clean after my teacher said the dark hacker theme looked like a hacking site, not a safety site. The checker is first on Home: "Know before you click." Spatial Depth 3D: Bento grid, tilting cards, 3D buttons.
- **Mobile app (v2):** Flutter, Android + iPhone, on the same `/predict` API and account — paste a link, get the same Safe / Suspicious / Phishing verdict. Spatial Depth 3D theme, matching the website and extension.

## Results (reserved test set, 46,632 URLs, unseen domains)

Accuracy **0.8218** · phishing precision **0.8808** · recall **0.6689** · F1 **0.7604** · ROC-AUC **0.8495**. HTTPS-only F1 0.8405. Full report: `backend/reports/training_report.md`.

I report the limits too: recall ~0.67 means the model alone misses about a third of phishing URLs, so a lookalike/brand layer sits on top; probabilities aren't calibrated yet.

## Two things I fixed — and what they taught me

1. **HTTPS flaw:** the first model used HTTPS as a safety feature. Attackers use HTTPS too. Removing it and retraining fixed the flaw (HTTPS-only F1 0.8405). A feature that looks helpful can be the bug.
2. **Tokens double-charging:** tokens were sold as extra scans but couldn't be used at the limit, and cost a monthly check *plus* a token below it. Backend v3.1's `use_token` skips the limit gate, doesn't count monthly usage, and the token is spent only after a successful check (live-tested 16/16 backend, 7/7 website).

## What I learned

How to measure a model honestly (precision/recall, not just accuracy), how to design for a real user (limits, tokens, login, clear verdicts), and how to take design feedback seriously — a safety product has to *look* safe, or nobody trusts it.

**Next:** share-to-check in App v3, server-side token ledger, calibrated probabilities. **Career goal:** ethical hacker / cybersecurity specialist — defence first, in a safe lab, only on systems I own or have permission to test.

*Ethics: built for defence only. No live phishing sites, no real credentials. Test URLs are fake examples or from public datasets, sent to `/predict` — never hosted as a scam page.*
