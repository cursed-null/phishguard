# PhishGuard Mobile App v2 — Flutter, Android + iPhone — Spatial Depth

Defensive phishing URL detector as a phone app, linked to the **same
Backend v3.1** as Website v6 and Extension v3.2. Same account, same
`/predict` API, same monthly limits, same tokens.

Publishing is **postponed** — this build is for local testing, demo and
portfolio only. It is **not** published to the Play Store or App Store.

## What it does

| Screen | What it does |
|---|---|
| Login / Signup | Same email + password as the website. Password is never stored. First 100 accounts are Early Bird (double limits). |
| Scan (Home) | Paste a link, Check, big Safe / Suspicious / Phishing card with % score, reasons, usage, "Paid with 1 token". Paste from clipboard button, 3 demo links, recent checks (last 10, on-device only). |
| Tokens | Balance, history, demo packs 10 / 50 / 100 (no payment). 1 token = 1 extra scan, 5 welcome tokens. |
| Pricing | Free 5 / Pro 100 / Premium 1,000 per month, Early Bird double. Plan change is a demo switch. |
| Account | Email, plan, Early Bird badge, usage bar, remaining, reset date, Logout, and the backend address setting. |
| About | Dataset, model, measured metrics, honest limits, defence-only note. |

## How it links to the backend

One service, `lib/services/api_service.dart`, talks to Backend v3.1:

- `POST /auth/signup`, `POST /auth/login`, `GET /auth/me`, `POST /auth/plan`
- `POST /predict {url, use_token}` — login token required (401 without it).
  `use_token: true` skips the 429 monthly-limit gate and is **not** counted;
  the response returns `paid_with_token: true`. Needs Backend v3.1.
- Verdicts: Safe < 0.35, Suspicious 0.35–0.75, Phishing ≥ 0.75.
- 401 clears the token and returns to Login. 429 shows "Monthly limit
  reached — use a token or upgrade". Backend offline shows a clear message
  and **no fake verdict**.

The backend address is in one place, `lib/config.dart`, plus an override
in Account > Backend address (saved on device):

- Android emulator: `http://10.0.2.2:8000` (10.0.2.2 is the emulator's
  alias for your computer — 127.0.0.1 inside the emulator is the emulator
  itself, not your computer)
- iOS simulator: `http://127.0.0.1:8000`
- Real phone on the same Wi-Fi: your computer's LAN IP, e.g.
  `http://192.168.1.5:8000`
- Live later: your Render address, e.g.
  `https://phishguard-backend.onrender.com`

## Theme — v2 Spatial Depth (what changed)

Spatial Depth + Bento Grid + Minimal SaaS, matching Website v6 and
Extension v3.2 — the look cursed and sir are satisfied with. Light
white `#f8fafc`, trustworthy blue `#2563eb`, dark text `#0f172a`.
No black, no neon, no terminal, no hacker look.

- Bento home: checker as the big tile, usage + tokens as small tiles.
- 3D everywhere Flutter allows: `DepthCard` (layered shadows, light
  top edge, pointer tilt max 4deg on mouse), `DepthButton` (raised
  face, sinks 2px on tap), `PopIn` result card, `ShieldBadge` —
  all in the new `lib/theme.dart`.
- **Function unchanged from v1:** `config.dart`, `utils.dart`,
  `models.dart`, `api_service.dart`, `local_store.dart` are
  byte-identical to v1; only the theme and the screen widgets changed.

## Model & dataset

ExtraTrees model trained on the PhiUSIIL Phishing URL Dataset (UCI 967,
235,370 URLs). Reserved test set (46,632 URLs, unseen domains): accuracy
0.8218, phishing precision 0.8808, recall 0.6689, F1 0.7604, ROC-AUC
0.8495. HTTPS-only subset F1 0.8405. See About in the app and
`COMPLETE_SETUP.md` for the honest limits.

## Project structure

```
lib/
  theme.dart                NEW in v2: Spatial Depth design system
  main.dart                 App shell, theme, bottom navigation, session
  config.dart               Backend address (one place)
  utils.dart                Pure logic: URL normalisation, verdicts, limits
  models.dart               User / AuthResult / PredictResult
  services/
    api_service.dart        Every Backend v3.1 call + error kinds
    local_store.dart        Token, user, token balance/history, scan history
  screens/
    auth_screen.dart        Login / Signup
    home_screen.dart        Scan + result card + history
    account_screen.dart     Account, usage, plan, backend address
    tokens_screen.dart      Token balance, history, demo packs
    pricing_screen.dart     Free / Pro / Premium
    about_screen.dart       Dataset, model, metrics, limits, ethics
android/                    Android app (com.phishguard.app)
ios/Runner/                 iOS app (Info.plist, AppDelegate)
test/logic_test.dart         Pure-logic unit tests (flutter test)
```

## Honest limits

- **Not built or tested on a real phone in this workspace.** No Flutter /
  Dart SDK and no phone were available at build time, so `flutter analyze`
  and `flutter test` were **not** run here. The Dart files were created by
  hand (standard Flutter project structure), braces are balanced on all
  13 Dart files, and the pure logic + theme were verified with a Node
  mirror test: **39 / 39 pass** (see `COMPLETE_SETUP.md` §7). Run
  `flutter analyze` and `flutter test` yourself after installing Flutter
  — they are the first steps in the setup.
- **iPhone needs a Mac.** You can run the iOS simulator and build for a
  real iPhone only on macOS with Xcode. On Windows you can build and test
  the Android app only.
- **Share-to-check is NOT in v2 either.** Receiving a shared link from
  Chrome / WhatsApp needs `receive_sharing_intent` wiring, which was not
  added. Use "Paste from clipboard" (copy the link, open the app, Paste).
  It is documented as the next step, not claimed as working.
- Token balance is on-device only (SharedPreferences), same as the
  website's localStorage. For a real published app, store the login token
  in `flutter_secure_storage` instead — only `local_store.dart` needs to
  change. The password is never stored.
- No Play Store / App Store publishing in v2 (publishing is postponed).
