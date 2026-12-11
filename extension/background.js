/* PhishGuard background.js v3.1 — MV3 service worker.
 *
 * v3.1 changes vs v3 (Option C — backend only when unsure):
 *   - Smart scan: local check + site signals first (free). The
 *     backend is called only when PhishGuard.decideBackendNeeded()
 *     says the local result is unsure (Suspicious / borderline /
 *     strong site signal). Clearly Safe and clearly Phishing do not
 *     call the backend, so a Free account's 5 checks are not burned
 *     by auto-scan. Manual Scan always calls the backend when the
 *     user is logged in.
 *   - Login: the token lives in chrome.storage.local (set in
 *     Options). 401 -> token cleared, "log in again", local only,
 *     no retry loop. 429 -> backend calls stop until next month /
 *     plan upgrade, local check still works.
 *   - SITE + URL detection, 300x300 px alert, badge, cache: unchanged.
 */
importScripts('detector.js');

var CACHE_TTL_MS = 10 * 60 * 1000; // 10 minutes per URL
var SITE_SIGNALS_TIMEOUT_MS = 1500;
var alertedThisSession = new Set(); // normalised URLs already alerted about
var BADGE = {
  Safe: { text: 'SAFE', color: '#1f9d63' },
  Suspicious: { text: '!', color: '#d9a400' },
  Phishing: { text: '!', color: '#d92b3a' },
  Unknown: { text: '?', color: '#6b7a90' }
};

chrome.runtime.onInstalled.addListener(function () {
  PhishGuard.getSettings().then(function (settings) {
    chrome.storage.sync.set({
      apiUrl: settings.apiUrl,
      autoScan: settings.autoScan,
      safeThreshold: settings.safeThreshold,
      phishingThreshold: settings.phishingThreshold,
      alarmSound: settings.alarmSound,
      showSafePopup: settings.showSafePopup,
      showSuspiciousPopup: settings.showSuspiciousPopup
    });
  });
});

function isScannableUrl(rawUrl) {
  if (!rawUrl) return false;
  if (rawUrl.indexOf('http://') !== 0 && rawUrl.indexOf('https://') !== 0) return false;
  try {
    var u = new URL(rawUrl);
    var host = u.hostname.toLowerCase();
    if (host === 'localhost' || host === '127.0.0.1' || host === '[::1]') return false;
    if (rawUrl.indexOf(chrome.runtime.getURL('')) === 0) return false;
    return true;
  } catch (e) {
    return false;
  }
}

function cacheKey(rawUrl) { return 'scan:' + rawUrl; }

function getCached(rawUrl) {
  return new Promise(function (resolve) {
    chrome.storage.local.get([cacheKey(rawUrl)], function (items) {
      var entry = items[cacheKey(rawUrl)];
      if (entry && Date.now() - entry.cachedAt < CACHE_TTL_MS) resolve(entry.result);
      else resolve(null);
    });
  });
}

function setCached(rawUrl, result) {
  var obj = {};
  obj[cacheKey(rawUrl)] = { result: result, cachedAt: Date.now() };
  chrome.storage.local.set(obj);
}

function isAllowListed(rawUrl) {
  return new Promise(function (resolve) {
    chrome.storage.local.get(['allowedUrls'], function (items) {
      var list = items.allowedUrls || [];
      resolve(list.indexOf(rawUrl) !== -1);
    });
  });
}

function setBadge(tabId, verdict) {
  var badge = BADGE[verdict] || BADGE.Unknown;
  try {
    chrome.action.setBadgeText({ text: badge.text, tabId: tabId });
    chrome.action.setBadgeBackgroundColor({ color: badge.color, tabId: tabId });
  } catch (e) { /* tab may have closed already */ }
}

function injectContentScript(tabId) {
  return chrome.scripting.executeScript({
    target: { tabId: tabId },
    files: ['content.js']
  }).then(function () { return true; }).catch(function () { return false; });
}

function requestSiteSignals(tabId) {
  return new Promise(function (resolve) {
    var done = false;
    var timer = setTimeout(function () {
      if (!done) { done = true; resolve(null); }
    }, SITE_SIGNALS_TIMEOUT_MS);
    try {
      chrome.tabs.sendMessage(tabId, { type: 'PHISHGUARD_GET_SITE_SIGNALS' }, function (response) {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve(response && response.signals ? response.signals : null);
      });
    } catch (e) {
      if (!done) { done = true; clearTimeout(timer); resolve(null); }
    }
  });
}

function showAlert(tabId, rawUrl, result, settings) {
  if (result.verdict === 'Safe' && !settings.showSafePopup) return Promise.resolve(false);
  if (result.verdict === 'Suspicious' && !settings.showSuspiciousPopup) return Promise.resolve(false);
  if (result.verdict !== 'Safe' && alertedThisSession.has(rawUrl)) return Promise.resolve(false);
  if (result.verdict !== 'Safe') alertedThisSession.add(rawUrl);
  return isAllowListed(rawUrl).then(function (allowed) {
    if (allowed) return false;
    return injectContentScript(tabId).then(function (injected) {
      if (!injected) return false;
      return new Promise(function (resolve) {
        chrome.tabs.sendMessage(tabId, {
          type: 'PHISHGUARD_ALERT',
          verdict: result.verdict,
          probability: result.probability,
          indicators: (result.indicators || []).slice(0, 3),
          soundOn: settings.alarmSound !== false
        }, function () { resolve(true); });
      });
    });
  }).catch(function () { return false; });
}

function scanTab(tabId, rawUrl, opts) {
  if (!isScannableUrl(rawUrl)) {
    setBadge(tabId, 'Unknown');
    return Promise.resolve(null);
  }
  var force = opts && opts.force;
  var manual = opts && opts.manual;
  return getCached(rawUrl).then(function (cached) {
    if (cached && !force) {
      setBadge(tabId, cached.verdict);
      return cached;
    }
    // v3.1: collect site signals FIRST, then run the smart scan
    // (local first, backend only when unsure — or always for a
    // manual Scan when logged in). analyzeUrlWithSite does the
    // deciding, the token handling and the 401/429 handling.
    return injectContentScript(tabId).then(function (injected) {
      if (!injected) return PhishGuard.analyzeUrlWithSite(rawUrl, null, { forceBackend: manual });
      return requestSiteSignals(tabId).then(function (signals) {
        return PhishGuard.analyzeUrlWithSite(rawUrl, signals, { forceBackend: manual });
      });
    }).then(function (result) {
      setCached(rawUrl, result);
      setBadge(tabId, result.verdict);
      return PhishGuard.getSettings().then(function (settings) {
        return showAlert(tabId, rawUrl, result, settings).then(function () { return result; });
      });
    });
  }).catch(function (err) {
    setBadge(tabId, 'Unknown');
    return null;
  });
}

// Auto-scan when a page finishes loading.
chrome.webNavigation.onCompleted.addListener(function (details) {
  if (details.frameId !== 0) return;
  PhishGuard.getSettings().then(function (settings) {
    if (!settings.autoScan) return;
    scanTab(details.tabId, details.url);
  });
});

// Popup / warning / options / content script talk to the worker here.
chrome.runtime.onMessage.addListener(function (message, sender, sendResponse) {
  if (!message || !message.type) return false;

  if (message.type === 'SCAN_URL') {
    // Force a fresh scan (clears the cache + the alerted flag for it).
    // Manual Scan always calls the backend when logged in.
    chrome.storage.local.remove([cacheKey(message.url)], function () {
      alertedThisSession.delete(message.url);
      scanTab(message.tabId || (sender.tab && sender.tab.id), message.url, { force: true, manual: true })
        .then(function (result) { sendResponse({ ok: true, result: result }); });
    });
    return true;
  }

  if (message.type === 'GET_AUTH') {
    PhishGuard.getAuth().then(function (auth) {
      sendResponse({ ok: true, auth: { email: auth.user && auth.user.email, user: auth.user, hasToken: !!auth.token } });
    });
    return true;
  }

  if (message.type === 'GET_CACHED') {
    getCached(message.url).then(function (result) {
      sendResponse({ ok: true, result: result });
    });
    return true;
  }

  if (message.type === 'ALLOW_URL') {
    chrome.storage.local.get(['allowedUrls'], function (items) {
      var list = items.allowedUrls || [];
      if (list.indexOf(message.url) === -1) list.push(message.url);
      chrome.storage.local.set({ allowedUrls: list }, function () {
        alertedThisSession.delete(message.url);
        sendResponse({ ok: true });
      });
    });
    return true;
  }

  if (message.type === 'CLEAR_CACHE') {
    chrome.storage.local.clear(function () { sendResponse({ ok: true }); });
    return true;
  }

  return false;
});
