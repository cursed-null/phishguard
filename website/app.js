/* PhishGuard Website v4.1 — Hybrid Ideal, app.js (v4 + Tokens that work)
 *
 * Reuses Website v3 (v2) auth / predict / usage / plan logic unchanged:
 *   POST /auth/signup {email,password,plan} -> {token,user}
 *   POST /auth/login  {email,password}      -> {token,user}
 *   GET  /auth/me     (Bearer token)        -> {user}
 *   POST /auth/plan   (Bearer token) {plan} -> {user}
 *   POST /predict     (Bearer token) {url, use_token?} -> verdict + usage
 *     use_token=true (Backend v3.1): skips the monthly-limit 429 gate,
 *     does NOT count toward the monthly limit, response has
 *     paid_with_token=true. Login token still required (401).
 * Token in localStorage ('phishguard_token'), 7-day expiry on backend.
 * /predict without token -> 401; over monthly limit -> 429.
 * Plans/month: Free 5, Pro 100, Premium 1000. Early Bird (first 100
 * users) doubles them: 10 / 200 / 2000.
 * Verdict tiers: Safe < 0.35, Suspicious 0.35 to < 0.75, Phishing >= 0.75
 *
 * NEW in v4 (website-side only, Backend v3 is NOT changed):
 *   - Multi-page: the same script runs on every page, and guards
 *     for elements that are not on that page.
 *   - Tokens (v4.1, works with Backend v3.1): 1 token = 1 extra scan.
 *     Balance in localStorage ('phishguard_tokens'), new visitors get a
 *     5-token welcome bonus. Packs (10 / 50 / 100) are demo only,
 *     no payment. Tick "Pay with 1 token" on Scan: predictUrl sends
 *     {url, use_token: true}, Backend v3.1 skips the 429 gate and does
 *     NOT count the check, and the token is spent locally only after
 *     a successful check. Honest limit: token balance is still stored
 *     in this browser only (localStorage), not on the server, and no
 *     real payment is taken. Needs Backend v3.1 — against Backend v3
 *     a token check still counts and still gets 429 at the limit.
 *     See tokens.html.
 *   - Scan history is now persistent (localStorage,
 *     'phishguard_history', newest first, max 20) and shown on
 *     Scan and Account, not just the current session.
 * Change API_BASE_URL here if the backend runs on another host/port.
 */

var API_BASE_URL = 'http://127.0.0.1:8000';
var TOKEN_KEY = 'phishguard_token';
var TOKENS_KEY = 'phishguard_tokens';
var TOKEN_HISTORY_KEY = 'phishguard_token_history';
var HISTORY_KEY = 'phishguard_history';
var SAFE_THRESHOLD = 0.35;
var PHISHING_THRESHOLD = 0.75;
var PLANS = { free: 5, pro: 100, premium: 1000 };
var WELCOME_TOKENS = 5;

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
function monthlyLimit(plan, isEarlyBird) {
  var base = PLANS[plan] || PLANS.free;
  return isEarlyBird ? base * 2 : base;
}

/* ---------- Tokens (v4.1: works with Backend v3.1, see header comment) ---------- */
function getTokenBalance() {
  var raw = storeGet(TOKENS_KEY);
  if (raw === null || raw === undefined) { storeSet(TOKENS_KEY, String(WELCOME_TOKENS)); return WELCOME_TOKENS; }
  var n = parseInt(raw, 10);
  return isNaN(n) || n < 0 ? 0 : n;
}
function setTokenBalance(n) { storeSet(TOKENS_KEY, String(Math.max(0, Math.floor(n)))); return getTokenBalance(); }
function tokenBalanceAfter(balance, spend) { return Math.max(0, (balance || 0) - (spend || 0)); }
function logTokenEvent(amount, reason) {
  var list = storeJson(TOKEN_HISTORY_KEY, []);
  list.unshift({ amount: amount, reason: reason, at: new Date().toISOString() });
  storeSet(TOKEN_HISTORY_KEY, JSON.stringify(list.slice(0, 50)));
  return list;
}
function getTokenHistory() { return storeJson(TOKEN_HISTORY_KEY, []); }
function addTokens(n, reason) {
  var balance = getTokenBalance() + n;
  setTokenBalance(balance);
  logTokenEvent(n, reason || ('Token pack: +' + n + ' tokens (demo, no payment)'));
  return balance;
}
function spendToken(reason) {
  var balance = getTokenBalance();
  if (balance < 1) return false;
  setTokenBalance(balance - 1);
  logTokenEvent(-1, reason || 'Scan paid with 1 token');
  return true;
}

/* ---------- Scan history (persistent, local only) ---------- */
function getHistory() { return storeJson(HISTORY_KEY, []); }
function addHistory(url, info) {
  var list = getHistory();
  list.unshift({ url: url, verdict: info.verdict, percent: info.percent, at: new Date().toISOString() });
  storeSet(HISTORY_KEY, JSON.stringify(list.slice(0, 20)));
  return list;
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
async function signup(email, password, plan) {
  var response = await fetch(API_BASE_URL + '/auth/signup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: email, password: password, plan: plan }) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = response.status === 409 ? 'exists' : response.status === 422 ? 'invalid' : 'http'; err.status = response.status; throw err; }
  return response.json();
}
async function login(email, password) {
  var response = await fetch(API_BASE_URL + '/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: email, password: password }) });
  if (!response.ok) { var err = new Error(await readErrorDetail(response)); err.kind = response.status === 401 ? 'wrong-password' : 'http'; err.status = response.status; throw err; }
  return response.json();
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
    // v4.1: tell Backend v3.1 when this check is paid with a Token.
    // use_token=true skips the monthly-limit 429 gate and is not counted.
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
      else { dot.className = 'dot dot-red'; text.textContent = 'Backend offline — start it first'; }
    }
    function renderTokens() {
      var balance = getTokenBalance();
      ['token-balance', 'token-balance-account', 'token-balance-nav'].forEach(function (id) { var el = $(id); if (el) el.textContent = String(balance); });
      var list = $('token-history-list');
      if (list) {
        var h = getTokenHistory();
        list.innerHTML = h.length ? h.map(function (e) { return '<li>' + (e.amount > 0 ? '+' : '') + e.amount + ' — ' + escapeHtml(e.reason) + ' <span class="muted small">' + escapeHtml(new Date(e.at).toLocaleString()) + '</span></li>'; }).join('') : '<li class="muted">No token activity yet. Your welcome bonus is 5 tokens.</li>';
      }
      var useToken = $('use-token');
      if (useToken) { useToken.disabled = balance < 1; var label = $('use-token-label'); if (label) label.textContent = balance < 1 ? 'Pay with 1 token (you have 0 tokens — get a pack on the Tokens page)' : 'Pay with 1 token instead of a monthly check (you have ' + balance + ' tokens)'; }
      // v4.1: a balance change can re-enable Check at the limit.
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
    function canCheckWithToken() {
      var useTokenEl = $('use-token');
      return !!(useTokenEl && useTokenEl.checked) && getTokenBalance() >= 1;
    }
    function updateUsage(user) {
      var limit = user.monthly_limit, used = user.used_this_month;
      var t = $('usage-text'); if (t) t.textContent = used + ' / ' + limit + ' used this month';
      var r = $('usage-reset'); if (r) r.textContent = 'Resets ' + user.resets_on;
      var rem = $('usage-remaining'); if (rem) rem.textContent = user.remaining_this_month > 0 ? user.remaining_this_month + ' check' + (user.remaining_this_month === 1 ? '' : 's') + ' left this month.' : 'Monthly limit reached — tick "Pay with 1 token" on the Scan page to keep checking, or upgrade your plan, or wait for next month.';
      var fill = $('usage-fill'); if (fill) { fill.style.width = limit > 0 ? Math.round((used / limit) * 100) + '%' : '0%'; fill.className = 'usage-fill' + (used >= limit ? ' full' : used / limit >= 0.8 ? ' near' : ''); }
      // v4.1: at the limit, Check stays enabled when paying with a Token.
      var btn = $('check-button'); if (btn) btn.disabled = used >= limit && !canCheckWithToken();
      var s = $('stat-usage'); if (s) s.textContent = used + ' / ' + limit;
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
      authForm.addEventListener('submit', async function (event) {
        event.preventDefault();
        var email = $('auth-email').value.trim(), password = $('auth-password').value;
        var authError = $('auth-error'), authSubmit = $('auth-submit');
        if (!email || !password) { if (authError) { authError.textContent = 'Enter your email and password.'; authError.hidden = false; } return; }
        if (mode === 'signup' && password.length < 6) { if (authError) { authError.textContent = 'Password must be at least 6 characters.'; authError.hidden = false; } return; }
        if (authSubmit) authSubmit.disabled = true;
        try {
          var data;
          if (mode === 'signup') { var plan = 'free'; var checked = authForm.querySelector('input[name="plan"]:checked'); plan = checked ? checked.value : 'free'; data = await signup(email, password, plan); }
          else { data = await login(email, password); }
          setToken(data.token); getTokenBalance(); renderUser(data.user);
          location.href = 'account.html';
        } catch (e) {
          if (authError) { authError.textContent = e.kind === 'exists' ? 'That email is already registered. Switch to Log in.' : e.kind === 'wrong-password' ? 'Wrong email or password.' : (e.message || 'Could not reach the backend. Is it running?'); authError.hidden = false; }
        } finally { if (authSubmit) authSubmit.disabled = false; }
      });
    }
    document.querySelectorAll('.logout-btn, #logout-button, #nav-logout').forEach(function (b) { b.addEventListener('click', function () { logOut(); location.href = 'index.html'; }); });

    /* Plan buttons (Pricing + Account). */
    document.querySelectorAll('.plan-btn').forEach(function (button) {
      button.addEventListener('click', async function (event) {
        if (event) event.preventDefault(); // plan cards on Home are links; stop the navigation so the plan change can run
        var plan = button.getAttribute('data-plan');
        var token = getToken();
        if (!token) { location.href = 'signup.html?plan=' + plan; return; }
        button.disabled = true;
        try { var data = await changePlan(token, plan); renderUser(data.user); alert('Plan changed to ' + plan + ' (demo switch — no payment was taken).'); }
        catch (e) { alert('Could not change plan: ' + e.message); }
        finally { button.disabled = false; }
      });
    });

    /* Token packs (Tokens page, demo only, no payment). */
    document.querySelectorAll('.token-pack').forEach(function (button) {
      button.addEventListener('click', function () {
        var n = parseInt(button.getAttribute('data-tokens'), 10) || 0;
        var balance = addTokens(n, 'Token pack: +' + n + ' tokens (demo, no payment)');
        renderTokens();
        alert('Added ' + n + ' tokens (demo — no payment was taken). Your balance is now ' + balance + ' tokens.');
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
        if (usageEl) usageEl.textContent = (info.usage ? 'Usage: ' + info.usage.used + ' / ' + info.usage.limit + ' this month (' + info.usage.plan + (info.usage.is_early_bird ? ', Early Bird ×2' : '') + ') · ' + info.usage.remaining + ' left · resets ' + info.usage.resets_on : '') + ((tokenUsed || info.paidWithToken) ? ' · Paid with 1 token.' : '');
        addHistory(url, info); renderHistory(); renderTokens();
      };
      var runCheck = async function (rawInput) {
        var url = normalizeUrl(rawInput);
        if (!url) { showError('Please paste a valid URL, for example <code>https://www.google.com/</code>.'); return; }
        var token = getToken();
        if (!token) { showError('<strong>Log in first.</strong> <a href="login.html">Log in</a> or <a href="signup.html">sign up free</a> to check URLs.'); return; }
        var useTokenEl = $('use-token');
        var useToken = !!(useTokenEl && useTokenEl.checked);
        if (useToken && getTokenBalance() < 1) { showError('You have 0 tokens. Get a token pack on the <a href="tokens.html">Tokens page</a>, or uncheck "Pay with 1 token".'); return; }
        if (loading) loading.hidden = false;
        if (errorBox) errorBox.hidden = true;
        if (checkButton) checkButton.disabled = true;
        try {
          var data = await predictUrl(url, token, useToken);
          if (useToken) spendToken('Scan paid with 1 token: ' + url);
          showResult(data, url, useToken);
          if (data.usage && currentUser) { currentUser.used_this_month = data.usage.used; currentUser.remaining_this_month = data.usage.remaining; updateUsage(currentUser); }
        } catch (e) {
          if (e.kind === 'offline') showError('<strong>Backend offline.</strong> Start Backend v3.1 first, check <code>http://127.0.0.1:8000/health</code> says healthy, and try again. No verdict is shown when the backend is offline.');
          else if (e.kind === 'no-token' || e.kind === 'unauthorized') { logOut('Your session ended — please log in again.'); showError('<strong>Log in again.</strong> Your session ended or your token was not accepted.'); }
          else if (e.kind === 'limit') { showError('<strong>Monthly limit reached.</strong> ' + escapeHtml(e.message) + '<br>Tick "Pay with 1 token" on this page to keep checking with a Token (needs Backend v3.1), or upgrade on the <a href="pricing.html">Pricing page</a>, or wait for next month.'); refreshMe(); }
          else if (e.kind === 'invalid') showError('That URL was rejected by the backend. Check the spelling and try again.');
          else if (e.kind === 'model') showError('<strong>Model not loaded.</strong> The backend is running but has no model file.');
          else showError('Something went wrong talking to the backend (' + escapeHtml(e.message) + '). Is it still running?');
        } finally {
          if (loading) loading.hidden = true;
          if (checkButton && currentUser) checkButton.disabled = currentUser.used_this_month >= currentUser.monthly_limit && !canCheckWithToken();
          else if (checkButton) checkButton.disabled = false;
        }
      };
      form.addEventListener('submit', function (event) { event.preventDefault(); runCheck(input.value); });
      var useTokenBox = $('use-token');
      if (useTokenBox) useTokenBox.addEventListener('change', function () { if (currentUser) updateUsage(currentUser); });
      if (clearButton) clearButton.addEventListener('click', function () { input.value = ''; if (resultBox) resultBox.hidden = true; if (errorBox) errorBox.hidden = true; input.focus(); });
      document.querySelectorAll('.demo-btn').forEach(function (button) { button.addEventListener('click', function () { input.value = button.getAttribute('data-url'); runCheck(button.getAttribute('data-url')); }); });
      var q = new URLSearchParams(location.search);
      if (q.get('url')) { input.value = q.get('url'); runCheck(q.get('url')); }
      if (!getToken() && loginRequired) loginRequired.hidden = false;
    }

    renderTokens(); renderHistory(); checkBackendHealth().then(setStatus); refreshMe();
  });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {
    normalizeUrl: normalizeUrl, verdictFor: verdictFor, verdictInfo: verdictInfo,
    monthlyLimit: monthlyLimit, PLANS: PLANS,
    getTokenBalance: getTokenBalance, setTokenBalance: setTokenBalance,
    addTokens: addTokens, spendToken: spendToken, tokenBalanceAfter: tokenBalanceAfter,
    getTokenHistory: getTokenHistory, getHistory: getHistory, addHistory: addHistory,
    signup: signup, login: login, fetchMe: fetchMe, changePlan: changePlan,
    predictUrl: predictUrl, checkBackendHealth: checkBackendHealth,
    API_BASE_URL: API_BASE_URL, WELCOME_TOKENS: WELCOME_TOKENS
  };
}
