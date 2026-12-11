/* PhishGuard options.js v3.1 — Settings page + Backend v3 login.
 * Editable API URL, auto-scan toggle, verdict thresholds, trusted
 * domains list, Test connection, and v3.1 login/signup (same account
 * as the website). Only the token is stored, never the password.
 */
(function () {
  'use strict';

  var apiUrlEl = document.getElementById('apiUrl');
  var autoScanEl = document.getElementById('autoScan');
  var alarmSoundEl = document.getElementById('alarmSound');
  var showSafePopupEl = document.getElementById('showSafePopup');
  var showSuspiciousPopupEl = document.getElementById('showSuspiciousPopup');
  var safeEl = document.getElementById('safeThreshold');
  var phishingEl = document.getElementById('phishingThreshold');
  var statusEl = document.getElementById('status');
  var testResultEl = document.getElementById('testResult');
  var trustedListEl = document.getElementById('trustedList');

  function showStatus(message, ok) {
    statusEl.textContent = message;
    statusEl.className = ok ? 'ok' : 'bad';
  }

  /* ------------------------- v3.1 ACCOUNT ------------------------- */
  var loginEmailEl = document.getElementById('loginEmail');
  var loginPasswordEl = document.getElementById('loginPassword');
  var signupPlanEl = document.getElementById('signupPlan');
  var accountInfoEl = document.getElementById('accountInfo');
  var loginFormEl = document.getElementById('loginForm');
  var logoutBtn = document.getElementById('logoutBtn');
  var authResultEl = document.getElementById('authResult');

  function showAuth(message, ok) {
    authResultEl.textContent = message;
    authResultEl.className = ok ? 'ok' : 'bad';
  }

  function renderAccount(user) {
    if (!user) {
      accountInfoEl.textContent = 'Not logged in — backend checks are off, local check only.';
      loginFormEl.hidden = false;
      logoutBtn.hidden = true;
      return;
    }
    accountInfoEl.innerHTML = '';
    var lines = [
      ['Logged in as', user.email || ''],
      ['Plan', (user.plan || 'free') + (user.is_early_bird ? ' — Early Bird (double limit)' : '')],
      ['Usage this month', (user.used_this_month || 0) + ' / ' + (user.monthly_limit || 0) +
        '  (remaining: ' + (user.remaining_this_month != null ? user.remaining_this_month : '?') + ')'],
      ['Usage resets on', user.resets_on || '']
    ];
    lines.forEach(function (pair) {
      var div = document.createElement('div');
      var b = document.createElement('b');
      b.textContent = pair[0] + ': ';
      div.appendChild(b);
      div.appendChild(document.createTextNode(pair[1]));
      accountInfoEl.appendChild(div);
    });
    if (user.is_early_bird) {
      var badge = document.createElement('span');
      badge.className = 'badge-early';
      badge.textContent = 'EARLY BIRD — double limit';
      accountInfoEl.appendChild(badge);
    }
    loginFormEl.hidden = true;
    logoutBtn.hidden = false;
  }

  function refreshAccount() {
    PhishGuard.getAuth().then(function (auth) {
      if (!auth.token || !auth.user) { renderAccount(null); return; }
      PhishGuard.fetchMe().then(function (user) {
        renderAccount(user);
      }).catch(function (err) {
        if (err && err.status === 401) {
          renderAccount(null);
          showAuth('Your login has expired — please log in again.', false);
        } else {
          renderAccount(auth.user);
          showAuth('Logged in, but could not load usage: ' + (err && err.message || err), false);
        }
      });
    });
  }

  function doAuth(mode) {
    var email = loginEmailEl.value.trim();
    var password = loginPasswordEl.value;
    if (!email || !password) { showAuth('Enter your email and password.', false); return; }
    showAuth(mode === 'signup' ? 'Signing up…' : 'Logging in…', true);
    PhishGuard.login(email, password, mode, signupPlanEl.value).then(function (result) {
      loginPasswordEl.value = '';
      showAuth(mode === 'signup' ? 'Signed up — welcome! Token saved for 7 days.' : 'Logged in — token saved for 7 days.', true);
      refreshAccount();
    }).catch(function (err) {
      showAuth('Could not ' + (mode === 'signup' ? 'sign up' : 'log in') + ': ' +
        (err && err.detail || err.message || err) +
        (err && err.status === 409 ? ' Log in instead.' : ''), false);
    });
  }

  document.getElementById('loginBtn').addEventListener('click', function () { doAuth('login'); });
  document.getElementById('signupBtn').addEventListener('click', function () { doAuth('signup'); });
  document.getElementById('refreshMeBtn').addEventListener('click', function () { refreshAccount(); showAuth('Usage refreshed.', true); });
  logoutBtn.addEventListener('click', function () {
    PhishGuard.clearAuth().then(function () {
      renderAccount(null);
      showAuth('Logged out. Backend checks are off until you log in again.', true);
    });
  });

  function load() {
    PhishGuard.getSettings().then(function (settings) {
      apiUrlEl.value = settings.apiUrl;
      autoScanEl.checked = settings.autoScan;
      alarmSoundEl.checked = settings.alarmSound !== false;
      showSafePopupEl.checked = settings.showSafePopup !== false;
      showSuspiciousPopupEl.checked = settings.showSuspiciousPopup !== false;
      safeEl.value = settings.safeThreshold;
      phishingEl.value = settings.phishingThreshold;
    });
    trustedListEl.replaceChildren();
    PhishGuard.TRUSTED_DOMAINS.forEach(function (domain) {
      var li = document.createElement('li');
      li.textContent = domain;
      trustedListEl.appendChild(li);
    });
  }

  document.getElementById('saveBtn').addEventListener('click', function () {
    var apiUrl = apiUrlEl.value.trim() || PhishGuard.DEFAULT_API_URL;
    var safe = parseFloat(safeEl.value);
    var phishing = parseFloat(phishingEl.value);
    if (!apiUrl.match(/^https?:\/\//)) {
      showStatus('API URL must start with http:// or https://', false);
      return;
    }
    if (isNaN(safe) || isNaN(phishing) || safe < 0 || phishing > 1 || safe >= phishing) {
      showStatus('Thresholds must be numbers between 0 and 1, with Safe below Phishing.', false);
      return;
    }
    chrome.storage.sync.set({
      apiUrl: apiUrl,
      autoScan: autoScanEl.checked,
      alarmSound: alarmSoundEl.checked,
      showSafePopup: showSafePopupEl.checked,
      showSuspiciousPopup: showSuspiciousPopupEl.checked,
      safeThreshold: safe,
      phishingThreshold: phishing
    }, function () {
      showStatus('Settings saved.', true);
    });
  });

  document.getElementById('testBtn').addEventListener('click', function () {
    var apiUrl = apiUrlEl.value.trim() || PhishGuard.DEFAULT_API_URL;
    testResultEl.textContent = 'Testing…';
    testResultEl.className = '';
    PhishGuard.getAuth().then(function (auth) {
      return PhishGuard.testBackend(apiUrl, auth.token || null);
    }).then(function (result) {
      if (result.ok) {
        testResultEl.textContent = 'Connected — the backend answered a test scan (logged in).';
        testResultEl.className = 'ok';
      } else if (result.status === 401) {
        testResultEl.textContent = 'Backend answered 401 — log in first in the Account section above. Without a login, Backend v3 will not answer /predict.';
        testResultEl.className = 'bad';
      } else if (result.status === 429) {
        testResultEl.textContent = 'Backend answered 429 — monthly limit reached. Upgrade your plan or wait until next month.';
        testResultEl.className = 'bad';
      } else {
        testResultEl.textContent = 'Offline — could not reach the backend (' + result.error + '). ' +
          'The extension will still work using its local check.';
        testResultEl.className = 'bad';
      }
    });
  });

  document.getElementById('clearCacheBtn').addEventListener('click', function () {
    chrome.runtime.sendMessage({ type: 'CLEAR_CACHE' }, function () {
      showStatus('Scan cache cleared.', true);
    });
  });

  load();
  refreshAccount();
})();
