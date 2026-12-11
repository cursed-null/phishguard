/* PhishGuard warning.js — LEGACY full-page Phishing warning (v2 flow).
 * v3 keeps this file for backwards compat, but the background worker no
 * longer redirects here: it shows the small 300x300 px alert popup
 * instead (see content.js). This page still works if opened directly.
 */
(function () {
  'use strict';

  var params = new URLSearchParams(window.location.search);
  var targetUrl = params.get('url') || '';
  var scoreParam = params.get('score');

  var urlEl = document.getElementById('url');
  var scoreEl = document.getElementById('score');
  var indicatorsEl = document.getElementById('indicators');
  var sourceEl = document.getElementById('source');

  urlEl.textContent = targetUrl || 'Unknown address';

  function render(result) {
    var pct = Math.round((result.probability || 0) * 100);
    scoreEl.textContent = pct + '%';
    indicatorsEl.replaceChildren();
    var indicators = result.indicators && result.indicators.length
      ? result.indicators
      : ['Flagged by PhishGuard as a likely phishing site.'];
    indicators.forEach(function (text) {
      var li = document.createElement('li');
      li.textContent = text;
      indicatorsEl.appendChild(li);
    });
    sourceEl.textContent = 'Checked by: ' +
      (result.decision_source || result.source || 'PhishGuard') +
      (result.model_version ? ' · ' + result.model_version : '');
  }

  // Prefer the cached auto-scan result; fall back to a local check.
  if (targetUrl) {
    chrome.storage.local.get(['scan:' + targetUrl], function (items) {
      var entry = items['scan:' + targetUrl];
      if (entry && entry.result) {
        render(entry.result);
      } else if (scoreParam !== null) {
        render({
          probability: Number(scoreParam) / 100,
          indicators: ['Flagged by PhishGuard as a likely phishing site.'],
          decision_source: 'background auto-scan'
        });
      } else {
        var local = PhishGuard.localHeuristic(targetUrl);
        render({
          probability: local.probability,
          indicators: local.indicators,
          decision_source: 'local_heuristic',
          model_version: 'local heuristic v2 (offline fallback)'
        });
      }
    });
  }

  document.getElementById('goBack').addEventListener('click', function () {
    // history.back() works when the user navigated here from the site.
    // If there is no history (e.g. the tab was opened on the warning),
    // fall back to a known-safe page instead of a dead end.
    if (window.history.length > 1) {
      window.history.back();
      // Safety net: if back() does nothing within a second, go to Google.
      setTimeout(function () {
        if (!document.hidden) window.location.href = 'https://www.google.com/';
      }, 1000);
    } else {
      window.location.href = 'https://www.google.com/';
    }
  });

  document.getElementById('proceed').addEventListener('click', function () {
    if (!targetUrl) return;
    chrome.runtime.sendMessage({ type: 'ALLOW_URL', url: targetUrl }, function () {
      window.location.href = targetUrl;
    });
  });
})();
