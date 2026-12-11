/* PhishGuard popup.js v3 — 3-tier verdict + offline fallback + site check.
 * Manual Scan now goes through the background worker (SCAN_URL) so the
 * v3 SITE check runs as well as the URL check. The popup still shows
 * the cached auto-scan result immediately on open.
 */
(function () {
  'use strict';

  var urlEl = document.getElementById('url');
  var protocolEl = document.getElementById('protocol');
  var scanButton = document.getElementById('scanButton');
  var resultEl = document.getElementById('result');
  var predictionEl = document.getElementById('prediction');
  var probabilityEl = document.getElementById('probability');
  var progressBar = document.getElementById('progressBar');
  var statusIcon = document.getElementById('result-icon');
  var statusDescription = document.getElementById('statusDescription');
  var riskBadge = document.getElementById('riskBadge');
  var indicatorsEl = document.getElementById('indicators');
  var scanTimeEl = document.getElementById('scanTime');
  var decisionSourceEl = document.getElementById('decisionSource');
  var errorEl = document.getElementById('error');
  var offlineNoteEl = document.getElementById('offlineNote');
  var apiStatusEl = document.getElementById('apiStatus');
  var apiDot = document.getElementById('apiDot');
  var accountTextEl = document.getElementById('accountText');
  var accountLinkEl = document.getElementById('accountLink');

  function refreshAccount() {
    if (!accountTextEl) return;
    PhishGuard.getAuth().then(function (auth) {
      if (!auth.token || !auth.user) {
        accountTextEl.textContent = 'Not logged in — local check only. Log in in Settings to use the ML model.';
        accountLinkEl.textContent = 'Log in';
        return;
      }
      accountTextEl.textContent = 'Logged in as ' + (auth.user.email || '') + ' — loading usage…';
      accountLinkEl.textContent = 'Settings';
      PhishGuard.fetchMe().then(function (user) {
        var used = user.used_this_month, limit = user.monthly_limit;
        accountTextEl.textContent = (user.email || '') + ' · ' + (user.plan || 'free') +
          (user.is_early_bird ? ' (Early Bird)' : '') +
          ' · ' + used + '/' + limit + ' used this month';
      }).catch(function () {
        accountTextEl.textContent = 'Logged in as ' + (auth.user.email || '') + ' — could not load usage.';
      });
    });
  }
  if (accountLinkEl) {
    accountLinkEl.addEventListener('click', function (event) {
      event.preventDefault();
      chrome.runtime.openOptionsPage();
    });
  }

  var currentUrl = '';
  var currentTabId = null;

  var VERDICT_UI = {
    Safe: {
      title: 'Looks Safe', icon: '✓',
      description: 'No strong phishing signals were found for this URL. It still pays to check the address before signing in.',
      badge: 'SAFE', badgeClass: 'safe'
    },
    Suspicious: {
      title: 'Suspicious — Check Carefully', icon: '!',
      description: 'This URL has several warning signs. Do not enter passwords or payment details unless you are sure it is the real site.',
      badge: 'SUSPICIOUS', badgeClass: 'suspicious'
    },
    Phishing: {
      title: 'Phishing Detected', icon: '!',
      description: 'This URL looks like a phishing site. Do not enter personal information here.',
      badge: 'PHISHING', badgeClass: 'phishing'
    }
  };

  function setApiStatus(connected, source) {
    if (connected) {
      apiStatusEl.textContent = 'CONNECTED';
      apiDot.style.background = '#37d69a';
      apiDot.style.boxShadow = '0 0 9px #37d69a';
    } else if (source === 'local') {
      apiStatusEl.textContent = 'OFFLINE — LOCAL CHECK';
      apiDot.style.background = '#d9a400';
      apiDot.style.boxShadow = '0 0 9px #d9a400';
    } else {
      apiStatusEl.textContent = 'CHECKING…';
      apiDot.style.background = '#6b7a90';
      apiDot.style.boxShadow = 'none';
    }
  }

  function renderResult(result) {
    var ui = VERDICT_UI[result.verdict] || VERDICT_UI.Safe;
    var probability = Math.max(0, Math.min(100, Math.round(result.probability * 100)));

    predictionEl.textContent = ui.title;
    statusIcon.textContent = ui.icon;
    statusDescription.textContent = ui.description;
    probabilityEl.textContent = probability + '%';
    progressBar.style.width = probability + '%';
    progressBar.style.background =
      result.verdict === 'Phishing' ? '#ef5968' :
      result.verdict === 'Suspicious' ? '#d9a400' : '#37d69a';
    riskBadge.textContent = ui.badge;

    resultEl.className = 'result ' + result.verdict.toLowerCase();
    statusIcon.className = 'result-icon ' + result.verdict.toLowerCase();

    indicatorsEl.replaceChildren();
    var indicators = Array.isArray(result.indicators) ? result.indicators : [];
    if (!indicators.length) indicators = ['No indicators were returned.'];
    indicators.forEach(function (text) {
      var item = document.createElement('li');
      item.textContent = text;
      indicatorsEl.appendChild(item);
    });

    decisionSourceEl.textContent =
      'Source: ' + (result.decision_source || result.source || 'unknown') +
      ' · ' + (result.model_version || '') +
      (result.usage ? ' · Usage: ' + result.usage.used + '/' + result.usage.limit + ' this month' : '');
    scanTimeEl.textContent = result.scannedAt
      ? new Date(result.scannedAt).toLocaleTimeString()
      : new Date().toLocaleTimeString();

    if (result.loginNeeded) {
      offlineNoteEl.textContent =
        'Not logged in (or your login expired) — this is the local check only. ' +
        'Log in in Settings to use the ML model.';
      offlineNoteEl.classList.remove('hidden');
      setApiStatus(false, 'local');
    } else if (result.limitReached) {
      offlineNoteEl.textContent =
        'Monthly limit reached — upgrade to continue. This is the local check only; ' +
        'the backend was not called.';
      offlineNoteEl.classList.remove('hidden');
      setApiStatus(false, 'local');
    } else if (result.source === 'local' || result.backendAvailable === false) {
      offlineNoteEl.textContent =
        'Backend was not called for this page — this result is from the built-in local check, not the ML model. ' +
        'The backend is only used when the local check is unsure, or when you click Scan while logged in.';
      offlineNoteEl.classList.remove('hidden');
      setApiStatus(false, 'local');
    } else if (result.source === 'trusted') {
      offlineNoteEl.textContent = '';
      offlineNoteEl.classList.add('hidden');
      setApiStatus(true);
    } else {
      offlineNoteEl.textContent = '';
      offlineNoteEl.classList.add('hidden');
      setApiStatus(true);
    }

    resultEl.classList.remove('hidden');
  }

  function loadCurrentTab() {
    return chrome.tabs.query({ active: true, currentWindow: true }).then(function (tabs) {
      var tab = tabs && tabs[0];
      currentTabId = tab ? tab.id : null;
      currentUrl = tab ? (tab.url || '') : '';
      urlEl.textContent = currentUrl || 'No website URL available';

      var supported = currentUrl.indexOf('http://') === 0 || currentUrl.indexOf('https://') === 0;
      scanButton.disabled = !supported;
      if (supported) {
        protocolEl.textContent = currentUrl.indexOf('https://') === 0 ? 'HTTPS' : 'HTTP';
      } else {
        protocolEl.textContent = 'UNSUPPORTED';
        errorEl.textContent = 'Chrome internal pages cannot be scanned.';
      }

      // Show the background worker's cached auto-scan result immediately.
      if (supported) {
        chrome.runtime.sendMessage({ type: 'GET_CACHED', url: currentUrl }, function (response) {
          if (response && response.result) renderResult(response.result);
        });
      }
    });
  }

  function runScan() {
    if (!currentUrl) return;
    resultEl.classList.add('hidden');
    errorEl.textContent = '';
    offlineNoteEl.textContent = '';
    offlineNoteEl.classList.add('hidden');
    scanButton.disabled = true;
    scanButton.innerHTML = '<span>◌</span><span>Analyzing website…</span>';
    setApiStatus(null);

    // v3: scan through the background worker so the SITE check runs too
    // (URL score + page-content signals). Falls back to a URL-only scan
    // if the worker does not answer.
    function renderDone(result) {
      if (result) renderResult(result);
    }
    chrome.runtime.sendMessage(
      { type: 'SCAN_URL', url: currentUrl, tabId: currentTabId },
      function (response) {
        if (response && response.result) {
          renderDone(response.result);
          if (response.result.loginNeeded) {
            errorEl.textContent = 'Manual Scan needs a login to use the ML model. Log in in Settings — otherwise this is the local check only.';
          } else if (response.result.limitReached) {
            errorEl.textContent = 'Monthly limit reached — upgrade to continue. This scan used the local check only and did not count.';
          }
          refreshAccount();
          finishScan();
        } else {
          // Worker did not answer: manual scan directly (backend
          // always called when logged in).
          PhishGuard.analyzeUrl(currentUrl, { forceBackend: true }).then(function (r) {
            renderDone(r);
            if (r.loginNeeded) errorEl.textContent = 'Manual Scan needs a login to use the ML model. Log in in Settings.';
            if (r.limitReached) errorEl.textContent = 'Monthly limit reached — upgrade to continue.';
            refreshAccount();
          }).catch(function (err) {
            errorEl.textContent = 'Scan failed: ' + (err && err.message ? err.message : err);
          }).finally(finishScan);
        }
      }
    );
    function finishScan() {
      scanButton.disabled = false;
      scanButton.innerHTML = '<span>⌕</span><span>Scan Again</span><span class="button-arrow">→</span>';
    }
  }

  scanButton.addEventListener('click', runScan);

  document.getElementById('optionsLink').addEventListener('click', function (event) {
    event.preventDefault();
    chrome.runtime.openOptionsPage();
  });

  loadCurrentTab();
  refreshAccount();
})();
