/* PhishGuard content.js v3 — TWO jobs, both inside the page itself.
 *
 * v3 — the user's new idea:
 *   1. SITE detection. collectSiteSignals() inspects the loaded page
 *      (forms, password boxes, brand words in the title/text, where
 *      forms send data, favicon host) and sends back ONLY a small
 *      signals object — booleans, counts and brand names. It never
 *      sends page HTML, form contents, or any password to the backend
 *      or to any server. The background worker combines these signals
 *      with the URL score (see detector.js combineUrlAndSite).
 *   2. SMALL ALERT POPUP. showAlert() draws a centred 300 x 300 px
 *      box (about 3 x 3 inch at 96 dpi = 288 px, rounded to 300 px) on
 *      a dimmed backdrop. It is NOT full screen — the page behind it
 *      stays visible and the user can close it.
 *        Phishing:    RED, white text, loud alarm (3 beeps, Web Audio)
 *        Suspicious:  YELLOW, black text, one soft short beep only
 *        Safe:        GREEN, no alarm, no sound, auto-closes in ~4 s
 *
 * Sound uses the Web Audio API (oscillator beeps) — no audio file is
 * needed. Chrome may block audio until the user has clicked / typed
 * on the page once (autoplay policy); if it is blocked, the popup
 * still shows and a "Sound blocked — click anywhere to hear it" note
 * appears. The Stop Sound button always works.
 */
(function () {
  'use strict';

  var BRANDS = [
    { name: 'google', domain: 'google.com' },
    { name: 'paypal', domain: 'paypal.com' },
    { name: 'microsoft', domain: 'microsoft.com' },
    { name: 'apple', domain: 'apple.com' },
    { name: 'amazon', domain: 'amazon.com' },
    { name: 'facebook', domain: 'facebook.com' },
    { name: 'instagram', domain: 'instagram.com' },
    { name: 'netflix', domain: 'netflix.com' },
    { name: 'youtube', domain: 'youtube.com' },
    { name: 'wikipedia', domain: 'wikipedia.org' },
    { name: 'whatsapp', domain: 'whatsapp.com' },
    { name: 'linkedin', domain: 'linkedin.com' },
    { name: 'chase', domain: 'chase.com' }
  ];

  function registrable(host) {
    var h = String(host || '').toLowerCase().replace(/^www\./, '');
    var parts = h.split('.').filter(Boolean);
    if (parts.length <= 2) return h;
    return parts.slice(-2).join('.');
  }

  /* ------------------------- 1. SITE SIGNALS ------------------------ */
  function collectSiteSignals() {
    var pageHost = (window.location.hostname || '').toLowerCase();
    var pageReg = registrable(pageHost);
    var signals = {
      hasPasswordInput: false,
      hasLoginForm: false,
      formActionMismatch: false,
      brandMismatch: false,
      brandMentioned: null,
      brandDomain: null,
      hiddenCredentialInputs: false,
      manyExternalLinks: false,
      faviconMismatch: false,
      formCount: 0,
      externalLinkCount: 0
    };

    try {
      var passwordInputs = document.querySelectorAll('input[type="password"]');
      signals.hasPasswordInput = passwordInputs.length > 0;

      var forms = Array.prototype.slice.call(document.forms || []);
      signals.formCount = forms.length;
      var loginForm = false;
      var actionMismatch = false;
      var hiddenCred = false;
      forms.forEach(function (form) {
        var hasPass = form.querySelector('input[type="password"]') !== null;
        var hasUser = form.querySelector('input[type="text"], input[type="email"], input[name*="user"], input[name*="login"]') !== null;
        if (hasPass || (hasUser && form.querySelector('input[type="submit"], button[type="submit"], button'))) loginForm = true;
        // Hidden credential fields: password box inside a hidden form/element.
        form.querySelectorAll('input[type="password"]').forEach(function (inp) {
          var style = window.getComputedStyle ? window.getComputedStyle(inp) : null;
          if (inp.type === 'hidden' || (style && (style.display === 'none' || style.visibility === 'hidden'))) hiddenCred = true;
        });
        // Where does the form send data?
        var action = form.getAttribute('action');
        if (action) {
          try {
            var actionHost = new URL(action, window.location.href).hostname.toLowerCase();
            if (actionHost && registrable(actionHost) !== pageReg) actionMismatch = true;
          } catch (e) { /* relative / javascript: action — ignore */ }
        }
      });
      signals.hasLoginForm = loginForm;
      signals.formActionMismatch = actionMismatch;
      signals.hiddenCredentialInputs = hiddenCred;

      // External links: most links/forms pointing elsewhere.
      var links = document.querySelectorAll('a[href]');
      var external = 0, total = 0;
      links.forEach(function (a) {
        try {
          var href = a.getAttribute('href') || '';
          if (!href || href.charAt(0) === '#') return;
          total++;
          var h = new URL(href, window.location.href).hostname.toLowerCase();
          if (h && registrable(h) !== pageReg) external++;
        } catch (e) { /* ignore */ }
      });
      signals.externalLinkCount = external;
      signals.manyExternalLinks = total >= 5 && external / Math.max(1, total) > 0.6;

      // Brand check: does the page SAY it is a brand it is NOT?
      var haystack = ((document.title || '') + ' ' +
        (document.body ? document.body.innerText.slice(0, 4000) : '')).toLowerCase();
      var logoAlt = '';
      document.querySelectorAll('img[alt]').forEach(function (img) {
        logoAlt += ' ' + (img.getAttribute('alt') || '');
      });
      haystack += ' ' + logoAlt.toLowerCase();
      for (var i = 0; i < BRANDS.length; i++) {
        var b = BRANDS[i];
        if (pageReg === b.domain) continue; // the real brand's own page
        if (haystack.indexOf(b.name) !== -1) {
          signals.brandMismatch = true;
          signals.brandMentioned = b.name;
          signals.brandDomain = b.domain;
          break;
        }
      }

      // Favicon host differs from the page host?
      var icon = document.querySelector('link[rel~="icon"]');
      if (icon && icon.getAttribute('href')) {
        try {
          var favHost = new URL(icon.getAttribute('href'), window.location.href).hostname.toLowerCase();
          if (favHost && registrable(favHost) !== pageReg) signals.faviconMismatch = true;
        } catch (e) { /* ignore */ }
      }
    } catch (e) {
      // A page that blocks DOM access must not break the scan — return
      // whatever was collected so far (URL score still applies).
    }
    return signals;
  }

  /* --------------------------- 2. SOUND ----------------------------- */
  var audioCtx = null;
  var soundStopped = false;

  function beep(freq, durationSec, gainValue, delaySec) {
    return new Promise(function (resolve) {
      try {
        if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        if (audioCtx.state === 'suspended') {
          audioCtx.resume().catch(function () {});
        }
        var osc = audioCtx.createOscillator();
        var gain = audioCtx.createGain();
        osc.type = 'square';
        osc.frequency.value = freq;
        var t = audioCtx.currentTime + (delaySec || 0);
        gain.gain.setValueAtTime(gainValue, t);
        gain.gain.exponentialRampToValueAtTime(0.001, t + durationSec);
        osc.connect(gain);
        gain.connect(audioCtx.destination);
        osc.start(t);
        osc.stop(t + durationSec + 0.05);
        setTimeout(resolve, (delaySec + durationSec) * 1000 + 60);
      } catch (e) {
        resolve(); // sound must never break the popup
      }
    });
  }

  // Phishing: 3 loud beeps. Suspicious: 1 soft short beep. Safe: silent.
  function playAlarm(verdict, soundOn) {
    soundStopped = false;
    if (!soundOn) return Promise.resolve('off');
    if (verdict === 'Safe') return Promise.resolve('none');
    if (verdict === 'Suspicious') return beep(660, 0.18, 0.08, 0);
    // Phishing alarm: three loud 880 Hz beeps.
    var chain = Promise.resolve();
    [0, 0.45, 0.9].forEach(function (delay) {
      chain = chain.then(function () {
        if (soundStopped) return;
        return beep(880, 0.28, 0.22, 0);
      });
      chain = chain.then(function () {
        return new Promise(function (r) { setTimeout(r, delay === 0.9 ? 0 : 170); });
      });
    });
    return chain.then(function () { return 'played'; }).catch(function () { return 'blocked'; });
  }

  function stopSound() {
    soundStopped = true;
    try {
      if (audioCtx) audioCtx.close().catch(function () {});
    } catch (e) { /* ignore */ }
    audioCtx = null;
  }

  /* ------------------------ 3. ALERT POPUP -------------------------- */
  // 300 x 300 px — about 3 x 3 inch at 96 dpi (288 px), rounded up so
  // text stays readable. Centred overlay, page dimmed behind it.
  function showAlert(payload) {
    if (document.getElementById('phishguard-alert-backdrop')) return;
    var verdict = payload.verdict || 'Suspicious';
    var pct = Math.round((payload.probability || 0) * 100);
    var reasons = (payload.indicators || []).slice(0, 3);

    var isPhishing = verdict === 'Phishing';
    var isSafe = verdict === 'Safe';

    // v3.2 Spatial Depth: the alert is now a LIGHT 3D card, matching
    // Website v6 — white face, dark text, the verdict colour only as
    // a top edge, icon circle and buttons. Still unmistakable: red
    // Phishing / yellow Suspicious / green Safe, same sounds.
    var colours = isPhishing
      ? { bg: '#ffffff', fg: '#0f172a', sub: '#64748b', accent: '#dc2626', accentDark: '#991b1b', accentBg: '#fee2e2', btn: '#dc2626', btnFg: '#ffffff' }
      : isSafe
        ? { bg: '#ffffff', fg: '#0f172a', sub: '#64748b', accent: '#059669', accentDark: '#047857', accentBg: '#d1fae5', btn: '#059669', btnFg: '#ffffff' }
        : { bg: '#ffffff', fg: '#0f172a', sub: '#64748b', accent: '#d97706', accentDark: '#b45309', accentBg: '#fef3c7', btn: '#d97706', btnFg: '#ffffff' };

    var backdrop = document.createElement('div');
    backdrop.id = 'phishguard-alert-backdrop';
    backdrop.style.cssText = [
      'position: fixed', 'inset: 0', 'z-index: 2147483647',
      'background: rgba(0,0,0,0.55)', 'display: flex',
      'align-items: center', 'justify-content: center',
      'font-family: Arial, sans-serif'
    ].join(';');

    var box = document.createElement('div');
    box.id = 'phishguard-alert';
    box.setAttribute('role', 'alertdialog');
    box.style.cssText = [
      'width: 300px', 'height: 300px', 'box-sizing: border-box',
      'background: ' + colours.bg, 'color: ' + colours.fg,
      'border: 1px solid #e2e8f0', 'border-top: 6px solid ' + colours.accent,
      'border-radius: 20px', 'padding: 18px', 'text-align: center',
      'box-shadow: 0 1px 2px rgba(15,23,42,0.06), 0 4px 12px rgba(15,23,42,0.08), 0 12px 32px rgba(15,23,42,0.12), 0 24px 48px rgba(15,23,42,0.14)',
      'transform-style: preserve-3d', 'transition: transform .2s ease',
      'display: flex', 'flex-direction: column', 'overflow: hidden'
    ].join(';');

    var title = isPhishing ? 'PHISHING SITE' : isSafe ? 'SAFE SITE' : 'SUSPICIOUS SITE';
    var icon = isPhishing ? '⚠' : isSafe ? '✓' : '!';
    var headline = isPhishing
      ? 'Do not enter passwords here.'
      : isSafe
        ? 'No strong phishing signals found.'
        : 'Check carefully before signing in.';
    var soundNote = isPhishing
      ? 'Alarm is sounding. Use Stop Sound to silence it.'
      : isSafe ? 'No alarm — this site looks safe.' : 'One soft beep only — no loud alarm.';

    box.innerHTML =
      '<div style="width: 52px; height: 52px; margin: 0 auto; display: flex; align-items: center; justify-content: center; font-size: 28px; line-height: 1; border-radius: 50%; background: ' + colours.accentBg + '; color: ' + colours.accent + '; box-shadow: 0 2px 0 ' + colours.accent + ', 0 6px 14px rgba(15,23,42,0.15);">' + icon + '</div>' +
      '<div style="font-size: 21px; font-weight: 800; margin-top: 6px; color: ' + colours.accent + ';">' + title + '</div>' +
      '<div style="font-size: 26px; font-weight: 800; margin-top: 2px;">' + pct + '%</div>' +
      '<div style="font-size: 12px; color: ' + colours.sub + '; margin-top: 2px;">phishing probability</div>' +
      '<div style="font-size: 13px; margin-top: 8px; line-height: 1.4;">' + headline + '</div>' +
      '<div style="font-size: 11px; text-align: left; margin-top: 8px; line-height: 1.4; overflow: hidden;">' +
        reasons.map(function (r) { return '• ' + escapeHtml(String(r)); }).join('<br>') +
      '</div>' +
      '<div style="font-size: 11px; color: ' + colours.sub + '; margin-top: auto;">' + soundNote + '</div>';

    function escapeHtml(s) {
      return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    var btnRow = document.createElement('div');
    btnRow.style.cssText = 'display: flex; gap: 8px; margin-top: 10px; justify-content: center; flex-wrap: wrap;';

    function makeBtn(label, primary, onClick) {
      var b = document.createElement('button');
      b.textContent = label;
      b.style.cssText = [
        'padding: 8px 12px', 'border-radius: 8px', 'font-size: 12px',
        'font-weight: 700', 'cursor: pointer', 'border: 1px solid ' + colours.fg,
        primary ? ('background: ' + colours.btn + '; color: ' + colours.btnFg + '; border-color: ' + colours.accentDark + '; box-shadow: 0 3px 0 ' + colours.accentDark + ', 0 6px 14px rgba(15,23,42,0.18)')
                : ('background: #ffffff; color: ' + colours.fg + '; box-shadow: 0 2px 0 #cbd5e1')
      ].join(';');
      b.addEventListener('click', onClick);
      return b;
    }

    function closeAlert() {
      stopSound();
      if (backdrop.parentNode) backdrop.parentNode.removeChild(backdrop);
      clearTimeout(autoTimer);
    }

    btnRow.appendChild(makeBtn('Go back to safety', true, function () {
      closeAlert();
      if (window.history.length > 1) window.history.back();
      else window.location.href = 'https://www.google.com/';
    }));
    if (isPhishing) {
      btnRow.appendChild(makeBtn('Proceed anyway', false, function () {
        try {
          chrome.runtime.sendMessage({ type: 'ALLOW_URL', url: window.location.href });
        } catch (e) { /* ignore */ }
        closeAlert();
      }));
      btnRow.appendChild(makeBtn('Stop Sound', false, function () { stopSound(); }));
    }
    btnRow.appendChild(makeBtn('Close ✕', false, closeAlert));
    box.appendChild(btnRow);

    var closeX = document.createElement('button');
    closeX.textContent = '✕';
    closeX.setAttribute('aria-label', 'Close');
    closeX.style.cssText = 'position: absolute; top: 8px; right: 10px; background: transparent; border: none; color: ' + colours.fg + '; font-size: 16px; cursor: pointer;';
    box.style.position = 'relative';
    closeX.addEventListener('click', closeAlert);
    box.appendChild(closeX);

    backdrop.appendChild(box);
    // v3.2: gentle Spatial Depth tilt (max 3deg, mouse only, off
    // when the user prefers reduced motion) — same as tilt.js.
    var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var finePointer = window.matchMedia && window.matchMedia('(pointer: fine)').matches;
    if (!reducedMotion && finePointer) {
      backdrop.addEventListener('pointermove', function (e) {
        var r = box.getBoundingClientRect();
        var px = (e.clientX - r.left) / r.width - 0.5;
        var py = (e.clientY - r.top) / r.height - 0.5;
        box.style.transform = 'perspective(900px) rotateY(' + (px * 6).toFixed(2) + 'deg) rotateX(' + (-py * 6).toFixed(2) + 'deg)';
      });
      backdrop.addEventListener('pointerleave', function () { box.style.transform = ''; });
    }
    backdrop.addEventListener('click', function (e) {
      if (e.target === backdrop) closeAlert();
    });
    document.documentElement.appendChild(backdrop);

    // Safe: auto-dismiss after ~4 seconds, never blocks the page.
    var autoTimer = null;
    if (isSafe) {
      autoTimer = setTimeout(closeAlert, 4000);
    }

    // Sound: Phishing = 3 loud beeps, Suspicious = 1 soft beep, Safe = none.
    playAlarm(verdict, payload.soundOn !== false).then(function (state) {
      if (state === 'blocked' || state === 'off') {
        // Keep the popup usable even when Chrome blocks audio.
        var note = document.createElement('div');
        note.style.cssText = 'font-size: 10px; color: ' + colours.sub + '; margin-top: 4px;';
        note.textContent = 'Sound was blocked by Chrome until you click on the page.';
        box.appendChild(note);
      }
    });
  }

  /* --------------------------- MESSAGES ----------------------------- */
  chrome.runtime.onMessage.addListener(function (message, sender, sendResponse) {
    if (!message || !message.type) return false;
    if (message.type === 'PHISHGUARD_GET_SITE_SIGNALS') {
      // Background asks: "what does this page look like?"
      sendResponse({ ok: true, signals: collectSiteSignals() });
      return true;
    }
    if (message.type === 'PHISHGUARD_ALERT') {
      showAlert(message);
      sendResponse({ ok: true });
      return true;
    }
    // v2 banner message: kept for backwards compat, now shows the alert.
    if (message.type === 'PHISHGUARD_BANNER') {
      showAlert({
        verdict: message.verdict,
        probability: message.probability,
        indicators: message.indicators,
        soundOn: true
      });
      sendResponse({ ok: true });
      return true;
    }
    return false;
  });
})();
