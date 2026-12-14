/* Website v7.5 — email verification, password reset, admin 2FA (TOTP).
 * Website v7.5 — Pakistani manual payment + unified subscription tokens.
 * Pro Rs 799/month = 100 tokens, Premium Rs 1,499/month = 1,000 tokens,
 * Free = 5 tokens. Early Bird (first 100 users) double: 10 / 200 / 2,000.
 * 1 successful scan = 1 token. No token packs, no separate balance.
 * Token balance/allowance come from Backend v4.1 /auth/me and
 * /predict responses only — never localStorage. The login session
 * token is stored in localStorage ('phishguard_token', 7-day expiry);
 * that is a login credential, not scan tokens.
 * API address is set in config.js (PHISHGUARD_API_URL), loaded
 * before this file on every page. International payment is not
 * integrated yet; manual NayaPay/JazzCash/Easypaisa/Raast only.
 * Verdict tiers: Safe < 0.35, Suspicious 0.35 to < 0.75, Phishing >= 0.75.
 */

var API_BASE_URL = (typeof PHISHGUARD_API_URL !== 'undefined' && PHISHGUARD_API_URL)
  ? PHISHGUARD_API_URL
  : 'http://127.0.0.1:8000';
var TOKEN_KEY = 'phishguard_token';
var HISTORY_KEY = 'phishguard_history';
var SAFE_THRESHOLD = 0.35;
var PHISHING_THRESHOLD = 0.75;
var PLANS = { free: 5, pro: 100, premium: 1000 };
var PLAN_PRICES_PKR = { free: 0, pro: 799, premium: 1499 };
var _serverTokenBalance = 0;
var _serverTokenAllowance = 0;

/* ---------- Storage shim (localStorage in browser, memory in Node) ---------- */
var _memoryStore = {};
function storeGet(key) {
  try { if (typeof localStorage !== 'undefined') return localStorage.getItem(key); } catch (e) {}
  return Object.prototype.hasOwnProperty.call(_memoryStore, key) ? _memoryStore[key] : null;
}
function storeSet(key, value) {
  try { if (typeof localStorage !== 'undefined') { localStorage.setItem(key, value); return; } } catch (e) {}
  _memoryStore[key] = value;
}
function storeRemove(key) {
  try { if (typeof localStorage !== 'undefined') { localStorage.removeItem(key); return; } } catch (e) {}
  delete _memoryStore[key];
}
function storeJson(key, fallback) {
  try { var raw = storeGet(key); return raw ? JSON.parse(raw) : fallback; } catch (e) { return fallback; }
}

/* ---------- Pure helpers (also tested in Node) ---------- */
function normalizeUrl(input) {
  var text = (input || '').trim();
  if (!text) return null;
  if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(text)) text = 'https://' + text;
  try { return new URL(text).toString(); } catch (e) { return null; }
}
function verdictFor(probability) {
  if (probability >= PHISHING_THRESHOLD) return 'Phishing';
  if (probability >= SAFE_THRESHOLD) return 'Suspicious';
  return 'Safe';
}
function probabilityOf(data) {
  if (data && typeof data.phishing_probability === 'number') return data.phishing_probability;
  if (data && typeof data.probability === 'number') return data.probability;
  return null;
}
function verdictInfo(data) {
  var probability = probabilityOf(data);
  var verdict = (data && data.verdict) || (probability === null ? 'Unknown' : verdictFor(probability));
  var css = verdict === 'Phishing' ? 'phishing' : verdict === 'Suspicious' ? 'suspicious' : verdict === 'Safe' ? 'safe' : '';
  return {
    verdict: verdict, probability: probability, css: css,
    percent: probability === null ? '—' : Math.round(probability * 100) + '%',
    indicators: (data && data.indicators && data.indicators.length) ? data.indicators : ['No specific reasons returned.'],
    decisionSource: (data && data.decision_source) || '—',
    modelVersion: (data && data.model_version) || '—',
    paidWithToken: !!(data && data.paid_with_token),
    usage: data && data.usage ? data.usage : null
  };
}
function tokenAllowance(plan, isEarlyBird) {
  var base = PLANS[plan] || PLANS.free;
  return isEarlyBird ? base * 2 : base;
}
function monthlyLimit(plan, isEarlyBird) { return tokenAllowance(plan, isEarlyBird); }

/* ---------- Unified subscription tokens (Backend v4.1) ---------- */
function getTokenBalance() { return _serverTokenBalance; }
function getTokenAllowance() { return _serverTokenAllowance; }
function setTokenBalance(n, allowance) {
  _serverTokenBalance = Math.max(0, Math.floor(n || 0));
  if (typeof allowance === 'number') _serverTokenAllowance = Math.max(0, Math.floor(allowance));
  return _serverTokenBalance;
}
function tokenBalanceAfter(balance, spend) { return Math.max(0, (balance || 0) - (spend || 0)); }

/* ---------- Scan history (persistent, local only) ---------- */
function getHistory() { return storeJson(HISTORY_KEY, []); }
function addHistory(url, info) {
  var list = getHistory();
  list.unshift({ url: url, verdict: info.verdict, percent: info.percent, at: new Date().toISOString() });
  storeSet(HISTORY_KEY, JSON.stringify(list.slice(0, 20)));
  return list;
}


/* ---------- Admin users rendering (pure, tested in Node) ---------- */
function escapeHtmlText(text) {
  return String(text === null || text === undefined ? '' : text)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function adminUserRowHtml(u) {
  var joined = u.created_at ? String(u.created_at).slice(0, 10) : '—';
  var expiry = u.plan_expires_at ? String(u.plan_expires_at).slice(0, 10) : '—';
  return '<tr><td>' + escapeHtmlText(u.signup_order) + '</td>'
    + '<td>' + escapeHtmlText(u.email) + '</td>'
    + '<td>' + escapeHtmlText(u.plan) + '</td>'
    + '<td>' + escapeHtmlText(u.auth_provider || 'password') + '</td>'
    + '<td>' + escapeHtmlText(u.token_balance) + ' / ' + escapeHtmlText(u.token_allowance) + '</td>'
    + '<td>' + (u.is_early_bird ? 'Yes' : 'No') + '</td>'
    + '<td>' + escapeHtmlText(joined) + '</td>'
    + '<td>' + escapeHtmlText(expiry) + '</td></tr>';
}
function adminUsersTableHtml(users) {
  if (!users || !users.length) return '<p class="muted">No users yet.</p>';
  return '<table class="admin-users-table"><thead><tr><th>#</th><th>Email</th><th>Plan</th>'
    + '<th>Login</th><th>Tokens</th><th>Early Bird</th><th>Joined</th><th>Plan expiry</th></tr></thead><tbody>'
    + users.map(adminUserRowHtml).join('') + '</tbody></table>';
}

function adminAuditRowHtml(e) {
  return '<tr><td>' + escapeHtmlText(e.id) + '</td>'
    + '<td>' + escapeHtmlText(e.action) + '</td>'
    + '<td>' + escapeHtmlText(e.order_ref || '—') + '</td>'
    + '<td>' + escapeHtmlText(e.detail || '') + '</td>'
    + '<td>' + escapeHtmlText(e.ip || '') + '</td>'
    + '<td>' + escapeHtmlText(e.created_at ? String(e.created_at).slice(0, 19).replace('T', ' ') : '') + '</td></tr>';
}
function adminAuditTableHtml(entries) {
  if (!entries || !entries.length) return '<p class="muted">No admin actions logged yet.</p>';
  return '<table class="admin-users-table"><thead><tr><th>#</th><th>Action</th><th>Order</th>'
    + '<th>Detail</th><th>IP</th><th>When (UTC)</th></tr></thead><tbody>'
    + entries.map(adminAuditRowHtml).join('') + '</tbody></table>';
}
function turnstileConfigured() {
  return typeof TURNSTILE_SITE_KEY !== 'undefined' && !!String(TURNSTILE_SITE_KEY).trim();
}
function googleConfigured() {
  return typeof GOOGLE_CLIENT_ID !== 'undefined' && !!String(GOOGLE_CLIENT_ID).trim();
}
/* Pure error wording for Google login failures (tested in Node). */
function googleErrorMessage(err) {
  if (!err) return 'Google sign-in failed. Please try again, or use email and password.';
  if (err.status === 503) return 'Google login is not configured yet on the server. Use email and password for now.';
  if (err.status === 401) return 'Google sign-in could not be verified. Please try again.';
  if (err.status === 403) return 'Your Google email is not verified. Verify it with Google first, or use email and password.';
  if (err.status === 409) return err.message || 'This email is already registered. Log in with email and password.';
  if (err.status === 429) return 'Too many attempts. Please wait a minute and try again.';
  if (err.kind === 'offline') return 'Could not reach the backend. It may be waking up — wait up to 50 seconds and try Google sign-in again. No token was charged.';
  return err.message || 'Google sign-in failed. Please try again, or use email and password.';
}


/* ---------- Email verification / password reset (v7.5, pure) ---------- */
function isVerificationRequired(data) {
  return !!(data && data.verification_required);
}
function isUnverifiedError(err) {
  return !!(err && err.status === 403 && /verif/i.test(String(err.message || '')));
}
function tokenFromSearch(search) {
  try { return new URLSearchParams(search || '').get('token') || ''; } catch (e) { return ''; }
}
function validateNewPassword(password, confirm) {
  if (!password || password.length < 8) return 'Password must be at least 8 characters.';
  if (confirm !== undefined && password !== confirm) return 'Passwords do not match. Type the same password in both boxes.';
  return null;
}
/* Enumeration-safe: never reveal whether an account exists. */
function forgotPasswordMessage(data) {
  if (data && data.message) return String(data.message);
  return 'If an account exists for that email, we have sent a password reset link. Check your inbox (and spam folder). The link expires soon.';
}
function resendVerificationMessage(data) {
  if (data && data.message) return String(data.message);
  return 'If that account still needs verification, we have sent a new verification link. Check your inbox (and spam folder).';
}
function verifyEmailErrorMessage(err) {
  if (!err) return 'Could not verify your email. Please try again.';
  if (err.kind === 'offline') return 'Could not reach the backend. It may be waking up — wait up to 50 seconds and click Verify again.';
  if (err.status === 400 || err.status === 401 || err.status === 404 || err.status === 410 || err.status === 422)
    return 'This verification link is invalid or has expired. Log in and use "Resend verification email", or sign up again.';
  if (err.status === 429) return 'Too many attempts. Please wait a minute and try again.';
  return err.message || 'Could not verify your email. Please try again.';
}
function resetPasswordErrorMessage(err) {
  if (!err) return 'Could not reset your password. Please try again.';
  if (err.kind === 'offline') return 'Could not reach the backend. It may be waking up — wait up to 50 seconds and try again.';
  if (err.status === 400 || err.status === 401 || err.status === 404 || err.status === 410)
    return 'This reset link is invalid or has expired. Request a new one from Forgot password.';
  if (err.status === 422) return err.message || 'Password must be at least 8 characters.';
  if (err.status === 429) return 'Too many attempts. Please wait a minute and try again.';
  return err.message || 'Could not reset your password. Please try again.';
}
function authEmailErrorMessage(err, fallback) {
  if (!err) return fallback;
  if (err.kind === 'offline') return 'Could not reach the backend. It may be waking up — wait up to 50 seconds and try again.';
  if (err.status === 429) return 'Too many attempts. Please wait a minute and try again.';
  if (err.status === 400 || err.status === 403) return err.message || fallback;
  return err.message || fallback;
}
/* Admin 401 wording: key and/or TOTP code (v7.5). */
function adminErrorMessage(err) {
  var msg = (err && err.message) || 'Admin request failed.';
  if (err && err.status === 401)
    return msg + ' — check your admin key and, if 2FA is set up, enter a fresh 6-digit code from your authenticator app (codes change every 30 seconds). Leave the code blank only if 2FA is not set up yet.';
  return msg;
}

/* ---------- API calls (fetch only, no DOM) ---------- */
function authHeaders(token) {
  var headers = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = 'Bearer ' + token;
  return headers;
}
async function readErrorDetail(response) {
  try { var data = await response.json(); if (data && data.detail) return data.detail; } catch (e) {}
  return 'Backend returned HTTP ' + response.status;
}
async function signup(email, password, plan, turnstileToken) {
  var response = await fetch(API_BASE_URL + '/auth/signup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: email, password: password, plan: plan, turnstile_token: turnstileToken || null }) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = response.status === 409 ? 'exists' : response.status === 422 ? 'invalid' : 'http'; err.status = response.status; throw err; }
  return response.json();
}
async function login(email, password, turnstileToken) {
  var response = await fetch(API_BASE_URL + '/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: email, password: password, turnstile_token: turnstileToken || null }) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = response.status === 401 ? 'wrong-password' : (response.status === 403 ? 'unverified' : 'http'); err.status = response.status; throw err; }
  return response.json();
}
async function googleLogin(idToken) {
  var response;
  try {
    response = await fetch(API_BASE_URL + '/auth/google', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id_token: idToken }) });
  } catch (e) { var offline = new Error('Backend is offline — could not reach ' + API_BASE_URL); offline.kind = 'offline'; throw offline; }
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.status = response.status; err.kind = response.status === 503 ? 'not-configured' : response.status === 401 ? 'invalid' : 'http'; throw err; }
  return response.json();
}

async function postAuthJson(path, body) {
  var response;
  try {
    response = await fetch(API_BASE_URL + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  } catch (e) { var offline = new Error('Backend is offline — could not reach ' + API_BASE_URL); offline.kind = 'offline'; throw offline; }
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.status = response.status; err.kind = response.status === 429 ? 'limit' : 'http'; throw err; }
  return response.json();
}
/* Verification/reset tokens come from the email link URL only.
   They are never stored in localStorage. */
function verifyEmail(token) { return postAuthJson('/auth/verify-email', { token: token }); }
function resendVerification(email, turnstileToken) {
  return postAuthJson('/auth/resend-verification', { email: email, turnstile_token: turnstileToken || null });
}
function forgotPassword(email, turnstileToken) {
  return postAuthJson('/auth/forgot-password', { email: email, turnstile_token: turnstileToken || null });
}
function resetPassword(token, newPassword) {
  return postAuthJson('/auth/reset-password', { token: token, new_password: newPassword });
}
async function fetchMe(token) {
  var response = await fetch(API_BASE_URL + '/auth/me', { headers: authHeaders(token) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = 'unauthorized'; err.status = response.status; throw err; }
  return response.json();
}
async function changePlan(token, plan) {
  var response = await fetch(API_BASE_URL + '/auth/plan', { method: 'POST', headers: authHeaders(token), body: JSON.stringify({ plan: plan }) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = response.status === 401 ? 'unauthorized' : 'http'; err.status = response.status; throw err; }
  return response.json();
}
async function predictUrl(url, token, useToken) {
  if (!token) { var noToken = new Error('Log in first to check URLs.'); noToken.kind = 'no-token'; throw noToken; }
  var response;
  try {
    // v7.1: 1 successful scan = 1 unified token. use_token is sent
    // only for API compatibility; the backend deducts 1 either way.
    response = await fetch(API_BASE_URL + '/predict', { method: 'POST', headers: authHeaders(token), body: JSON.stringify({ url: url, use_token: !!useToken }) });
  } catch (e) { var offline = new Error('Backend is offline — could not reach ' + API_BASE_URL); offline.kind = 'offline'; throw offline; }
  if (!response.ok) {
    var detail = await readErrorDetail(response);
    var err = new Error(detail);
    err.kind = response.status === 401 ? 'unauthorized' : response.status === 429 ? 'limit' : response.status === 422 ? 'invalid' : response.status === 503 ? 'model' : 'http';
    err.status = response.status; throw err;
  }
  return response.json();
}
async function apiJson(path, token, options) {
  options = options || {};
  var headers;
  if (options.adminKey || options.adminTotp) {
    headers = { 'Content-Type': 'application/json' };
    if (options.adminKey) headers['X-Admin-Key'] = options.adminKey;
    var totp = options.adminTotp ? String(options.adminTotp).trim() : '';
    if (totp) headers['X-Admin-TOTP'] = totp;
  } else { headers = authHeaders(token); }
  var response = await fetch(API_BASE_URL + path, { method: options.method || 'GET', headers: headers, body: options.body ? JSON.stringify(options.body) : undefined });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.status = response.status; throw err; }
  return response.json();
}
function createPaymentOrder(token, body) { return apiJson('/payments/orders', token, { method: 'POST', body: body }); }
function fetchPaymentOrders(token) { return apiJson('/payments/orders', token); }
function submitPaymentOrder(token, ref, body) { return apiJson('/payments/orders/' + encodeURIComponent(ref) + '/submit', token, { method: 'POST', body: body }); }
function fetchPaymentConfig() { return apiJson('/payments/config', null); }
async function checkBackendHealth() {
  try { var response = await fetch(API_BASE_URL + '/health'); if (!response.ok) return { online: false }; var data = await response.json(); return { online: true, modelLoaded: !!data.model_loaded, modelVersion: data.model_version || null }; }
  catch (e) { return { online: false }; }
}

/* ---------- Browser wiring (only runs in a browser) ---------- */
if (typeof document !== 'undefined') {
  document.addEventListener('DOMContentLoaded', function () {
    function $(id) { return document.getElementById(id); }
    function getToken() { return storeGet(TOKEN_KEY); }
    function setToken(t) { storeSet(TOKEN_KEY, t); }
    function clearToken() { storeRemove(TOKEN_KEY); }
    function escapeHtml(text) {
      return String(text).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
    }
    var currentUser = null;
    var mode = 'login';

    /* Nav: active link, mobile menu, auth links. */
    var navToggle = $('nav-toggle'), mainNav = $('main-nav');
    if (navToggle && mainNav) navToggle.addEventListener('click', function () {
      var open = mainNav.classList.toggle('open');
      navToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    var page = (location.pathname.split('/').pop() || 'index.html').replace('.html', '') || 'index';
    document.querySelectorAll('[data-nav]').forEach(function (a) { if (a.getAttribute('data-nav') === page) a.classList.add('active'); });

    function setStatus(health) {
      var dot = $('backend-dot'), text = $('backend-status-text');
      if (!dot || !text) return;
      if (health.online) { dot.className = 'dot dot-green'; text.textContent = health.modelLoaded ? 'Backend online · ' + (health.modelVersion || 'model loaded') : 'Backend online · model NOT loaded'; }
      else { dot.className = 'dot dot-red'; text.textContent = 'Backend offline — waking up, wait and refresh'; }
    }
    function renderTokens() {
      var balance = getTokenBalance();
      ['token-balance', 'token-balance-account', 'token-balance-nav'].forEach(function (id) { var el = $(id); if (el) el.textContent = String(balance); });
      var allowEls = ['token-allowance', 'token-allowance-account'];
      allowEls.forEach(function (id) { var el = $(id); if (el) el.textContent = String(getTokenAllowance()); });
      var list = $('token-history-list');
      if (list) {
        list.innerHTML = '<li class="muted">Tokens are your subscription allowance on the server: Free 5, Pro 100, Premium 1,000 per month (Early Bird double). 1 successful scan uses 1 token. Tokens refill monthly and do not accumulate.</li>';
      }
      if (currentUser) updateUsage(currentUser);
    }
    function renderHistory() {
      var list = getHistory();
      var ul = $('history-list');
      if (ul) ul.innerHTML = list.length ? list.slice(0, 10).map(function (e) { var css = e.verdict === 'Phishing' ? 'phishing' : e.verdict === 'Suspicious' ? 'suspicious' : 'safe'; return '<li><span class="badge badge-' + css + '">' + escapeHtml(e.verdict) + '</span> ' + escapeHtml(e.percent) + ' — ' + escapeHtml(e.url) + '</li>'; }).join('') : '<li class="muted">No checks yet.</li>';
      var tbody = $('history-table-body');
      if (tbody) tbody.innerHTML = list.length ? list.map(function (e) { var css = e.verdict === 'Phishing' ? 'phishing' : e.verdict === 'Suspicious' ? 'suspicious' : 'safe'; return '<tr><td><span class="badge badge-' + css + '">' + escapeHtml(e.verdict) + '</span></td><td>' + escapeHtml(e.url) + '</td><td>' + escapeHtml(e.percent) + '</td><td>' + escapeHtml(new Date(e.at).toLocaleString()) + '</td></tr>'; }).join('') : '<tr><td colspan="4" class="muted">No checks yet — scan a URL on the Scan page.</td></tr>';
      var total = $('stat-scans'); if (total) total.textContent = String(list.length);
    }
    function setLoggedInUI(user) {
      if (user && typeof user.token_balance === 'number') { setTokenBalance(user.token_balance, user.token_allowance); renderTokens(); }
      var expEl = $('plan-expiry'); if (expEl) expEl.textContent = user && user.plan_expires_at ? ('Paid plan expires: ' + new Date(user.plan_expires_at).toLocaleDateString()) : 'Free plan — no expiry.';
      var loggedIn = !!user;
      ['nav-login', 'nav-signup'].forEach(function (id) { var el = $(id); if (el) el.hidden = loggedIn; });
      ['nav-account', 'nav-logout'].forEach(function (id) { var el = $(id); if (el) el.hidden = !loggedIn; });
      var chip = $('account-chip'); if (chip) chip.hidden = !loggedIn;
      if (user) {
        var emailEls = ['account-email', 'usage-email'];
        emailEls.forEach(function (id) { var el = $(id); if (el) el.textContent = user.email; });
        var planName = user.plan.charAt(0).toUpperCase() + user.plan.slice(1);
        ['account-plan-badge', 'usage-plan-badge'].forEach(function (id) { var el = $(id); if (el) el.textContent = planName; });
        ['account-early-badge', 'usage-early-badge'].forEach(function (id) { var el = $(id); if (el) el.hidden = !user.is_early_bird; });
        updateUsage(user);
        document.querySelectorAll('.plan-card').forEach(function (card) { var isCurrent = card.getAttribute('data-plan-card') === user.plan; var tag = card.querySelector('.current-plan-tag'); if (tag) tag.hidden = !isCurrent; });
      }
    }
    function updateUsage(user) {
      var allowance = (typeof user.token_allowance === 'number') ? user.token_allowance : user.monthly_limit;
      var balance = (typeof user.token_balance === 'number') ? user.token_balance : user.remaining_this_month;
      var used = Math.max(0, allowance - balance);
      var t = $('usage-text'); if (t) t.textContent = balance + ' / ' + allowance + ' tokens left';
      var r = $('usage-reset'); if (r) r.textContent = 'Tokens refill ' + user.resets_on;
      var rem = $('usage-remaining'); if (rem) rem.textContent = balance > 0 ? balance + ' token' + (balance === 1 ? '' : 's') + ' left — 1 scan uses 1 token.' : 'Tokens finished — upgrade your plan or wait for monthly refill.';
      var fill = $('usage-fill'); if (fill) { fill.style.width = allowance > 0 ? Math.round((used / allowance) * 100) + '%' : '0%'; fill.className = 'usage-fill' + (balance <= 0 ? ' full' : allowance && used / allowance >= 0.8 ? ' near' : ''); }
      var btn = $('check-button'); if (btn) btn.disabled = balance < 1;
      var s = $('stat-usage'); if (s) s.textContent = balance + ' / ' + allowance + ' tokens';
      var p = $('stat-plan'); if (p) p.textContent = user.plan.charAt(0).toUpperCase() + user.plan.slice(1) + (user.is_early_bird ? ' (Early Bird ×2)' : '');
    }
    function renderUser(user) {
      currentUser = user; setLoggedInUI(user);
      var authCard = $('auth-card'); if (authCard) authCard.hidden = true;
      var accountCard = $('account-card'); if (accountCard) accountCard.hidden = false;
      var loginRequired = $('login-required'); if (loginRequired) loginRequired.hidden = true;
    }
    function logOut(message) {
      clearToken(); currentUser = null; setLoggedInUI(null);
      var authCard = $('auth-card'); if (authCard) authCard.hidden = false;
      var accountCard = $('account-card'); if (accountCard) accountCard.hidden = true;
      var loginRequired = $('login-required'); if (loginRequired) loginRequired.hidden = false;
      var btn = $('check-button'); if (btn) btn.disabled = true;
      var resultBox = $('result'); if (resultBox) resultBox.hidden = true;
      if (message) { var err = $('auth-error'); if (err) { err.textContent = message; err.hidden = false; } }
    }
    async function refreshMe() {
      var token = getToken(); if (!token) { setLoggedInUI(null); return false; }
      try { var data = await fetchMe(token); renderUser(data.user); return true; }
      catch (e) { logOut('Your session ended — please log in again.'); return false; }
    }

    /* Auth forms: login.html / signup.html (data-mode), plus v3-style tabs if present. */
    var authForm = $('auth-form');
    if (authForm) {
      mode = authForm.getAttribute('data-mode') || 'login';
      var params = new URLSearchParams(location.search);
      if (mode === 'signup' && params.get('plan')) { var radio = authForm.querySelector('input[name="plan"][value="' + params.get('plan') + '"]'); if (radio) radio.checked = true; }
      var tabLogin = $('tab-login'), tabSignup = $('tab-signup');
      if (tabLogin && tabSignup) {
        var setMode = function (m) { mode = m; tabLogin.className = 'tab-btn' + (m === 'login' ? ' tab-active' : ''); tabSignup.className = 'tab-btn' + (m === 'signup' ? ' tab-active' : ''); var row = $('signup-plan-row'); if (row) row.hidden = (m !== 'signup'); var s = $('auth-submit'); if (s) s.textContent = m === 'login' ? 'Log in' : 'Sign up'; };
        tabLogin.addEventListener('click', function () { setMode('login'); });
        tabSignup.addEventListener('click', function () { setMode('signup'); });
        setMode(mode);
      }
      /* Continue with Google (v7.4): Google Identity Services.
         Button renders only when GOOGLE_CLIENT_ID is set in
         config.js. The credential ID token is sent to the backend
         for server-side verification; it is never stored here.
         Turnstile CAPTCHA stays on email login/signup; Google's
         own sign-in checks cover this flow. */
      var googleBox = $('google-login-box'), googleNote = $('google-login-note');
      if (googleBox) {
        if (!googleConfigured()) {
          if (googleNote) googleNote.textContent = 'Google login is not configured yet — use email and password below.';
        } else {
          var gisScript = document.createElement('script');
          gisScript.src = 'https://accounts.google.com/gsi/client';
          gisScript.async = true; gisScript.defer = true;
          gisScript.onload = function () {
            if (!window.google || !window.google.accounts) return;
            window.google.accounts.id.initialize({
              client_id: GOOGLE_CLIENT_ID,
              callback: async function (response) {
                var authError = $('auth-error');
                try {
                  if (!response || !response.credential) throw new Error('Google did not return a sign-in token. Please try again.');
                  var data = await googleLogin(response.credential);
                  setToken(data.token); renderUser(data.user);
                  location.href = 'account.html';
                } catch (e) {
                  if (authError) { authError.textContent = googleErrorMessage(e); authError.hidden = false; }
                }
              }
            });
            window.google.accounts.id.renderButton($('google-button'), {
              type: 'standard', theme: 'outline', size: 'large',
              text: 'continue_with', shape: 'pill', width: 320
            });
          };
          gisScript.onerror = function () {
            if (googleNote) googleNote.textContent = 'Google sign-in could not load. Use email and password below.';
          };
          document.head.appendChild(gisScript);
        }
      }
      /* Turnstile CAPTCHA (v7.3): rendered only when a site key is
         configured in config.js. Token is single-use; backend
         verifies it server-side and fails closed when its secret
         key is set. */
      var turnstileWidgetId = null;
      if (turnstileConfigured() && $('turnstile-box')) {
        var tsScript = document.createElement('script');
        tsScript.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
        tsScript.async = true; tsScript.defer = true;
        tsScript.onload = function () {
          if (window.turnstile) turnstileWidgetId = window.turnstile.render('#turnstile-box', { sitekey: TURNSTILE_SITE_KEY });
        };
        document.head.appendChild(tsScript);
      }
      /* Resend verification (v7.5): shown after signup needs
         verification or login is blocked as unverified. Uses the
         email just entered; Turnstile token is single-use, so the
         widget is reset for a fresh token before resending. */
      var pendingVerifyEmail = '';
      var showResend = function (email) {
        pendingVerifyEmail = email || pendingVerifyEmail;
        var box = $('resend-verification-box'); if (box) box.hidden = false;
      };
      var resetTurnstile = function () {
        try { if (window.turnstile && turnstileWidgetId !== null) window.turnstile.reset(turnstileWidgetId); } catch (e) {}
      };
      var resendBtn = $('resend-verification-btn');
      if (resendBtn) resendBtn.addEventListener('click', async function () {
        var msg = $('resend-verification-msg');
        var email = pendingVerifyEmail || ($('auth-email') ? $('auth-email').value.trim() : '');
        if (!email) { if (msg) { msg.textContent = 'Enter your email above first, then click Resend.'; msg.hidden = false; } return; }
        var tsToken = null;
        if (turnstileConfigured()) {
          tsToken = (window.turnstile && turnstileWidgetId !== null) ? window.turnstile.getResponse(turnstileWidgetId) : null;
          if (!tsToken) { if (msg) { msg.textContent = 'Please complete the CAPTCHA above first, then click Resend verification email again.'; msg.hidden = false; } return; }
        }
        resendBtn.disabled = true;
        try {
          var data = await resendVerification(email, tsToken);
          if (msg) { msg.textContent = resendVerificationMessage(data); msg.hidden = false; }
        } catch (e) {
          if (msg) { msg.textContent = authEmailErrorMessage(e, 'Could not resend the verification email. Please try again.'); msg.hidden = false; }
        } finally { resendBtn.disabled = false; resetTurnstile(); }
      });
      authForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        var email = $('auth-email').value.trim(), password = $('auth-password').value;
        var authError = $('auth-error'), authSubmit = $('auth-submit');
        if (!email || !password) { if (authError) { authError.textContent = 'Enter your email and password.'; authError.hidden = false; } return; }
        if (mode === 'signup' && password.length < 8) { if (authError) { authError.textContent = 'Password must be at least 8 characters.'; authError.hidden = false; } return; }
        if (authSubmit) authSubmit.disabled = true;
        try {
          var data;
          var tsToken = null;
          if (turnstileConfigured()) {
            tsToken = (window.turnstile && turnstileWidgetId !== null) ? window.turnstile.getResponse(turnstileWidgetId) : null;
            if (!tsToken) { if (authError) { authError.textContent = 'Please complete the CAPTCHA first.'; authError.hidden = false; } if (authSubmit) authSubmit.disabled = false; return; }
          }
          if (mode === 'signup') { var plan = 'free'; var checked = authForm.querySelector('input[name="plan"]:checked'); plan = checked ? checked.value : 'free'; data = await signup(email, password, plan, tsToken); }
          else { data = await login(email, password, tsToken); }
          if (isVerificationRequired(data)) {
            /* No token is issued until the email is verified:
               do not store anything or redirect to the account. */
            var authMessage = $('auth-message');
            if (authMessage) { authMessage.textContent = (data.message || 'Account created. Please check your email and click the verification link, then log in.') + ' Did not get it? Use Resend below.'; authMessage.hidden = false; }
            if (authError) authError.hidden = true;
            showResend(email); resetTurnstile();
            return;
          }
          setToken(data.token); renderUser(data.user);
          location.href = 'account.html';
        } catch (e) {
          if (isUnverifiedError(e) || e.kind === 'unverified') {
            if (authError) { authError.textContent = (e.message || 'Please verify your email first.') + ' Check your inbox for the verification link, or resend it below.'; authError.hidden = false; }
            showResend(email); resetTurnstile();
          } else if (authError) { authError.textContent = e.kind === 'exists' ? 'That email is already registered. Switch to Log in.' : e.kind === 'wrong-password' ? 'Wrong email or password.' : (e.message || 'Could not reach the backend. Is it running?'); authError.hidden = false; }
        } finally { if (authSubmit) authSubmit.disabled = false; }
      });
    }
    /* ---------- v7.5 pages: verify / forgot / reset ---------- */
    /* Turnstile for forgot-password (no auth-form on that page). */
    var forgotForm = $('forgot-form');
    var forgotTurnstileId = null;
    if (forgotForm && turnstileConfigured() && $('turnstile-box')) {
      var ftsScript = document.createElement('script');
      ftsScript.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      ftsScript.async = true; ftsScript.defer = true;
      ftsScript.onload = function () {
        if (window.turnstile) forgotTurnstileId = window.turnstile.render('#turnstile-box', { sitekey: TURNSTILE_SITE_KEY });
      };
      document.head.appendChild(ftsScript);
    }
    if (forgotForm) forgotForm.addEventListener('submit', async function (event) {
      event.preventDefault();
      var email = $('forgot-email').value.trim();
      var msg = $('forgot-message'), errBox = $('forgot-error'), btn = $('forgot-submit');
      if (errBox) errBox.hidden = true;
      if (!email) { if (errBox) { errBox.textContent = 'Enter your email address.'; errBox.hidden = false; } return; }
      var tsToken = null;
      if (turnstileConfigured()) {
        tsToken = (window.turnstile && forgotTurnstileId !== null) ? window.turnstile.getResponse(forgotTurnstileId) : null;
        if (!tsToken) { if (errBox) { errBox.textContent = 'Please complete the CAPTCHA first.'; errBox.hidden = false; } return; }
      }
      if (btn) btn.disabled = true;
      try {
        var data = await forgotPassword(email, tsToken);
        if (msg) { msg.textContent = forgotPasswordMessage(data); msg.hidden = false; }
      } catch (e) {
        if (errBox) { errBox.textContent = authEmailErrorMessage(e, 'Could not send the reset email. Please try again.'); errBox.hidden = false; }
      } finally {
        if (btn) btn.disabled = false;
        try { if (window.turnstile && forgotTurnstileId !== null) window.turnstile.reset(forgotTurnstileId); } catch (e2) {}
      }
    });

    /* Verify email: token from URL query only, never stored.
       A button click (not auto-run) so email scanners that
       pre-open links do not consume the token. */
    var verifyBtn = $('verify-email-btn');
    if (verifyBtn) {
      var verifyToken = tokenFromSearch(location.search);
      var vMsg = $('verify-message'), vErr = $('verify-error');
      if (!verifyToken) {
        verifyBtn.disabled = true;
        if (vErr) { vErr.textContent = 'This verification link is missing its token. Open the full link from your email, or log in and resend the verification email.'; vErr.hidden = false; }
      }
      verifyBtn.addEventListener('click', async function () {
        if (vErr) vErr.hidden = true;
        verifyBtn.disabled = true;
        try {
          var data = await verifyEmail(verifyToken);
          if (vMsg) { vMsg.textContent = (data && data.message) || 'Your email is verified. You can now log in.'; vMsg.hidden = false; }
          verifyBtn.hidden = true;
        } catch (e) {
          if (vErr) { vErr.textContent = verifyEmailErrorMessage(e); vErr.hidden = false; }
          verifyBtn.disabled = false;
        }
      });
    }

    /* Reset password: token from URL query only, never stored. */
    var resetForm = $('reset-form');
    if (resetForm) {
      var resetToken = tokenFromSearch(location.search);
      var rErr0 = $('reset-error');
      if (!resetToken && rErr0) { rErr0.textContent = 'This reset link is missing its token. Open the full link from your email, or request a new one from Forgot password.'; rErr0.hidden = false; }
      resetForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        var pw = $('reset-password').value, confirmPw = $('reset-confirm').value;
        var msg = $('reset-message'), errBox = $('reset-error'), btn = $('reset-submit');
        if (msg) msg.hidden = true;
        var problem = !resetToken ? 'This reset link is missing its token. Request a new one from Forgot password.' : validateNewPassword(pw, confirmPw);
        if (problem) { if (errBox) { errBox.textContent = problem; errBox.hidden = false; } return; }
        if (errBox) errBox.hidden = true;
        if (btn) btn.disabled = true;
        try {
          var data = await resetPassword(resetToken, pw);
          if (msg) { msg.textContent = ((data && data.message) || 'Your password has been reset.') + ' You can now log in with your new password.'; msg.hidden = false; }
          resetForm.hidden = true;
        } catch (e) {
          if (errBox) { errBox.textContent = resetPasswordErrorMessage(e); errBox.hidden = false; }
          if (btn) btn.disabled = false;
        }
      });
    }

    document.querySelectorAll('.logout-btn, #logout-button, #nav-logout').forEach(function (b) { b.addEventListener('click', function () { logOut(); location.href = 'index.html'; }); });

    /* Plan buttons: Free = downgrade, paid = create Pakistani payment order. */
    document.querySelectorAll('.plan-btn[data-plan]').forEach(function (button) {
      button.addEventListener('click', async function (event) {
        if (event) event.preventDefault();
        var plan = button.getAttribute('data-plan');
        var token = getToken();
        if (!token) { location.href = 'signup.html?plan=' + plan; return; }
        button.disabled = true;
        try {
          if (plan === 'free') { var data = await changePlan(token, plan); renderUser(data.user); alert('Downgraded to Free. Tokens reset to the Free allowance (5, or 10 Early Bird).'); }
          else {
            var methodEl = $('payment-method');
            var method = methodEl ? methodEl.value : 'nayapay';
            var orderData = await createPaymentOrder(token, { order_type: 'plan', plan: plan, method: method });
            location.href = 'payment.html?ref=' + encodeURIComponent(orderData.order.order_ref);
          }
        } catch (e) { alert('Could not start payment: ' + e.message); }
        finally { button.disabled = false; }
      });
    });

    /* Home scan box: go to Scan page and run it there. */
    var homeForm = $('home-check-form');
    if (homeForm) homeForm.addEventListener('submit', function (event) {
      event.preventDefault();
      var v = $('home-url-input').value.trim();
      if (v) location.href = 'scan.html?url=' + encodeURIComponent(v);
    });

    /* Checker (Scan page). */
    var form = $('check-form');
    if (form) {
      var input = $('url-input'), checkButton = $('check-button'), clearButton = $('clear-button');
      var loading = $('loading'), errorBox = $('error-box'), resultBox = $('result'), loginRequired = $('login-required');
      var showError = function (html) { if (!errorBox) return; errorBox.innerHTML = html; errorBox.hidden = false; if (resultBox) resultBox.hidden = true; };
      var showResult = function (data, url, tokenUsed) {
        var info = verdictInfo(data);
        if (errorBox) errorBox.hidden = true;
        if (resultBox) resultBox.hidden = false;
        var badge = $('verdict-badge'); if (badge) { badge.textContent = info.verdict; badge.className = 'badge badge-' + info.css; }
        var prob = $('probability-text'); if (prob) prob.textContent = info.percent;
        var fill = $('risk-fill'); if (fill) { fill.style.width = info.probability === null ? '0%' : Math.round(info.probability * 100) + '%'; fill.className = 'risk-fill' + (info.css ? ' ' + info.css : ''); }
        var ru = $('result-url'); if (ru) ru.textContent = url;
        var il = $('indicators-list'); if (il) il.innerHTML = info.indicators.map(function (item) { return '<li>' + escapeHtml(item) + '</li>'; }).join('');
        var ds = $('decision-source'); if (ds) ds.textContent = info.decisionSource;
        var mv = $('model-version'); if (mv) mv.textContent = info.modelVersion;
        var usageEl = $('result-usage');
        if (usageEl) usageEl.textContent = info.usage ? ('Tokens: ' + info.usage.token_balance + ' / ' + info.usage.token_allowance + ' left (' + info.usage.plan + (info.usage.is_early_bird ? ', Early Bird ×2' : '') + ') · 1 scan used 1 token · refills ' + info.usage.resets_on) : '';
        addHistory(url, info); renderHistory(); renderTokens();
      };
      var runCheck = async function (rawInput) {
        var url = normalizeUrl(rawInput);
        if (!url) { showError('Please paste a valid URL, for example <code>https://www.google.com/</code>.'); return; }
        var token = getToken();
        if (!token) { showError('<strong>Log in first.</strong> <a href="login.html">Log in</a> or <a href="signup.html">sign up free</a> to check URLs.'); return; }
        var useToken = true; // API compatibility; backend deducts 1 token per successful scan
        if (currentUser && getTokenBalance() < 1) { showError('<strong>Tokens finished.</strong> Upgrade on the <a href="pricing.html">Pricing page</a> (Pro Rs 799 = 100 tokens, Premium Rs 1,499 = 1,000 tokens; Early Bird double) or wait for monthly refill.'); return; }
        if (loading) loading.hidden = false;
        if (errorBox) errorBox.hidden = true;
        if (checkButton) checkButton.disabled = true;
        try {
          var data = await predictUrl(url, token, useToken);
          if (typeof data.token_balance === 'number') { setTokenBalance(data.token_balance, data.token_allowance); if (currentUser) { currentUser.token_balance = data.token_balance; currentUser.token_allowance = data.token_allowance; } }
          showResult(data, url, useToken);
          if (data.usage && currentUser) { currentUser.used_this_month = data.usage.used; currentUser.remaining_this_month = data.usage.remaining; currentUser.token_balance = data.usage.token_balance; currentUser.token_allowance = data.usage.token_allowance; updateUsage(currentUser); }
        } catch (e) {
          if (e.kind === 'offline') showError('<strong>Could not reach the backend.</strong> It may be waking up — wait up to 50 seconds, check the status dot at the top, and try again. No token was charged.');
          else if (e.kind === 'no-token' || e.kind === 'unauthorized') { logOut('Your session ended — please log in again.'); showError('<strong>Log in again.</strong> Your session ended or your token was not accepted.'); }
          else if (e.kind === 'limit') { showError('<strong>Tokens finished.</strong> ' + escapeHtml(e.message) + '<br>Upgrade on the <a href="pricing.html">Pricing page</a> or wait for monthly refill.'); refreshMe(); }
          else if (e.kind === 'invalid') showError('That URL was rejected by the backend. Check the spelling and try again.');
          else if (e.kind === 'model') showError('<strong>Model not loaded.</strong> The backend is running but has no model file.');
          else showError('Something went wrong talking to the backend (' + escapeHtml(e.message) + '). Wait a moment and try again — no token was charged for a failed scan.');
        } finally {
          if (loading) loading.hidden = true;
          if (checkButton && currentUser) checkButton.disabled = getTokenBalance() < 1;
          else if (checkButton) checkButton.disabled = false;
        }
      };
      form.addEventListener('submit', function (event) { event.preventDefault(); runCheck(input.value); });
      if (clearButton) clearButton.addEventListener('click', function () { input.value = ''; if (resultBox) resultBox.hidden = true; if (errorBox) errorBox.hidden = true; input.focus(); });
      document.querySelectorAll('.demo-btn').forEach(function (button) { button.addEventListener('click', function () { input.value = button.getAttribute('data-url'); runCheck(button.getAttribute('data-url')); }); });
      var q = new URLSearchParams(location.search);
      if (q.get('url')) { input.value = q.get('url'); runCheck(q.get('url')); }
      if (!getToken() && loginRequired) loginRequired.hidden = false;
    }


    /* Payment page (payment.html) */
    var payRef = new URLSearchParams(location.search).get('ref');
    if ($('payment-order-box')) {
      (async function () {
        var token = getToken();
        if (!token) { $('payment-order-box').innerHTML = '<p><strong>Log in first.</strong> <a href="login.html">Log in</a></p>'; return; }
        try {
          var cfg = await fetchPaymentConfig();
          var mine = await fetchPaymentOrders(token);
          var orders = mine.orders || [];
          var order = orders.filter(function(o){return o.order_ref===payRef;})[0] || orders[0];
          var hist = $('payment-history-list');
          if (hist) hist.innerHTML = orders.length ? orders.map(function(o){return '<li><strong>'+escapeHtml(o.order_ref)+'</strong> — Rs '+o.amount_pkr+' · '+escapeHtml(o.method)+' · <strong>'+escapeHtml(o.status)+'</strong>'+(o.plan?' · '+escapeHtml(o.plan):'')+(o.token_amount?' · grants '+o.token_amount+' tokens':'')+'</li>';}).join('') : '<li class="muted">No payment orders yet.</li>';
          if (!order) { $('payment-order-box').innerHTML = '<p>No order selected. Choose a plan on <a href="pricing.html">Pricing</a>.</p>'; return; }
          var payTo = cfg.methods[order.method] || {};
          var payHtml = payTo.configured
            ? '<p>Send exactly <strong>Rs '+order.amount_pkr+'</strong> via <strong>'+escapeHtml(order.method)+'</strong> to:<br><strong>'+escapeHtml(payTo.account)+'</strong>'+(payTo.account_title?'<br>Account title: '+escapeHtml(payTo.account_title):'')+'<br>Write order reference <strong>'+escapeHtml(order.order_ref)+'</strong> in the payment note if possible.</p>'
            : '<p><strong>Payment details not configured yet.</strong> The owner has not set the '+escapeHtml(order.method)+' account in Render environment variables. Do NOT send money to any other number. Contact support.</p>';
          $('payment-order-box').innerHTML = '<h2>Order '+escapeHtml(order.order_ref)+'</h2><p>Status: <strong>'+escapeHtml(order.status)+'</strong> · Amount: <strong>Rs '+order.amount_pkr+'</strong> · Method: '+escapeHtml(order.method)+'</p>'+payHtml+'<p class="muted small">After sending, submit your TRX ID below. Admin verifies amount + TRX ID in the wallet/bank app (not screenshot alone), then approves. Only then your plan and its tokens activate.</p>';
          var form2 = $('submit-payment-form');
          if (form2) {
            form2.hidden = order.status !== 'pending';
            form2.addEventListener('submit', async function(ev){
              ev.preventDefault();
              try {
                await submitPaymentOrder(token, order.order_ref, { trx_id: $('trx-id').value.trim(), sender_name: $('sender-name').value.trim(), sender_number: $('sender-number').value.trim() });
                alert('Submitted. Admin will verify and approve. Check this page / Account later for status.');
                location.reload();
              } catch(e){ alert('Could not submit: '+e.message); }
            });
          }
        } catch(e) { $('payment-order-box').innerHTML = '<p>Could not load payment order: '+escapeHtml(e.message)+'</p>'; }
      })();
    }
    /* Admin page (pg-control-panel.html, unlinked): key kept in memory only, never stored. */
    if ($('admin-load')) {
      var adminKeyMemory = '';
      var adminTotpMemory = '';
      /* Key + 6-digit TOTP code: memory only, never stored.
         Re-read at click time because codes rotate every 30s. */
      var readAdminCreds = function () {
        adminKeyMemory = $('admin-key').value;
        var totpEl = $('admin-totp');
        adminTotpMemory = totpEl ? totpEl.value.trim() : '';
        return { adminKey: adminKeyMemory, adminTotp: adminTotpMemory };
      };
      var loadAdmin = async function(){
        var creds = readAdminCreds();
        try {
          var data = await apiJson('/admin/payments?status=submitted', null, { adminKey: creds.adminKey, adminTotp: creds.adminTotp });
          var list = $('admin-orders-list');
          list.innerHTML = data.orders.length ? '' : '<li class="muted">No submitted orders waiting.</li>';
          data.orders.forEach(function(o){
            var li = document.createElement('li');
            li.innerHTML = '<strong>'+escapeHtml(o.order_ref)+'</strong> — '+escapeHtml(o.user_email||'')+' · Rs '+o.amount_pkr+' · '+escapeHtml(o.method)+' · TRX '+escapeHtml(o.trx_id||'')+' · sender '+escapeHtml(o.sender_name||'')+' '+escapeHtml(o.sender_number||'')+' ';
            var ok=document.createElement('button'); ok.textContent='Approve'; ok.className='btn btn-small';
            ok.onclick=async function(){ if(!confirm('Verify Rs '+o.amount_pkr+' + TRX '+o.trx_id+' in your wallet/bank app first. Approve?'))return; try{ var c1=readAdminCreds(); await apiJson('/admin/payments/'+encodeURIComponent(o.order_ref)+'/approve',null,{method:'POST',adminKey:c1.adminKey,adminTotp:c1.adminTotp,body:{}}); alert('Approved.'); loadAdmin(); }catch(e){alert(adminErrorMessage(e));} };
            var no=document.createElement('button'); no.textContent='Reject'; no.className='btn btn-ghost btn-small';
            no.onclick=async function(){ try{ var c2=readAdminCreds(); await apiJson('/admin/payments/'+encodeURIComponent(o.order_ref)+'/reject',null,{method:'POST',adminKey:c2.adminKey,adminTotp:c2.adminTotp,body:{reason:'Payment could not be verified.'}}); alert('Rejected.'); loadAdmin(); }catch(e){alert(adminErrorMessage(e));} };
            li.appendChild(ok); li.appendChild(no); list.appendChild(li);
          });
        } catch(e){ alert('Admin load failed: '+adminErrorMessage(e)); }
      };
      $('admin-load').addEventListener('click', loadAdmin);
      var loadUsers = async function(){
        var creds = readAdminCreds();
        var box = $('admin-users-box');
        if (!adminKeyMemory) { box.innerHTML = '<p class="muted">Enter your admin key above first.</p>'; return; }
        box.innerHTML = '<p class="muted">Loading users… (backend may take up to 50 seconds to wake)</p>';
        try {
          var data = await apiJson('/admin/users', null, { adminKey: creds.adminKey, adminTotp: creds.adminTotp });
          var users = data.users || [];
          box.innerHTML = '<p><strong>' + escapeHtml(data.total) + ' registered user(s)</strong>'
            + (data.count < data.total ? ' — showing first ' + escapeHtml(data.count) : '') + '</p>'
            + adminUsersTableHtml(users)
            + '<p class="muted small">Passwords are never shown: they are stored only as PBKDF2 hashes and cannot be viewed by anyone, including the admin.</p>';
        } catch(e) {
          box.innerHTML = '<p><strong>Could not load users:</strong> ' + escapeHtml(adminErrorMessage(e))
            + (e.status === 401 ? '' : ' — wait for the backend to wake up and try again.') + '</p>';
        }
      };
      if ($('admin-users-load')) $('admin-users-load').addEventListener('click', loadUsers);
      var loadAudit = async function(){
        var creds = readAdminCreds();
        var box = $('admin-audit-box');
        if (!adminKeyMemory) { box.innerHTML = '<p class="muted">Enter your admin key above first.</p>'; return; }
        box.innerHTML = '<p class="muted">Loading audit log…</p>';
        try {
          var data = await apiJson('/admin/audit-log', null, { adminKey: creds.adminKey, adminTotp: creds.adminTotp });
          box.innerHTML = '<p><strong>' + escapeHtml(data.count) + ' recent admin action(s)</strong></p>'
            + adminAuditTableHtml(data.entries || []);
        } catch(e) {
          box.innerHTML = '<p><strong>Could not load audit log:</strong> ' + escapeHtml(adminErrorMessage(e))
            + (e.status === 401 ? '' : ' — wait for the backend to wake up and try again.') + '</p>';
        }
      };
      if ($('admin-audit-load')) $('admin-audit-load').addEventListener('click', loadAudit);
    }
    /* Support email placeholders */
    document.querySelectorAll('.support-email').forEach(function(el){
      var em = (typeof PHISHGUARD_SUPPORT_EMAIL !== 'undefined') ? PHISHGUARD_SUPPORT_EMAIL : 'YOUR_SUPPORT_EMAIL_HERE';
      el.textContent = em.indexOf('YOUR_')===0 ? 'support email not configured yet (set PHISHGUARD_SUPPORT_EMAIL in config.js)' : em;
      if (em.indexOf('YOUR_')!==0 && el.tagName==='A') el.href='mailto:'+em;
    });

    renderTokens(); renderHistory(); checkBackendHealth().then(setStatus); refreshMe();
  });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    normalizeUrl: normalizeUrl, verdictFor: verdictFor, verdictInfo: verdictInfo,
    monthlyLimit: monthlyLimit, tokenAllowance: tokenAllowance, PLANS: PLANS,
    getTokenBalance: getTokenBalance, getTokenAllowance: getTokenAllowance, setTokenBalance: setTokenBalance,
    tokenBalanceAfter: tokenBalanceAfter,
    getHistory: getHistory, addHistory: addHistory,
    signup: signup, login: login, verifyEmail: verifyEmail, resendVerification: resendVerification, forgotPassword: forgotPassword, resetPassword: resetPassword, isVerificationRequired: isVerificationRequired, isUnverifiedError: isUnverifiedError, tokenFromSearch: tokenFromSearch, validateNewPassword: validateNewPassword, forgotPasswordMessage: forgotPasswordMessage, resendVerificationMessage: resendVerificationMessage, verifyEmailErrorMessage: verifyEmailErrorMessage, resetPasswordErrorMessage: resetPasswordErrorMessage, authEmailErrorMessage: authEmailErrorMessage, adminErrorMessage: adminErrorMessage, apiJson: apiJson, fetchMe: fetchMe, changePlan: changePlan,
    predictUrl: predictUrl, checkBackendHealth: checkBackendHealth,
    adminUserRowHtml: adminUserRowHtml, adminUsersTableHtml: adminUsersTableHtml, adminAuditRowHtml: adminAuditRowHtml, adminAuditTableHtml: adminAuditTableHtml, turnstileConfigured: turnstileConfigured, googleConfigured: googleConfigured, googleLogin: googleLogin, googleErrorMessage: googleErrorMessage, escapeHtmlText: escapeHtmlText, createPaymentOrder: createPaymentOrder, PLAN_PRICES_PKR: PLAN_PRICES_PKR,
    API_BASE_URL: API_BASE_URL
  };
}
