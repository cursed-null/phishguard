# PhishGuard Mobile App v2 — Complete Setup

Flutter app for Android + iPhone, linked to the same Backend v3.1 as
Website v6 and Extension v3.2. Local testing / demo / portfolio only —
publishing is postponed, nothing here is published to any store.

## 0. What changed in v2 — Spatial Depth theme

v2 is a **theme-only redesign of v1**, matching Website v6 and
Extension v3.2. User and sir are satisfied with that look, so the app
now has it too.

- **Spatial Depth + Bento Grid + Minimal SaaS, light mode:** white /
  `#f8fafc`, trustworthy blue `#2563eb`, dark text `#0f172a`. No black,
  no neon, no terminal, no hacker look.
- **Bento home:** the checker is the big tile, usage and tokens are
  small tiles, recent checks sit in their own tile.
- **Everything in 3D, as far as Flutter allows:** raised cards with
  layered near / mid / far shadows and a light top edge, 3D pressable
  buttons (they sink 2px when tapped), the result card pops in, plan
  cards tilt toward the mouse (max 4deg, desktop/web only — on a phone
  there is no mouse, so the shadows carry the depth).
- **New file:** `lib/theme.dart` — the whole design system
  (`DepthCard`, `TiltCard`, `DepthButton`, `ShieldBadge`, `PopIn`,
  `AppColors`). No other file adds logic.
- **Function unchanged:** same screens, same login, same limits,
  same tokens, same `/predict {url, use_token}` calls. Verified:
  `lib/config.dart`, `lib/utils.dart`, `lib/models.dart`,
  `lib/services/api_service.dart` and `lib/services/local_store.dart`
  are **byte-identical to v1**. Only `lib/main.dart` (theme) and the
  six screen files (widgets only) changed, plus `pubspec.yaml`
  (version 2.0.0+2).
- The 3D tilt is gentler than Website v6 (4deg vs 6deg) because a
  phone screen is smaller than a web page.

## 0. What you need

- A computer with **Backend v3.1** running (port 8000) — see its
  `COMPLETE_SETUP.md`. The app does nothing useful without it, and it
  shows no fake verdict when the backend is offline.
- **Flutter SDK** (includes Dart) — install from
  https://docs.flutter.dev/get-started/install, then run
  `flutter doctor` and fix what it flags.
- **Android:** Android Studio (for the emulator) or a real Android phone
  with USB debugging on.
- **iPhone:** a **Mac with Xcode** — you cannot build for a real iPhone
  or run the iOS simulator on Windows. On Windows, build Android only.

## 1. Install Flutter (once)

1. Download the Flutter SDK for your system and unzip it, e.g.
   `C:\src\flutter` on Windows.
2. Add its `bin` folder to your PATH.
3. Open a new terminal and run:
   ```
   flutter doctor
   ```
4. Install what `flutter doctor` asks for (Android Studio + Android SDK
   for Android; Xcode for iOS on a Mac).

## 2. Get the code and the packages

1. Extract `phishguard-app-v2.zip` to a folder. Check it is **flat**:
   `pubspec.yaml` and the `lib/` folder must be right at the top, with
   no inner folder of the same name. If you see a folder inside a folder,
   open the inner one, select all, Cut, go up one level, Paste, and
   delete the empty inner folder.
2. In a terminal, in the app folder:
   ```
   flutter pub get
   ```
3. Check the code:
   ```
   flutter analyze
   flutter test
   ```
   `flutter test` runs `test/logic_test.dart` (URL normalisation, verdict
   tiers, Early Bird limits, token balance, Check-at-limit rule).

## 3. Start the backend first

In a separate terminal, in the `phishguard-backend-v3.1` folder, start
Backend v3.1 (double-click `start-backend-v3.1.bat`, or the terminal
command in its setup guide). Leave it running.

Check in a browser: `http://127.0.0.1:8000/health` — it must say healthy.

## 4. Run on an Android emulator

1. In Android Studio, open Device Manager and start an emulator
   (or create one: Pixel, API 33 or newer).
2. In the app folder:
   ```
   flutter run
   ```
3. The app uses `http://10.0.2.2:8000` automatically on Android —
   that is the emulator's alias for your computer. Do **not** change it
   to 127.0.0.1 on the emulator; 127.0.0.1 there is the emulator itself.

## 5. Run on a real Android phone (same Wi-Fi)

1. On the phone: Settings > Developer options > turn on USB debugging,
   then connect the phone by USB and accept the computer.
2. Find your computer's LAN IP. On Windows, in a terminal:
   ```
   ipconfig
   ```
   Look for "IPv4 Address", e.g. `192.168.1.5`.
3. Run the app:
   ```
   flutter run
   ```
4. In the app, log in first (it will fail to reach the backend until
   step 5 is done — that is expected), then go to **Account > Backend
   address** and type `http://192.168.1.5:8000` (your own LAN IP, port
   8000), tap **Save backend address**, and log in again.
5. The phone and the computer must stay on the same Wi-Fi. If the
   backend is on `127.0.0.1` only, a real phone cannot reach it — start
   it with `--host 0.0.0.0` instead of `--host 127.0.0.1` (see the
   Backend v3.1 guide, and only on a trusted home Wi-Fi).

## 6. Run on iPhone (Mac only)

1. On a Mac with Xcode, open the `ios/` folder in Xcode once and let it
   set the signing team.
2. Start an iOS simulator, then in the app folder:
   ```
   flutter run
   ```
3. The app uses `http://127.0.0.1:8000` automatically on the iOS
   simulator, because the simulator shares the Mac's network.
4. A real iPhone needs a Mac, Xcode signing, and the LAN-IP step from
   §5 (Account > Backend address). There is no way to build for a real
   iPhone on Windows.

## 7. The 2-minute live test

Log in with the **same account** as the website / extension (first
account is Early Bird: Free 10 checks + 5 tokens).

| Step | What to do | What you should see |
|---|---|---|
| 1 | Home: paste `https://www.google.com/`, Check | Safe, green card, usage 1 / 10 |
| 2 | Paste `https://bit.ly/3example`, Check | Suspicious, amber card |
| 3 | Paste `https://goog1e-login.com/`, Check | Phishing, red card, usage goes up by 1 |
| 4 | Use up the Free limit (or use a test account at the limit), tick "Pay with 1 token", Check | Check succeeds, "Paid with 1 token", usage unchanged |
| 5 | Same, with the token box unticked | "Monthly limit reached" (429) |
| 6 | Log out, then Check | "Log in first" — no verdict without a login |
| 7 | Stop the backend, then Check | "Backend offline" — no fake verdict |

### §7 — Tests already run (honest)

- **Node mirror test of the pure logic + theme (`/tmp/test-app-v2.js`):
  39 / 39 PASS** — the same 31 v1 logic checks, plus 8 theme checks
  (light palette #F8FAFC / blue #2563EB, no dark/neon colours, tilt
  max 4deg, perspective matrix, verdict colours, button press 2px). — URL normalisation (bare domain, full URL, empty,
  whitespace), verdict boundaries (0.34 Safe / 0.35 Suspicious / 0.74
  Suspicious / 0.75 Phishing), Early Bird limits (5/10, 100/200,
  1000/2000), token balance (welcome 5, spend 1, never below 0),
  Check-at-limit rule (under limit on, at limit off, at limit + token
  ticked + balance ≥ 1 on, at limit + token ticked + 0 balance off),
  `use_token` flag sent as `false` / `true`, error kinds 401 / 429 /
  422 / 503.
**Dart brace balance check on all 13 Dart files (12 v1 files +
  new `lib/theme.dart`): balanced.** No plain `Card(` /
  `ElevatedButton` / `OutlinedButton` widgets remain in `lib/` —
  every card and button is now a `DepthCard` / `DepthButton`.
- **NOT run (no Flutter / Dart SDK and no phone in this workspace):**
  `flutter analyze`, `flutter test`, `flutter run`, a live Backend v3.1
  test, and any Android / iOS device test. Run `flutter analyze` and
  `flutter test` first after installing Flutter, then the live test
  above. The Dart unit tests in `test/logic_test.dart` cover the same
  31 checks as the Node mirror test.

## 8. Share-to-check — status (v2)

**Not in v2 either.** Receiving a shared link from Chrome / WhatsApp
needs the `receive_sharing_intent` package plus an intent filter in
`AndroidManifest.xml` and a share extension on iOS. It was not wired
in, so do not expect Share > PhishGuard to appear.

The v2 way (same as v1): copy the link in the other app, open
PhishGuard, tap **Paste from clipboard**, then Check. That is the
documented next step for v3, along with `flutter_secure_storage` for
the login token.

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `flutter` is not recognised | Close the terminal and open a new one after adding Flutter to PATH; check `flutter doctor`. |
| App says "Backend offline" on the emulator | Use `10.0.2.2:8000`, not `127.0.0.1`. Check `/health` in the computer's browser first. |
| App says "Backend offline" on a real phone | Phone and computer must be on the same Wi-Fi; set the computer's LAN IP in Account > Backend address; start the backend with `--host 0.0.0.0`. |
| 401 / "session ended" | Log in again. Tokens last 7 days on the backend. |
| 429 / "Monthly limit reached" | Tick "Pay with 1 token" (needs Backend v3.1 and ≥ 1 token), or upgrade, or wait for next month. |
| A folder inside a folder after extracting | Open the inner folder, Ctrl+A, Ctrl+X, go up one level, Ctrl+V, delete the empty inner folder. |
| iOS build fails on Windows | Expected — iPhone builds need a Mac with Xcode. Build Android on Windows. |

## 10. What is NOT in this build

- No Play Store / App Store publishing (postponed by the user).
- No share-intent receiving (see §8).
- No server-side token ledger — token balance is on-device only, and
  the backend trusts the app to spend 1 token per token check, exactly
  like Website v6. No real payment.
- No page-content / site check in the app (the extension has that;
  the app checks the URL only, through the backend).
