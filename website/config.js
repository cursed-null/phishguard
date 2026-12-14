// PhishGuard Website v7.5 — edit THIS file only.
// Backend address (your live Render backend). Change if it moves.
var PHISHGUARD_API_URL = 'https://phishguard-3nep.onrender.com';
// Support email shown on Contact / Terms / Refund pages.
// IMPORTANT before Netlify drop: your LIVE site already has your
// real support email in config.js. Put that same real email here
// (replace the placeholder) or the live site will lose it.
// Never put secret keys here.
var PHISHGUARD_SUPPORT_EMAIL = 'YOUR_SUPPORT_EMAIL_HERE';
// Pakistani payment account numbers are NOT stored here. They are
// set as Render environment variables on the backend
// (PAYMENT_NAYAPAY_ACCOUNT etc.) and shown by /payments/config.
// If they are still placeholders, the site says
// "payment details not configured yet" instead of fake numbers.
// Cloudflare Turnstile CAPTCHA (v7.3): put your PUBLIC site key
// here (it is safe to show in the browser). Empty = widget hidden
// and CAPTCHA off. The SECRET key goes ONLY in Render Environment
// as TURNSTILE_SECRET_KEY — never in this file, GitHub or chat.
// Create free keys: Cloudflare dashboard -> Turnstile -> Add site
// (hostname: phishguard-checker.netlify.app).
var TURNSTILE_SITE_KEY = '';

// Continue with Google (v7.4): put your PUBLIC Google OAuth Web
// client ID here (ends in .apps.googleusercontent.com). It is
// safe to show in the browser. Empty = Google button hidden and
// email/password login only. Put the SAME client ID in Render
// Environment as GOOGLE_CLIENT_ID so the backend can verify ID
// tokens. There is NO client secret in this flow — never put any
// secret in this file. Create it: Google Cloud Console -> Google
// Auth Platform / APIs & Services -> Credentials -> Create OAuth
// client ID -> Web application -> Authorized JavaScript origins:
// https://phishguard-checker.netlify.app and
// http://127.0.0.1:8002 (local). No redirect URI is needed.
var GOOGLE_CLIENT_ID = '';
