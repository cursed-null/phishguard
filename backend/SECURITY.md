# PhishGuard Security — Backend v4.7.1 + Website v7.6

## v4.7.1 Brevo verified-Gmail sender (2026-12-22)

- Provider selection: `EMAIL_PROVIDER=brevo|resend` forces one;
  unset defaults to brevo if `BREVO_API_KEY` is set, else resend
  if `RESEND_API_KEY` is set, else unconfigured. Unknown value =
  unconfigured (never silently send via the wrong account).
- Brevo transactional API (`POST https://api.brevo.com/v3/smtp/email`,
  `api-key` header from Render env only) with a Gmail verified as
  a Brevo sender — free, no domain. Brevo may rewrite the visible
  From to `@brevosend.com`; `replyTo` is the verified Gmail.
  Free cap 300/day; first codes may land in Spam.
- `email_configured` requires key + sender for the selected
  provider; `/health` + `/auth/config` expose `email_provider`
  (name or null) — never a key, sender address or secret.
- Safe logging unchanged and extended: failures log context +
  provider name + error type + HTTP status only. Codes, reset
  tokens, API keys, recipient addresses and provider bodies are
  never logged, for either provider.
- `BREVO_API_KEY` lives only in Render Environment, like every
  other secret. A verified own domain later upgrades the sender
  to a branded address with env changes only.

Security hardening + Continue with Google + email verification/reset + admin 2FA + true Postgres RLS + Redis rate limiting release (2026-12-13), built after a teacher
review using a 19-point "vibe-coded SaaS" checklist. This file
maps every point honestly. **No system is unhackable** and this
file makes no such claim; it records what is implemented, what
is partial, what does not apply, and what remains.

Live: Website https://phishguard-checker.netlify.app ·
Backend https://phishguard-3nep.onrender.com

## v4.7 confirmation-code additions (2026-12-22)

- Manual email/password signup issues **no session** until the
  6-digit code emailed to that address is entered
  (`POST /auth/verify-code`). Code: 10-minute expiry, max 5
  attempts, 30-second resend cooldown, newest code only,
  salted PBKDF2 hash at rest (`email_codes`, service-connection
  only — no RLS app-role grant, same as `auth_tokens`).
- `POST /auth/resend-code` is enumeration-safe (identical
  generic response for unknown/verified/cooldown/failed-send)
  and rate-limited per IP+email before any lookup.
  `POST /auth/verify-code` is rate-limited and its generic
  error does not reveal whether the account exists.
- Unverified login = 403 `EMAIL_NOT_VERIFIED`. Existing users
  grandfathered verified; Google users auto-verified, no code.
- Email-send failures are logged with context + provider status
  only — never code/token/key/recipient/provider body.
- **Delivery blocker, stated plainly:** Resend test sender
  `onboarding@resend.dev` can only email the account owner.
  Mandatory public codes require a verified sending domain
  (`EMAIL_FROM` on that domain, Render env only) and a passed
  second-Gmail test; until then delivery to the public is
  unproven and Google login is the fallback path.

## The 19 points

| # | Point | Status | Evidence in PhishGuard |
|---|---|---|---|
| 1 | Row level security | **Done in code, activate to enforce (v4.6)** | True Postgres RLS: ENABLE+FORCE RLS + policies on users/sessions/usage/payments keyed to app.user_id, restricted phishguard_app role (NOBYPASSRLS, least-privilege grants, no audit/auth-token access) via rls_setup.sql; user-scoped API ops use DATABASE_URL_APP and set app.user_id, auth/admin/migrations use the service role. Proven on real Postgres: restricted role sees only own rows, cannot update another user, no setting = no rows, dual-URL API predict/orders/admin work. Until DATABASE_URL_APP is set, app-level scoping applies and /auth/config reports rls_mode honestly. |
| 2 | Auth on every API route | **Done** | `/predict`, `/auth/me`, plan, payment orders require Bearer session (7-day expiry). Admin routes require `X-Admin-Key`. Google login (`POST /auth/google`, v4.5) verifies the Google ID token server-side with google-auth (signature, audience, issuer, expiry), requires verified email, is rate-limited, and issues PhishGuard's own session; the Google token is never stored and no client secret exists. Account linking only on same verified email. Only email + google_sub stored (never exposed); name/picture not stored. Only `/`, `/health`, `/payments/config` are public by design and expose no user data. |
| 3 | Never trust the frontend | **Done** | Tokens, prices, plan activation, Early Bird all decided server-side. Browser cannot set its own balance or upgrade itself (paid self-upgrade returns 402). |
| 4 | Rate limiting | **Done (v4.4, Redis v4.6)** | Login 10/5min IP+email, signup 5/hour/IP, predict 60/min/IP, admin 30/5min/IP, google 20/5min, resend/forgot 3/hour. 429 + Retry-After. Optional Upstash Redis shared counters (hashed keys, no raw email/IP) when UPSTASH env set; Redis down falls back to in-memory, never unlimited. |
| 5 | Sanitize user input | **Done** | Pydantic field caps (email 254, password 128, TRX 64, sender caps), URL max 2048 chars, email trim/lowercase, password minimum 8 on new signups, request body cap 16 KB (413), HTML-escaping of all user data rendered on the website. |
| 6 | Parameterized queries | **Done** | Every SQL statement uses bound parameters (`?` translated to `%s` on Postgres). No string-built SQL with user input. |
| 7 | Lock down CORS | **Done** | `ALLOWED_ORIGINS` exact Netlify origin only, never `*` in production. |
| 8 | HTTPS everywhere | **Done** | Netlify + Render both HTTPS with HSTS. |
| 9 | Stop IDOR bugs | **Done** | Cross-user order submit/view blocked and tested (404, not leaking existence); tokens only spendable by the session owner. |
| 10 | Debug mode off in prod | **Done (v4.4)** | No reload/debug; FastAPI `/docs`, `/redoc`, `/openapi.json` return 404 unless `ENABLE_API_DOCS=true` is explicitly set (local dev only). |
| 11 | CAPTCHA on public forms | **Done, needs keys (v4.4)** | Cloudflare Turnstile on signup+login. Backend fails closed (400 missing / 403 invalid) when `TURNSTILE_SECRET_KEY` is set in Render Environment; website renders the widget when `TURNSTILE_SITE_KEY` is set in `config.js`. Enforcement starts as soon as the secret is set: any client sending no token (old website, Extension v3.2, App v2) then gets HTTP 400 on login/signup, so the site key must be live on the website first — see CAPTCHA SAFE ORDER in COMPLETE_SETUP.md. Until the secret is set, CAPTCHA is off and `/payments/config` reports `captcha_configured: false` honestly. |
| 12 | Log admin actions | **Done (v4.4)** | `admin_audit_log` table records payment approved/rejected and users-list views with time + IP, viewable at `GET /admin/audit-log` and on the admin page. Admin key and passwords are never logged. |
| 13 | Private storage buckets | **N/A** | No file storage/buckets exist. Database is private on Neon; model file is in the GitHub repo by necessity for Render deploy and contains no user data or secrets. |
| 14 | Hide admin pages properly | **Done (v7.3)** | Admin page moved from `admin.html` to unlinked `pg-control-panel.html`, `noindex,nofollow`, robots.txt disallow, no nav/footer links. This is an obscurity layer only — real protection is the admin key + rate limiting on the API. Bookmark the new URL; do not share it. |
| 15 | Update vulnerable packages | **Done (v4.4)** | `psycopg[binary]` 3.2.4 -> 3.2.13 (cp312 wheel verified). `pip-audit` on requirements.txt (2026-12-13): **no known vulnerabilities found**. sklearn/numpy/pandas pins intentionally unchanged for trained-model compatibility (numpy 2.5.5 needs Python >=3.12; Render `PYTHON_VERSION=3.12.0`). Re-run pip-audit monthly. |
| 16 | Check file upload types | **N/A** | No file uploads anywhere in the product. Request bodies are JSON only, size-capped. |
| 17 | Security review | **Done** | This file is the review record: 19-point mapping, real-app failure mapping below, honest remaining gaps. Reviewed against code + live checks (/docs exposure and missing CSP were found this way and fixed in v4.4/v7.3). |
| 18 | Security headers | **Done (v4.4/v7.3)** | Backend: CSP `default-src 'none'; frame-ancestors 'none'`, `X-Frame-Options: DENY`, nosniff, `Referrer-Policy: no-referrer`, Permissions-Policy. Website `_headers`: CSP allowing own assets + backend connect + Turnstile script/frame, frame-ancestors none, nosniff, referrer/permissions policy. `style-src 'unsafe-inline'` is required because pages use inline `style=` attributes; scripts need no unsafe-inline (no inline scripts). |
| 19 | Verify webhook signatures | **N/A (yet)** | No webhooks: Pakistani payment is manual with admin verification in the wallet app. When Polar/Safepay is added later, webhook signature verification is mandatory before activation — noted here so it is not forgotten. |

**Score: 15 Done in code (incl. true RLS) + CAPTCHA built
(needs owner Turnstile keys) + 3 N/A (buckets, uploads,
webhooks) = 19 points. Extra beyond the list, all built:
Google login (needs Client ID), email verification + password
reset (needs Resend key), admin 2FA TOTP (needs owner secret),
Redis rate limiting (optional Upstash). Each activates by env
var only; until activated its config flag reports false honestly
and the previous behaviour keeps working.** Before v4.4/v7.3 it was roughly 7 done /
4 partial / 4 missing / 4 N/A.**

## Real-app failures list

| Failure | Handling |
|---|---|
| Payment failure | Orders stay `pending`, expire after 48h, plan never activates without admin-verified TRX. Wrong amount/TRX -> reject. |
| Refund | Refund policy page exists; refunds are manual via the same wallet, admin decides. No automatic card refunds because no card gateway yet. |
| Stock mismatch | "Stock" here is tokens: deduction is one atomic UPDATE with `token_balance >= 1` guard; two simultaneous scans cannot spend the same last token. |
| Server crash | Render restarts the service; accounts/payments survive in Neon Postgres (not local disk). Failed scan charges no token (rollback). |
| API timeout | Render free instance sleeps; first check can take 30-60s. Website says so honestly and charges nothing for a failed/waking check. |
| Duplicate request | Duplicate TRX ID blocked (unique + 409). v4.4: repeating the same pending plan+method order returns the existing order instead of creating a second payable one. |
| Security attack | Rate limiting + CAPTCHA (once keys set) + hashed passwords (PBKDF2 200k, per-user salt) + locked CORS + headers + audit log + admin key compared in constant time. |

## Honest remaining gaps

1. **Activation pending** — code is built+tested; Google/Turnstile/
   Resend/TOTP/RLS/Redis switch on one env var at a time in the
   SAFE ACTIVATION SEQUENCE in COMPLETE_SETUP.md. Live site is
   still the older version until deployed.
2. **Session token in localStorage** — an XSS bug could steal it;
   CSP + no-inline-scripts reduce the risk. HttpOnly cookies are
   NOT implemented: website (Netlify) and backend (Render) are
   cross-domain and extension/app use Bearer tokens, so cookies
   would need a same-domain redesign. Documented, not hidden.
3. **Manual payment trust** — approval depends on the owner
   checking amount+TRX in the wallet app, never screenshot alone.
4. **Resend test sender** — onboarding@resend.dev only emails the
   Resend account owner; verify an own domain before public launch
   or verification emails to real users will not arrive.
5. **Old verify/reset tokens** stay valid until expiry/first use
   even if a newer one is issued (each single-use, hashed at rest).

## Reply draft for sir (updated)

> Assalam-o-Alaikum Sir, thank you for the checklist. I checked
> my project against all 19 points and fixed the missing ones:
> rate limiting on login/signup/scan/admin, Cloudflare CAPTCHA,
> admin audit log, security headers with CSP, API docs closed in
> production, admin page moved to an unlinked address, duplicate
> order protection, and a package vulnerability audit (clean).
> I also added Continue with Google with server-side ID-token
> verification (never trusting the frontend), verified-email
> account linking, and no Google password ever touching my server.
> Some points were already implemented: hashed passwords,
> parameterized queries, locked CORS, server-side tokens.
> Buckets/uploads/webhooks do not apply yet. I then implemented
> the remaining items too: email verification and password reset
> (hashed single-use tokens), admin 2FA with authenticator codes,
> true Postgres row-level security with a restricted database
> role (tested: one user cannot read or change another user's
> rows at the database level), and optional Redis rate limiting.
> Each switches on safely one step at a time. Honest remaining
> gap: session token storage needs a same-domain redesign for
> HttpOnly cookies. I want to learn running a real app securely,
> not only building it.
