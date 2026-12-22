# PhishGuard Backend v4.7.1 — Complete Setup

## v4.7.1 BREVO VERIFIED-GMAIL SENDER (FREE, NO DOMAIN) — READ FIRST

The owner has no domain, so v4.7.1 sends email through **Brevo**
with a **verified Gmail sender** instead of requiring a verified
Resend domain. Everything from v4.7 (6-digit confirmation code,
10-minute expiry, 5 attempts, 30-second resend cooldown, hashed
code storage, grandfathered users, Google login with no code) is
unchanged; only the email provider layer changed.

### Provider selection

- `EMAIL_PROVIDER=brevo` or `EMAIL_PROVIDER=resend` forces that
  provider.
- Unset: **brevo** if `BREVO_API_KEY` is set, else **resend** if
  `RESEND_API_KEY` is set, else email unconfigured (signup gives
  an immediate session, code/reset endpoints return honest 503).
- `GET /health` and `GET /auth/config` report `email_configured`,
  `email_provider` (`"brevo"` / `"resend"` / `null`) and
  `confirmation_code_required` (follows `email_configured`).
- Version is **4.7.1**.

### Brevo setup (free, one step at a time)

1. Sign up free at brevo.com (free plan: **300 emails/day** —
   plenty for confirmation codes + password resets at this size).
2. Verify your sender Gmail: Brevo dashboard -> Settings ->
   Senders, Domains & Dedicated IPs -> Senders -> Add a sender ->
   name `PhishGuard`, email = your Gmail -> Brevo emails that
   Gmail a confirmation link -> open it and confirm. The sender
   must show as verified before codes will send.
3. Create the API key: Brevo -> Settings -> SMTP & API -> API
   Keys -> Generate a new API key, name it `phishguard`. Copy it
   into your notebook. **Never paste the key in chat, GitHub or
   this folder** — Render Environment only.
4. In **Render Environment only** set:
   - `EMAIL_PROVIDER=brevo`
   - `BREVO_API_KEY=` your Brevo key (secret)
   - `EMAIL_FROM_ADDRESS=` your verified Gmail address
   - `EMAIL_FROM_NAME=PhishGuard` (optional; this is the default)
   - `SITE_URL=https://phishguard-checker.netlify.app` (keep)
   The old `RESEND_API_KEY` / `EMAIL_FROM` may stay; with
   `EMAIL_PROVIDER=brevo` they are ignored. Optional tuning:
   `RATE_LIMIT_VERIFY_CODE=10/600`, `RATE_LIMIT_RESEND_CODE=5/3600`.
5. Deploy Backend v4.7.1 (copy ALL files into the GitHub repo
   `backend` folder, commit, push, Render deploy; keep
   `PYTHON_VERSION=3.12.0`, Root Directory `backend`). Verify
   `GET /health`: version 4.7.1, `email_configured: true`,
   `email_provider: "brevo"`, `confirmation_code_required: true`.
6. **Mandatory second-Gmail test before Website v7.6 goes live:**
   sign up with a *different* Gmail than the verified sender.
   Confirm: code email arrives (check **Spam/Promotions** too —
   a Gmail sender without its own domain can land there; mark
   "Not spam" if so); login before the code is refused (403
   EMAIL_NOT_VERIFIED); wrong code rejected; resend inside 30s
   sends nothing, after 30s a fresh code arrives and the old one
   dies; correct newest code enters; logout/login direct;
   existing user + Google login direct; forgot-password email
   arrives. Check Render Logs for `email_send_failed` lines
   (provider + status only, no secrets) if anything is missing.
7. Only then deploy Website v7.6 (Netlify drop, per its checklist).

### Honest limits of the free Gmail sender

- Brevo may **rewrite the visible From address to an
  `@brevosend.com` address** (sender name still PhishGuard).
  Replies go to your verified Gmail because the backend sets
  `replyTo` to it. This is normal for a free verified sender,
  not a bug — but tell users to check Spam the first time.
- Free plan cap is **300 emails/day**; past that, codes stop
  until the next day. Fine for now; watch it as users grow.
- Deliverability is weaker than an own-domain sender (no aligned
  SPF/DKIM for your brand). Later, buying a domain and verifying
  it in Brevo (or Resend) gives a branded
  `noreply@your-domain` sender — same backend, only env changes:
  `EMAIL_FROM_ADDRESS=noreply@YOUR-VERIFIED-DOMAIN`.
- Rollback: set `EMAIL_PROVIDER=resend` (old Resend path still
  works) or remove `BREVO_API_KEY`/`EMAIL_PROVIDER` to return to
  email-unconfigured behaviour; or redeploy the v4.7/v4.6 folder.

---

## v4.7 6-DIGIT EMAIL CONFIRMATION CODE — READ FIRST

Pairs with **Website v7.6** (login-first, one combined Login /
Sign up page). What changed from Backend v4.6:

- **Manual Gmail + password signup now requires a 6-digit
  confirmation code.** When email is configured
  (`RESEND_API_KEY` set), `POST /auth/signup` creates the account
  unverified, emails a 6-digit code, and returns
  `verification_required: true` with **NO session token**.
  `POST /auth/verify-code {email, code}` with the correct code
  marks the account verified and returns the normal login-shaped
  session (`token` + `user`). Wrong code = 400 with tries left;
  expired code (10 minutes) = 400; 5 wrong attempts kill the
  code (429) and a fresh code must be resent.
- **`POST /auth/resend-code {email}`** sends a fresh code
  (newest code only — older codes stop working), with a
  **30-second cooldown** and a per-IP+email rate limit
  (default 5/hour, `RATE_LIMIT_RESEND_CODE`). The response is
  the same generic message whether or not the account exists,
  is already verified, is in cooldown, or sending failed
  (enumeration-safe).
- **Login while unverified** returns HTTP 403 with
  `detail.code = "EMAIL_NOT_VERIFIED"` so Website v7.6 opens the
  code step instead of a dead end.
- **Existing users are grandfathered verified** (no lockout) and
  **Google login users are auto-verified — no code** (Google
  already verified their email). Linking Google to an unverified
  manual account with the same verified email also verifies it.
- **Code storage:** new `email_codes` table (created
  automatically on startup in SQLite and Postgres/Neon — no
  manual migration). Only a **salted PBKDF2 hash** of each code
  is stored, never the code itself.
- **Safe email logging:** send failures log only context +
  provider HTTP status (`email_send_failed ...` in Render Logs).
  Codes, reset tokens, API keys, recipient addresses and provider
  response bodies are never logged. This fixes the v4.6 silent
  failure where a reset email could vanish with no trace.
- Legacy v4.6 endpoints: `POST /auth/verify-email` (old links)
  still works; `POST /auth/resend-verification` now sends a
  6-digit code instead of a link. Password reset is unchanged
  (30-minute single-use link, kills all sessions, now also
  invalidates outstanding codes).
- Version was **4.7.0** in v4.7 (now 4.7.1, above) (`GET /` and `GET /health`);
  `/auth/config` and `/health` also report
  `confirmation_code_required` and
  `confirmation_code_expires_in_minutes: 10`.
- Everything else from v4.6 is preserved: unified tokens/pricing
  (Free 5 / Pro Rs 799 = 100 / Premium Rs 1,499 = 1,000, Early
  Bird double), manual NayaPay payments + admin approval, admin
  users/orders/audit log, optional admin TOTP 2FA, Turnstile,
  Google login, rate limiting (optional Redis), optional
  Postgres RLS, `/docs` off, `PYTHON_VERSION=3.12.0`.

### CRITICAL: verified sending domain required before public codes

The Resend **test sender `onboarding@resend.dev` can only email
the Resend account owner's own address**. It cannot send
confirmation codes to other people's Gmail addresses — those
sends are refused. This is very likely why the earlier
password-reset email never proved delivery. Therefore:

1. **Verify your own domain in Resend** (Resend dashboard ->
   Domains -> Add domain -> add the DNS records it shows at your
   domain registrar -> wait for Verified).
2. In **Render Environment only** (never GitHub/chat/this
   folder): `RESEND_API_KEY` = your Resend key,
   `EMAIL_FROM` = `PhishGuard <noreply@YOUR-VERIFIED-DOMAIN>`,
   `SITE_URL` = `https://phishguard-checker.netlify.app`.
   No other new env vars are required for v4.7. Optional tuning:
   `RATE_LIMIT_VERIFY_CODE=10/600`, `RATE_LIMIT_RESEND_CODE=5/3600`.
3. **Do not deploy mandatory codes to the public until the
   second-Gmail test below passes.** If email is not configured
   at all, signup behaves as before (immediate session, no code)
   — that is the safe fallback, not the goal.

### Deploy order (v4.7 — superseded by the v4.7.1 Brevo steps above)

1. Verified Resend domain + `EMAIL_FROM` on that domain (above).
2. **Backend v4.7 first:** copy ALL files in this folder into the
   GitHub repo `backend` folder (replace), commit, push; Render
   -> Manual Deploy -> Deploy latest commit if it does not
   auto-deploy. Keep `PYTHON_VERSION=3.12.0` and Root Directory
   `backend`. Verify `GET /health`: version 4.7.0, healthy,
   model loaded, Postgres, `email_configured: true`,
   `confirmation_code_required: true`. Existing env vars
   (DATABASE_URL, ADMIN_API_KEY, payment values, Google,
   Turnstile, ALLOWED_ORIGINS) stay as they are.
3. **Mandatory second-Gmail code test:** sign up on the live
   backend with a *different* Gmail than the Resend account
   owner's. Confirm: code email arrives; login before entering
   the code is refused (403 EMAIL_NOT_VERIFIED); a wrong code is
   rejected; resend inside 30 seconds sends nothing new, after
   30 seconds a fresh code arrives and the old code no longer
   works; the correct newest code logs in; logging out and back
   in works with no code. Also confirm an existing user and
   Google login still enter directly, and forgot-password email
   arrives. Check Render Logs for `email_send_failed` lines if
   anything does not arrive (status only, no secrets).
4. **Then Website v7.6:** copy the three public values from the
   live `config.js` (support email, Turnstile site key, Google
   Client ID) into the v7.6 `config.js`, Netlify drop ALL files,
   run its test checklist.
5. Rollback: redeploy Backend v4.6 folder contents / Website
   v7.5 the same way. The `email_codes` table can stay; v4.6
   ignores it. Note: accounts created unverified under v4.7
   would need the v4.6 verify-link resend path if rolled back.

Honest limits: codes are only as reliable as email delivery;
the login-first website gate is UX, real protection is this
backend refusing sessions/scans without verification + login;
session tokens still live in browser localStorage (7 days).
No unhackable / 100% claims.

---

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


## v4.5 Continue with Google (2026-12-13) — READ FIRST

- **POST /auth/google**: browser sends Google ID token, backend
  verifies it server-side with google-auth (signature, audience
  == `GOOGLE_CLIENT_ID` env, issuer, expiry), requires verified
  email, then issues the normal 7-day PhishGuard session.
  Rate-limited like login. Unset `GOOGLE_CLIENT_ID` -> honest
  503, email login unaffected. No client secret exists/stored.
- Account rules: lookup by Google account ID (`google_sub`,
  unique, never exposed) -> same verified email links to the
  existing password account -> otherwise new Free account,
  Early Bird tokens 10/5, unusable random password hash
  (`has_password=0`), no known PhishGuard password. Name and
  profile picture are NOT stored; only email + google_sub.
- Admin Users now shows Login type: google / password / linked.
- Turnstile CAPTCHA stays on email signup/login; Google flow
  uses Google's own sign-in checks instead.
- Includes ALL v4.4 security hardening below.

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

Deploy v4.5: same copy-paste-push as v4.4 below (folder
`phishguard-backend-v4.5`, Summary `Backend v4.5 Google login +
security hardening`), Render Environment add `GOOGLE_CLIENT_ID`
(public client ID) plus existing vars, Manual Deploy, check `/`
version **4.5.0**, `/health` healthy/postgres, `/docs` 404,
`/payments/config` -> `google_login_configured: true`.


## v4.4 Security hardening (2026-12-13) — READ FIRST

Fixes the teacher's 19-point security checklist (see SECURITY.md
for the full mapping). Includes everything from v4.3 (Admin
Users) plus:

- **Rate limiting**: login 10/5min per IP+email, signup 5/hour/IP,
  predict 60/min/IP, admin 30/5min/IP -> 429 + Retry-After.
  In-memory per instance (fine for single Render instance).
- **Cloudflare Turnstile CAPTCHA** on signup/login, fail-closed
  when `TURNSTILE_SECRET_KEY` is set. YOU must create free keys:
  Cloudflare dashboard -> Turnstile -> Add site, hostname
  `phishguard-checker.netlify.app`. Put the **secret key** in
  Render Environment as `TURNSTILE_SECRET_KEY` (never GitHub/chat)
  and the **site key** in Website v7.3 `config.js`
  (`TURNSTILE_SITE_KEY`). Enforcement starts the moment the
  secret exists in Render, even if the website has no site key
  yet — follow the CAPTCHA SAFE ORDER box below. Check
  `GET /payments/config` -> `captcha_configured`.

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

- **Admin audit log**: approvals/rejections/users-list views
  logged; `GET /admin/audit-log` (X-Admin-Key).
- **Security headers** on every API response; **/docs closed**
  in production (`ENABLE_API_DOCS=true` only for local dev).
- **Input hardening**: password minimum 8 for new signups
  (existing logins unaffected), field/body size caps.
- **Duplicate order guard**: repeating a pending plan+method
  order returns the existing order, no second payable order.
- `psycopg[binary]` updated 3.2.4 -> 3.2.13; pip-audit clean.

Deploy v4.4: download/extract, GitHub Desktop -> Repository ->
Show in Explorer -> `backend` folder, copy ALL files from
`phishguard-backend-v4.4` (Ctrl+A, Ctrl+C) into repo `backend`
(Ctrl+V, Replace), verify `backend/models/phishing_model.joblib`
exists, Commit to main, Push origin. In Render Environment keep
`PYTHON_VERSION=3.12.0`, `ALLOWED_ORIGINS=https://phishguard-checker.netlify.app`,
`DATABASE_URL`, `ADMIN_API_KEY`, payment variables, and ADD
`TURNSTILE_SECRET_KEY` when you create Turnstile keys. Then
Manual Deploy -> Deploy latest commit, wait Live, check `/`
shows version **4.4.0**, `/health` healthy, `/docs` returns 404.
Secrets ONLY in Render Environment — never GitHub, never chat.
Admin page is now `pg-control-panel.html` on the website
(unlinked — bookmark it, do not share it).

Dataset/algorithm unchanged: PhiUSIIL Phishing URL Dataset,
UCI 967; ExtraTrees (300 trees) trained model; verdict tiers
Safe <0.35, Suspicious 0.35-0.75, Phishing >=0.75. Tokens:
Free 5 (Early Bird 10), Pro Rs 799 = 100 (200), Premium
Rs 1,499 = 1,000 (2,000); 1 successful scan = 1 token.

## v4.3 Admin Users (included in v4.4) (2026-12-12)
New owner-only endpoint `GET /admin/users` (header `X-Admin-Key`,
same protection as admin payments: 503 if `ADMIN_API_KEY` is not
set in Render Environment, 401 for a wrong key). Returns total
count plus up to 500 users sorted by signup order: id, email,
effective plan, stored plan, token balance/allowance, Early Bird,
signup order, joined date, plan expiry.

**Passwords are NEVER returned.** User passwords are stored only
as PBKDF2-HMAC-SHA256 hashes (200,000 iterations, per-user salt);
the plain password does not exist anywhere in the system and
cannot be viewed by anyone, including the admin. The endpoint
selects explicit columns and `password_hash` is not one of them.
A user who forgets their password needs a reset flow, never
password disclosure. No verdict, token, price, or payment
semantics changed from v4.2.

Deploy v4.3 (same as v4.2): download/extract, GitHub Desktop ->
Repository -> Show in Explorer -> `backend` folder, copy ALL files
from `phishguard-backend-v4.3` (Ctrl+A, Ctrl+C) into repo
`backend` (Ctrl+V, Replace), verify
`backend/models/phishing_model.joblib` exists, Commit to main,
Push origin, Render Manual Deploy -> Deploy latest commit, wait
Live, check `/` shows version 4.3.0 and `/health` healthy.
Render Environment must keep: `PYTHON_VERSION=3.12.0` (numpy
2.5.5 needs Python >=3.12; psycopg-binary 3.2.4 has a cp312 wheel
but no cp314), `ALLOWED_ORIGINS=https://phishguard-checker.netlify.app`,
`DATABASE_URL`, `ADMIN_API_KEY`, payment account variables.
Secrets go ONLY in Render Environment — never GitHub, never chat.


## v4.2 urgent bug fix (2026-12-11)
Live v4.1 `POST /predict` returned **500 Internal Server Error** on
Render Postgres (signup/login/health worked; website misleadingly
showed "Backend offline"; failed scans charged no token). Root
cause, reproduced against a real Postgres: the usage-counter
upsert `DO UPDATE SET count = count + 1` raises Postgres
`AmbiguousColumn: column reference "count" is ambiguous` (SQLite
allows it, which is why local tests passed). Fixed to
`SET count = usage.count + 1`, valid in both Postgres and SQLite.
Also: predict server errors now return JSON `detail` with CORS
headers (HTTPException) and roll back, instead of bare 500 text;
a failed scan still charges nothing. No verdict, token, price, or
payment semantics changed.

Pakistani manual payment version with **unified subscription tokens**.
International payment (Polar/Paddle) and Safepay automatic checkout
are **NOT integrated yet** — the order/activation design is ready to
add them later (a future webhook can approve the same order shape).

## Unified tokens = subscription (final, 2026-12-11)

**1 successful scan = 1 token.** There is no separate token balance
and there are no token packs to buy.

| Plan | Price | Tokens/month | Early Bird tokens/month |
|---|---|---:|---:|
| Free | Rs 0 | **5** | **10** |
| Pro | **Rs 799/month** | **100** | **200** |
| Premium | **Rs 1,499/month** | **1,000** | **2,000** |

Early Bird = first 100 registered users, double tokens.

Exact token behaviour:
- Signup starts Free with **5 tokens** (Early Bird **10**).
- Admin approval of Pro **sets token balance to exactly 100**
  (Early Bird **200**). Premium approval sets **1,000** (Early Bird
  **2,000**). It does not add on top of the old balance.
- Renewing the same paid plan resets balance to the full allowance
  and extends expiry by 30 days.
- Every successful `POST /predict` consumes exactly **1 token**,
  whether `use_token` is true or false (`use_token` is accepted only
  for compatibility with older website/extension clients).
- Failed scans (401 login, 422 bad URL, 503 model) consume nothing.
- At **0 tokens**, `/predict` returns HTTP 429 ("Tokens finished —
  upgrade or wait for refill") and the model is not run.
- **Monthly refill:** on the first request in a new calendar month
  (UTC), balance refills to the current plan allowance. Unused
  tokens do **not** accumulate.
- **Expiry:** paid plans last 30 days from admin approval. After
  expiry the account falls back to Free and balance resets to
  **5** (Early Bird **10**). Downgrading to Free does the same
  immediately.
- `GET /auth/me` returns `plan`, `is_early_bird`/`early_bird`,
  `token_balance`, `token_allowance`, plus compatibility aliases
  `monthly_limit` (= allowance), `used_this_month`
  (= allowance − balance), `remaining_this_month` (= balance).

Migration from v4: existing accounts keep their plan/expiry. On
first v4.1 request their balance is set/capped to their current
plan allowance above (a v4 Pro user who showed 5 welcome tokens
now correctly shows 100, or 200 Early Bird). Legacy token-pack
orders still in the database cannot be approved in v4.1 — reject
them and ask the user to buy a plan.

## How payment works
1. User signs up (always Free, 5/10 tokens) and logs in.
2. User chooses Pro/Premium + method (NayaPay / JazzCash /
   Easypaisa / Raast) on Website v7.1.
3. Backend creates an order: reference `PG-XXXXXXXX`, exact amount,
   status `pending`, expires in 48 hours. `token_amount` on the
   order records the allowance the plan grants.
4. Website shows the configured receiving account (from Render env
   vars). If placeholders remain, it shows
   **"payment details not configured yet"** — never fake numbers.
5. User sends the exact amount, submits TRX ID + sender details.
   Status becomes `submitted`. Each TRX ID can be used only once
   (duplicate returns HTTP 409).
6. Owner verifies amount + TRX ID **inside the wallet/bank app**
   (never screenshot alone), then approves on Website v7.1
   `pg-control-panel.html` or via curl below.
7. Only on approval does the plan activate for 30 days and the
   token balance get set to the plan allowance. Rejected/expired
   orders activate nothing.
8. `POST /auth/plan` can only downgrade to Free. Paid self-upgrade
   returns HTTP 402.

## Detector, dataset, algorithm
- Dataset: **PhiUSIIL Phishing URL Dataset, UCI 967**
  (235,370 rows after dedup: 100,520 phishing / 134,850 legitimate).
- Algorithm: **ExtraTrees** (300 trees), 10 model features from
  11 extracted URL features; IsHTTPS excluded so HTTPS alone is
  never treated as Safe. Model: `models/phishing_model.joblib`.
- Verdicts: Safe <0.35, Suspicious 0.35–<0.75, Phishing >=0.75.
- Measured reserved-test: accuracy 0.8218, phishing F1 0.7604,
  precision 0.8808, recall 0.6689. Probabilities are raw model
  votes, not calibrated; about a third of phishing URLs are missed
  by the model alone, so lookalike/brand rules sit on top.

## Environment variables (Render → Environment)
Set in Render only. Never share secret values in chat/GitHub.
```
DATABASE_URL=<Neon Postgres URL>
ALLOWED_ORIGINS=https://phishguard-checker.netlify.app
PYTHON_VERSION=3.12.0
ADMIN_API_KEY=<long random secret you invent>
TURNSTILE_SECRET_KEY=<only after website site key is live — see SAFE ORDER above>
PAYMENT_ACCOUNT_TITLE=YOUR_ACCOUNT_TITLE_HERE
PAYMENT_NAYAPAY_ACCOUNT=YOUR_NAYAPAY_NUMBER_HERE
PAYMENT_JAZZCASH_ACCOUNT=YOUR_JAZZCASH_NUMBER_HERE
PAYMENT_EASYPAISA_ACCOUNT=YOUR_EASYPAISA_NUMBER_HERE
PAYMENT_RAAST_IBAN=YOUR_RAAST_IBAN_HERE
```
Replace placeholders with your real receiving details **in Render**,
not in code. Secrets (`DATABASE_URL`, `ADMIN_API_KEY`, payment
account numbers) go **only** in Render → Environment → Add
Environment Variable — never in the backend folder, GitHub, or chat.
`PYTHON_VERSION` must be exactly `3.12.0`: numpy 2.5.5 needs
Python >=3.12, and psycopg-binary 3.2.4 ships a cp312 wheel but no
cp314 wheel, so Render's default Python 3.14 and Python 3.11 both
fail to build. `ALLOWED_ORIGINS` is your exact Netlify origin, no
trailing slash. If `ADMIN_API_KEY` is unset, admin endpoints are
disabled (503). There is no default admin key.

## Admin approval (curl alternative to pg-control-panel.html)
```bash
curl -H "X-Admin-Key: YOUR_ADMIN_KEY" \
  "https://phishguard-3nep.onrender.com/admin/payments?status=submitted"
curl -X POST -H "X-Admin-Key: YOUR_ADMIN_KEY" \
  https://phishguard-3nep.onrender.com/admin/payments/PG-XXXXXXXX/approve
curl -X POST -H "X-Admin-Key: YOUR_ADMIN_KEY" -H "Content-Type: application/json" \
  -d '{"reason":"Payment could not be verified."}' \
  https://phishguard-3nep.onrender.com/admin/payments/PG-XXXXXXXX/reject
```

## Update your live Render backend (step by step)
1. GitHub Desktop → Repository → **Show in Explorer** → open the
   **`backend`** folder. Open this downloaded
   `phishguard-backend-v4.2` folder in another window, press
   **Ctrl+A** then **Ctrl+C**, go to the repo `backend` folder,
   press **Ctrl+V** → **Replace the files in the destination**.
2. Verify **`backend/models/phishing_model.joblib`** (54 MB) exists
   in the repo after pasting, and keep it there. The included `.gitignore` does NOT hide it — do not add a
   `backend/models/*.joblib` line back, or Render will report
   `model_not_loaded` again.
3. Do not commit `users.db`, `.env`, or secret keys.
4. GitHub Desktop → Changes: check files are ticked, Summary
   `Backend v4.2 fix predict Postgres bug`, **Commit to main**, then
   **Push origin**.
5. Render: Root Directory must be exactly `backend`.
   Start: `uvicorn app:app --host 0.0.0.0 --port $PORT`.
6. Render → Environment: set the variables above, including
   `ALLOWED_ORIGINS` = your exact Netlify origin, no trailing `/`.
7. Render → **Manual Deploy → Deploy latest commit**. Wait, then open
   `https://phishguard-3nep.onrender.com/health` — must say
   `healthy`, `model_loaded: true`, and `/` must say version
   `4.2.0`. `database: postgres` is recommended; SQLite on Render
   can be wiped on restart, losing accounts, tokens and orders.

## Local run
```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
set ADMIN_API_KEY=<your local test key>
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```
Or double-click `start-backend-v4.2.bat`.

## Honest limits
- Manual approval is not instant and has fraud risk: always verify
  amount + TRX ID in your wallet/bank app before approving.
- No Safepay/Polar/Paddle yet. Safepay needs a proper current bank
  account + NTN (NayaPay is an EMI wallet, not a bank account).
  International customers cannot auto-pay yet; Polar is the planned
  later addition. No earnings are guaranteed.
- Unused tokens do not roll over; monthly refill replaces balance.
