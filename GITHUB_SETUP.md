# PhishGuard — Put it on GitHub (portfolio-ready folder)

This folder is ready to upload as-is. It is the complete suite, all Spatial Depth:
**Backend v3.1 + Website v6 + Extension v3.2 + App v2**, plus the portfolio
README, one-page writeup, and the 2-minute demo video script.

## What's inside

| Folder | What it is |
|---|---|
| `README.md` | Portfolio README (top of the GitHub repo) — defence-first, real numbers |
| `PROJECT_WRITEUP.md` | One-page writeup for CV / university applications |
| `DEMO_VIDEO_SCRIPT.md` | Word-for-word 2-minute demo script — record, upload Unlisted to YouTube, paste the link into `README.md` |
| `backend/` | FastAPI backend v3.1 — ExtraTrees model, accounts, limits, tokens |
| `website/` | Website v6 — 9 pages, Spatial Depth 3D, light and safe |
| `extension/` | Chrome extension v3.2 — Manifest V3, site + URL check |
| `app/` | Flutter app v2 — Android + iPhone, Spatial Depth 3D |
| `.gitignore` | Already set up — see below |

## The model file — read this first

`backend/models/phishing_model.joblib` (56 MB) **is in this folder** so the
backend runs locally straight away, but `.gitignore` keeps it **out of git**:
GitHub warns on files over 50 MB. You have two honest options:

- **Option A — retrain (recommended for a portfolio):** run
  `backend/train_model.py`. It needs the dataset files from Backend v2 in
  `backend/data/` — see `backend/data/README.md` for the exact file names.
  Retraining proves the model is reproducible, which recruiters like.
- **Option B — Git LFS:** if you want the ready-made model in the repo,
  install Git LFS, then `git lfs track "backend/models/*.joblib"` before
  your first commit.

Either way, do **not** force-add the `.joblib` with `git add -f`.

## What is already kept OUT of git (`.gitignore`)

- `users.db` / any `*.db` — real user accounts and hashed passwords. Never upload.
- `.env`, keys — secrets. None are in this folder; keep it that way.
- `.venv/`, `__pycache__/`, Flutter `build/` — generated files, recreated on any machine.

I checked this folder before packing it: no `users.db`, no `.env`, no `.venv`,
no hardcoded secret was found in the code (only login-form field names).

## Upload — easiest way (GitHub website, no terminal)

1. Create a free GitHub account, then **New repository** named `phishguard`.
   Leave it **Public**, tick **Add a README file** OFF (this folder already has one).
2. On the new repo page: **Add file → Upload files** → drag the **contents**
   of this folder in (not the folder itself — the repo root must show
   `README.md`, `backend/`, `website/`, `extension/`, `app/`).
3. Commit. Done — your repo link is `github.com/<your-username>/phishguard`.

## Upload — terminal way (if you prefer git)

```bash
cd phishguard-github-ready
git init
git add .
git status        # check: users.db and the .joblib must NOT appear
git commit -m "PhishGuard — defensive phishing detector (backend v3.1, website v6, extension v3.2, app v2)"
git branch -M main
git remote add origin https://github.com/<your-username>/phishguard.git
git push -u origin main
```

## After uploading — the last 2 portfolio pieces

1. **Demo video (still missing):** follow `DEMO_VIDEO_SCRIPT.md`, upload to
   YouTube as **Unlisted**, paste the link at the top of `README.md` where it
   says "Live demo". The README currently has a placeholder, not a link.
2. **3 screenshots (still missing):** take them while you record — Home
   checker, the red Phishing result, the extension popup — and add them to
   `README.md` where the placeholders are.

## Then use it

- **CV:** one bullet — see `PROJECT_WRITEUP.md` for the exact wording.
- **LinkedIn:** add it as a Project with the GitHub link + demo video link.
- **Interviews:** problem → what you built → what you fixed (HTTPS flaw,
  token double-charge, teacher feedback changing hacker look to safe look).

## What NOT to do

- Don't call it a "hacking tool" anywhere — always defensive / protection / safety.
- Don't show a live scam site or real passwords — only the fake test URLs.
- Don't claim 100% accuracy — the real numbers are accuracy 0.8218,
  phishing F1 0.7604, recall ~0.67. Honest numbers build trust.
