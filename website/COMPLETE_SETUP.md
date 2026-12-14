# PhishGuard Website v7.5 — Complete Setup

## v4.6/v7.5 ALL remaining security — SAFE ACTIVATION SEQUENCE

Deploy the CODE first with every new env var UNSET: the site keeps
working exactly as before (email off, admin key-only, in-memory rate
limit, app-level RLS). Then switch on ONE item at a time, verify,
then next. Rollback for each step = remove that env var in Render
(and redeploy); no step can lock existing users out.

1. **Deploy code** Backend v4.6 + Website v7.5 (steps below).
   Verify `/` version 4.6.0, `/auth/config` flags all false/memory/
   app-level, email login + scan work.
2. **Google Client ID** (free): Google Cloud Console -> project ->
   OAuth consent External (app PhishGuard, support email, home/
   privacy/terms URLs, authorized domain netlify.app) -> Credentials
   -> OAuth client ID -> Web -> Authorized JavaScript origins
   `https://phishguard-checker.netlify.app` + `http://127.0.0.1:8002`,
   no redirect URI. Same public ID into website config.js
   GOOGLE_CLIENT_ID and Render GOOGLE_CLIENT_ID. Verify
   google_login_configured true + Continue with Google login.
3. **Turnstile CAPTCHA** (free): Cloudflare -> Turnstile -> Add site
   hostname phishguard-checker.netlify.app. Site key into config.js
   TURNSTILE_SITE_KEY, drop website FIRST, then secret into Render
   TURNSTILE_SECRET_KEY last. Verify captcha_configured true.
4. **Email verification + password reset** (Resend free): resend.com
   -> sign up -> API Keys -> create key. Render env RESEND_API_KEY
   (secret, Render only), EMAIL_FROM `PhishGuard <onboarding@resend.dev>`
   (test sender: can only email your own Resend account address until
   you verify your own domain in Resend — do that before public
   launch), SITE_URL https://phishguard-checker.netlify.app.
   Existing users are grandfathered verified; Google users verified
   automatically; NEW email signups must click the verify link
   (24h, single-use) before login. Forgot-password reset link 30min,
   single-use, kills all sessions. Verify email_configured true,
   test signup->verify->login and forgot->reset with your own email.
5. **Admin 2FA TOTP**: run `python generate_admin_totp.py` on your
   own computer, scan/enter the secret in an authenticator app
   (Google Authenticator/Authy), put the SAME secret in Render env
   ADMIN_TOTP_SECRET only — never GitHub/chat. Admin panel then
   needs admin key + fresh 6-digit code. Verify admin_2fa_configured
   true, wrong code 401, correct code loads users. Keep the secret
   backed up safely; losing it = remove env var to recover.
6. **True Postgres RLS**: Neon SQL editor -> run rls_setup.sql after
   replacing CHANGE_ME_IN_NEON_ONLY with a strong password you invent
   (only in Neon + Render, never GitHub/chat). Check service role
   rolbypassrls (script header explains). Then Render env
   DATABASE_URL_APP = postgresql://phishguard_app:YOURPASSWORD@HOST/DB?sslmode=require
   (same host/db as DATABASE_URL). Verify rls_mode database, login,
   scan, orders, admin users all work. Rollback: delete
   DATABASE_URL_APP env var (instant, back to app-level scoping).
7. **Redis rate limiting** (optional, Upstash free): upstash.com ->
   create Redis database -> copy REST URL + REST TOKEN into Render
   env UPSTASH_REDIS_REST_URL / UPSTASH_REDIS_REST_TOKEN. Verify
   rate_limit_backend redis. If Redis is unreachable the backend
   falls back to in-memory limiting, never unlimited. Lowest
   priority: only matters past one server instance.

Secrets rule (unchanged): RESEND_API_KEY, ADMIN_TOTP_SECRET,
DATABASE_URL_APP password, UPSTASH token, TURNSTILE_SECRET_KEY,
ADMIN_API_KEY, DATABASE_URL live ONLY in Render Environment.


## v7.4 Continue with Google (2026-12-13) — READ FIRST

- Login + signup pages show **Continue with Google** (Google
  Identity Services) when `GOOGLE_CLIENT_ID` is set in
  `config.js`; empty = button hidden with honest note, email
  login unaffected. ID token goes to Backend `POST /auth/google`
  for server-side verification; session stored like email login.
- CSP `_headers` now also allows Google Identity Services exact
  paths (script/frame/connect/style under accounts.google.com/gsi/).
- Admin Users table shows Login type (google/password/linked).
- Includes ALL v7.3 security hardening below.

## Continue with Google setup (free, ~10 minutes, one step at a time)

1. Open Google Cloud Console (console.cloud.google.com), create
   or select a project, e.g. `phishguard`.
2. Go to **Google Auth Platform** (older consoles: APIs &
   Services -> OAuth consent screen). Choose **External**.
   App name: `PhishGuard`. User support email: your support
   email. App home page: `https://phishguard-checker.netlify.app`.
   Privacy policy: `https://phishguard-checker.netlify.app/privacy.html`.
   Terms: `https://phishguard-checker.netlify.app/terms.html`.
   Authorized domain: `netlify.app`. Developer contact: your email.
   Scopes: keep defaults (openid, email, profile) — PhishGuard
   only uses email + Google account ID; name/picture are NOT stored.
3. **Clients** (older: Credentials) -> Create client / Create
   credentials -> **OAuth client ID** -> Application type:
   **Web application**, name `PhishGuard Web`.
4. **Authorized JavaScript origins** — add exactly:
   - `https://phishguard-checker.netlify.app`
   - `http://127.0.0.1:8002` (local website testing only)
   **No redirect URI is needed** for this Google Identity
   Services ID-token flow (the button calls back in JavaScript).
   Leave Authorized redirect URIs empty.
5. Copy the **Client ID** (ends in `.apps.googleusercontent.com`).
   It is public, not a secret. There is no client secret in this
   flow — if Google shows one, you do not need it; never put it
   in GitHub/chat/website.
6. Put the SAME Client ID in two places:
   - Website `config.js`: `GOOGLE_CLIENT_ID = '...apps.googleusercontent.com'`
   - Render Environment: Add Environment Variable, Key
     `GOOGLE_CLIENT_ID`, Value = same Client ID.
7. Publish the consent screen (Audience -> Publish app) so any
   Google user can sign in. While it is in Testing, only listed
   test users can sign in — add your own Gmail as a test user
   first, test, then publish. If Google asks for verification,
   it is normally not required for basic openid/email/profile
   scopes; if a warning screen appears, follow Google's steps
   and do not claim scopes you do not use.
8. Test: open the live login page, click **Continue with
   Google**, pick your account. You should land on Account with
   your plan/tokens. A brand-new Google user starts Free (10
   tokens if Early Bird). If you already had an email/password
   account with the same verified email, Google links to that
   same account and your plan/tokens stay.

Safe order: deploy Backend v4.5 + Website v7.4 first (Google
button hidden / 503 honest until configured), then add Client ID
to config.js + Render, redeploy website, test Google login.
Email/password login keeps working the whole time.

**Before Netlify drop — three config.js edits:**
1. `PHISHGUARD_SUPPORT_EMAIL`: your real support email.
2. `TURNSTILE_SITE_KEY`: Turnstile site key or leave empty.
3. `GOOGLE_CLIENT_ID`: Google Web client ID or leave empty.
Deploy v7.4: Netlify -> Drop new files -> Ctrl+A ALL files
(including `_headers`, `robots.txt`, `pg-control-panel.html`)
-> drag into drop box -> Published (ignore credits/Upgrade;
502 = wait 2 min, refresh, re-drop). Test email login, Google
login, one Safe + one Phishing scan, admin panel Load users.


## v7.3 Security hardening (2026-12-13) — READ FIRST

- **Admin page moved**: `admin.html` no longer exists. The admin
  page is now **`pg-control-panel.html`** — unlinked from every
  nav/footer, `noindex`, robots.txt disallowed. Bookmark
  `https://phishguard-checker.netlify.app/pg-control-panel.html`
  and do not share it. Real protection is still your admin key.
- **Admin audit log** section on that page: Load audit log shows
  approvals/rejections/users-list views with time + IP.
- **Turnstile CAPTCHA** on login/signup when you set
  `TURNSTILE_SITE_KEY` in `config.js` (public site key, safe in
  browser). Create free keys: Cloudflare -> Turnstile -> Add
  site, hostname `phishguard-checker.netlify.app`. Secret key
  goes ONLY in Render Environment (`TURNSTILE_SECRET_KEY`).
- **Security headers** via `_headers` file (CSP, frame
  protection, referrer/permissions policy) + `robots.txt`.
  Keep both files in the Netlify drop (Ctrl+A includes them).
- Password minimum 8 characters for new signups.
- See SECURITY.md for the full 19-point mapping.

> **CAPTCHA SAFE ORDER — read before setting any key.**
> The backend enforces CAPTCHA as soon as `TURNSTILE_SECRET_KEY`
> exists in Render. Any client that sends no CAPTCHA token then
> gets HTTP 400 on login/signup. That includes the old website,
> **Extension v3.2 and App v2** (neither can send a Turnstile
> token yet; already-logged-in sessions keep working until their
> 7-day token expires, then those clients cannot log in again).
> So: (1) deploy Backend v4.4 and Website v7.3 first **without**
> the secret, (2) put the site key in `config.js` and redeploy
> the website, confirm the CAPTCHA box shows and login works,
> (3) only then add `TURNSTILE_SECRET_KEY` in Render and test
> website login + signup again. If you still use the extension
> or app login, leave the secret unset for now — every other
> v4.4/v7.3 fix still goes live, CAPTCHA just stays off.

**Before Netlify drop — two config.js edits:**
1. `PHISHGUARD_SUPPORT_EMAIL`: copy your real support email from
   the live site's config.js (placeholder here would erase it).
2. `TURNSTILE_SITE_KEY`: paste your Turnstile site key, or leave
   empty to keep CAPTCHA off for now.

Deploy v7.3: Netlify -> your site -> Drop new files -> open this
folder, Ctrl+A select ALL files (including `_headers`,
`robots.txt`, `pg-control-panel.html`), drag together into the
drop box, wait Published. Credits/Upgrade warning: ignore, do
NOT upgrade or enter a card; manual drops used no credits.
502: wait 2 minutes, refresh, drop again. Then open
`https://phishguard-checker.netlify.app/pg-control-panel.html`,
enter admin key, Load users + Load audit log to verify.
Old `admin.html` URL will 404 after this deploy — that is intended.

Dataset/algorithm: PhiUSIIL UCI 967, ExtraTrees backend v4.4.
Tokens: Free 5 (Early Bird 10), Pro Rs 799 = 100 (200),
Premium Rs 1,499 = 1,000 (2,000); 1 successful scan = 1 token.

## v7.2 Admin Users (included in v7.3) + honest offline wording (2026-12-12)
`pg-control-panel.html` (old `admin.html` is GONE in v7.3) now has a **Registered users** section (same admin
key input, memory only, never stored): click **Load users** to
see email, plan, tokens balance/allowance, Early Bird, signup
number, joined date and plan expiry for every user (needs
Backend v4.3 `GET /admin/users`). **Passwords are never shown**
— they are stored only as PBKDF2 hashes and cannot be viewed by
anyone, including the admin. Payment approval section unchanged.

Scan/backend-offline wording fixed: no more localhost
instructions. If the backend cannot be reached (it may be waking
up on Render, up to ~50 seconds), the site says so, points at the
status dot, and confirms no token was charged.

**Before Netlify drop — support email:** `config.js` in this
folder has the `YOUR_SUPPORT_EMAIL_HERE` placeholder. Your LIVE
site already has your real support email in its `config.js`.
Copy that same real email into this folder's `config.js`
(`PHISHGUARD_SUPPORT_EMAIL`) before dropping, or the live site
will lose it. Backend address stays
`https://phishguard-3nep.onrender.com`.

Deploy v7.2: Netlify -> your site -> Drop new files -> open this
folder, Ctrl+A select ALL files, drag them together into the
drop box, wait Published. A "credits left, may not be enough /
Upgrade to add credits" warning is only a warning — manual drops
used no credits; do NOT click Upgrade or enter a card. If Netlify
returns 502, wait 2 minutes, refresh, drop again.

Pakistani manual payment website for Backend v4.3, with **unified
subscription tokens**. Spatial Depth light theme, payment flow,
admin approval page, and Terms/Privacy/Refund/Contact pages.
International payment is **not integrated yet**.

## Unified tokens = subscription (final, 2026-12-11)

**1 successful scan = 1 token.** No separate token balance, no
token packs.

| Plan | Price | Tokens/month | Early Bird tokens/month |
|---|---|---:|---:|
| Free | Rs 0 | **5** | **10** |
| Pro | **Rs 799/month** | **100** | **200** |
| Premium | **Rs 1,499/month** | **1,000** | **2,000** |

- Top bar chip, Account, Tokens page, Pricing and Scan all show
  the same server token number from Backend `/auth/me`.
- Buying Pro sets balance to 100 (200 Early Bird) after admin
  approval; Premium sets 1,000 (2,000 Early Bird).
- Tokens refill to the plan allowance on the 1st of each month;
  unused tokens do not accumulate. Paid plans last 30 days, then
  fall back to Free tokens (5, or 10 Early Bird).
- At 0 tokens, Check is disabled and scanning stops until upgrade
  or refill. Failed scans do not use a token.
- Token balance is **never** stored in localStorage. Only the
  login session token and scan history are browser-local.

## How payment works
- `config.js` is the single place for the backend address
  (default example: `https://phishguard-3nep.onrender.com`,
  editable) and `PHISHGUARD_SUPPORT_EMAIL` placeholder — replace
  `YOUR_SUPPORT_EMAIL_HERE` with your real support email.
- Payment account numbers are **not** in this website. Backend
  serves them from Render env vars via `/payments/config`.
  If not configured, `payment.html` clearly says
  "payment details not configured yet" and shows no fake number.
- Pricing/Account: choose method (NayaPay/JazzCash/Easypaisa/
  Raast), click Pay, an order is created, you are sent to
  `payment.html?ref=PG-XXXXXXXX` with exact amount + account +
  order reference, send money, submit TRX ID + sender details.
- Admin approves/rejects on `pg-control-panel.html` (old `admin.html` is GONE in v7.3) (owner only; admin key
  typed each time, memory only, never stored). Verify in the
  wallet/bank app first, never screenshot alone. Only approval
  activates the plan and sets its token allowance.

## Detector, dataset, algorithm
Backend: PhiUSIIL dataset (UCI 967), ExtraTrees model,
Safe <0.35, Suspicious 0.35–<0.75, Phishing >=0.75.
The website contains no ML model; it calls `/predict`.

## Deploy on Netlify (step by step)
1. Deploy Backend v4.1 on Render first (see its COMPLETE_SETUP.md)
   and confirm `/health` is healthy and `/` says version 4.1.0.
2. Edit `config.js`: backend URL + support email.
3. Netlify → your site → **Drop new files**.
4. Open this Website v7.1 folder, press **Ctrl+A** to select ALL
   files, drag them together into the drop box. (Clicking the box
   opens a file picker, not a folder picker — all-files is correct.)
5. Wait for deploy, open your Netlify link, log in, confirm the
   top token chip matches Account and Tokens page (Free 5, or
   Early Bird 10), run one scan and confirm tokens go down by 1.
6. In Render, set `ALLOWED_ORIGINS` to your exact Netlify origin
   (no trailing `/`) and redeploy Backend v4.1 if needed.

## Local run
Double-click `start-website-v7.1.bat`, or:
`python -m http.server 8002` in this folder, with Backend v4.1 on
port 8000 and `PHISHGUARD_API_URL` set to `http://127.0.0.1:8000`
in config.js for local testing.

## Honest limits
- Manual approval only; not instant. No Safepay/Polar/Paddle yet,
  so international customers cannot auto-pay in v7.1.
- Do not send money if payment details are not configured.
- Each TRX ID works once. Keep your TRX ID and order reference.
- Unused tokens do not roll over to next month.
