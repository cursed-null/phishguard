/* PhishGuard detector.js v3.1 — shared by background.js, popup.js, options.js
 * and warning.js.
 *
 * v3.1 adds login to Backend v3 (Option C — "backend only when unsure"):
 *   - LOGIN: email + password in Options (same account as the website).
 *     Only the token is stored (chrome.storage.local, 7-day expiry);
 *     the password is never stored. Backend v3 requires
 *     "Authorization: Bearer <token>" on POST /predict — without it
 *     the backend answers 401 and the extension used to fall back to
 *     the local check silently.
 *   - SMART BACKEND USE: the local check runs first (free, no usage
 *     counted). The backend is called ONLY when the local result is
 *     UNSURE — see decideBackendNeeded() for the exact rule:
 *       * local Suspicious (0.35–0.75), or borderline 0.25–0.35, or
 *       * a strong site signal (password form + brand mismatch, or
 *         password form + cross-domain form action), or
 *       * a lookalike / shortener / IP URL flagged Suspicious.
 *     Clearly Safe (< 0.25, no strong site signal) never calls the
 *     backend. Clearly Phishing (>= 0.75, no strong site signal) also
 *     does not call it — the local verdict is already confident, so
 *     the check is saved. A strong site signal is the one exception:
 *     a password-stealing form is too serious to trust the local
 *     check alone, so the backend is asked to confirm it.
 *     Manual Scan always calls the backend when logged in.
 *   - 401: token missing/expired/invalid -> token is cleared, the
 *     user is asked to log in again, local check only, no retry loop.
 *   - 429: monthly limit reached -> backend calls stop until next
 *     month / plan upgrade; local check still works.
 *
 * v3 (kept): SITE + URL detection, 300x300 px alert popup, etc.
 *
 * One verdict contract for the whole rebuild (website / extension / app):
 *   Safe        probability < 0.35
 *   Suspicious  0.35 <= probability < 0.75
 *   Phishing    probability >= 0.75
 *
 * Loaded as a plain script (not an ES module) so both the MV3 service
 * worker (importScripts) and popup/options/warning pages (<script>) can
 * use the same file. Exposes a single global: `PhishGuard`.
 */
(function (global) {
  'use strict';

  var DEFAULT_API_URL = 'http://127.0.0.1:8000/predict';
  var DEFAULT_SAFE_THRESHOLD = 0.35;
  var DEFAULT_PHISHING_THRESHOLD = 0.75;
  var BACKEND_TIMEOUT_MS = 3000;
  var TOKEN_TTL_DAYS = 7;
  var AUTH_TOKEN_KEY = 'phishguard_token';
  var AUTH_USER_KEY = 'phishguard_user';
  var AUTH_EXPIRES_KEY = 'phishguard_token_expires_at';
  var LIMIT_KEY = 'phishguard_limit_reached';
  /* In-memory fallback when chrome.storage is not available (Node
   * tests). In the real extension chrome.storage.local is used. */
  var _memoryAuth = { token: null, user: null, expiresAt: 0, limitMonth: null };

  function apiBaseFromPredictUrl(apiUrl) {
    return String(apiUrl || DEFAULT_API_URL).replace(/\/predict\/?$/, '');
  }
  function currentMonthString() {
    return new Date().toISOString().slice(0, 7); // YYYY-MM (UTC, as Backend v3 counts)
  }

  // Exact-match trusted domains. Only the registrable domain itself, or
  // www./mail. etc subdomains of it, count. google.com.evil.com does NOT
  // count — its registrable domain is evil.com.
  var TRUSTED_DOMAINS = [
    'google.com', 'youtube.com', 'youtu.be', 'wikipedia.org',
    'microsoft.com', 'apple.com', 'amazon.com', 'paypal.com',
    'facebook.com', 'instagram.com', 'netflix.com', 'linkedin.com',
    'github.com', 'stackoverflow.com', 'mozilla.org', 'cloudflare.com'
  ];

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
    { name: 'chase', domain: 'chase.com' },
    { name: 'spotify', domain: 'spotify.com' },
    { name: 'adobe', domain: 'adobe.com' },
    { name: 'dropbox', domain: 'dropbox.com' }
  ];

  var SHORTENERS = [
    'bit.ly', 'tinyurl.com', 't.co', 'goo.gl', 'ow.ly', 'is.gd',
    'buff.ly', 'adf.ly', 'bit.do', 'mcaf.ee', 'su.pr', 'rebrand.ly',
    'cutt.ly', 'shorte.st', 'tiny.cc', 'rb.gy', 's.id'
  ];

  var SUSPICIOUS_TLDS = [
    'xyz', 'top', 'click', 'link', 'buzz', 'tk', 'ml', 'ga', 'cf',
    'gq', 'work', 'live', 'shop', 'online', 'site', 'fun', 'icu',
    'cyou', 'rest', 'zip', 'mov', 'sbs', 'quest', 'cam'
  ];

  var SUSPICIOUS_EXTENSIONS = [
    '.exe', '.scr', '.zip', '.rar', '.js', '.bat', '.cmd', '.apk',
    '.msi', '.dmg', '.iso', '.jar', '.vbs', '.ps1'
  ];

  var SUSPICIOUS_WORDS = [
    'login', 'verify', 'verification', 'secure', 'security', 'update',
    'account', 'suspended', 'confirm', 'unlock', 'signin', 'sign-in',
    'banking', 'wallet', 'password', 'support', 'helpdesk'
  ];

  function clamp(n, lo, hi) {
    return Math.max(lo, Math.min(hi, n));
  }

  function verdictForProbability(probability, thresholds) {
    var t = thresholds || {};
    var safe = typeof t.safe === 'number' ? t.safe : DEFAULT_SAFE_THRESHOLD;
    var phishing = typeof t.phishing === 'number' ? t.phishing : DEFAULT_PHISHING_THRESHOLD;
    var p = clamp(Number(probability) || 0, 0, 1);
    if (p >= phishing) return 'Phishing';
    if (p >= safe) return 'Suspicious';
    return 'Safe';
  }

  function levenshtein(a, b) {
    if (a === b) return 0;
    var la = a.length, lb = b.length;
    if (!la) return lb;
    if (!lb) return la;
    var prev = [], cur = [], i, j;
    for (j = 0; j <= lb; j++) prev[j] = j;
    for (i = 1; i <= la; i++) {
      cur[0] = i;
      for (j = 1; j <= lb; j++) {
        var cost = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      }
      var tmp = prev; prev = cur; cur = tmp;
    }
    return prev[lb];
  }

  function parseUrl(rawUrl) {
    try { return new URL(rawUrl); } catch (e) { return null; }
  }

  function getRegistrableDomain(host) {
    var h = String(host || '').toLowerCase().replace(/^www\./, '');
    var parts = h.split('.').filter(Boolean);
    if (parts.length <= 2) return h;
    return parts.slice(-2).join('.');
  }

  function isTrustedHost(host) {
    var h = String(host || '').toLowerCase();
    var registrable = getRegistrableDomain(h);
    return TRUSTED_DOMAINS.indexOf(registrable) !== -1;
  }

  function shannonEntropy(str) {
    var counts = {}, i, ch, total = str.length, entropy = 0;
    if (!total) return 0;
    for (i = 0; i < total; i++) {
      ch = str[i];
      counts[ch] = (counts[ch] || 0) + 1;
    }
    for (ch in counts) {
      var p = counts[ch] / total;
      entropy -= p * (Math.log(p) / Math.log(2));
    }
    return entropy;
  }

  function isIpHost(host) {
    return /^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.indexOf(':') !== -1;
  }

  function findLookalike(host) {
    var registrable = getRegistrableDomain(host);
    var label = registrable.split('.')[0] || '';
    var hits = [];
    for (var i = 0; i < BRANDS.length; i++) {
      var brand = BRANDS[i];
      if (registrable === brand.domain) continue;
      if (String(host).toLowerCase().indexOf(brand.name + '.') !== -1 &&
          registrable !== brand.domain) {
        hits.push('Brand name "' + brand.name + '" appears in the address but the site is not ' + brand.domain);
        continue;
      }
      if (label.indexOf(brand.name) !== -1 && label !== brand.name) {
        hits.push('Domain looks like "' + brand.name + '" with extra words added (' + registrable + ')');
        continue;
      }
      var tokens = label.split(/[-_.]/).filter(Boolean);
      for (var t = 0; t < tokens.length; t++) {
        var token = tokens[t];
        if (token.length < 4) continue;
        var d = levenshtein(token, brand.name);
        if (d >= 1 && d <= 2 && Math.abs(token.length - brand.name.length) <= 2) {
          hits.push('Domain "' + registrable + '" is one or two letters away from "' + brand.domain + '" — possible typosquat');
          break;
        }
      }
      var squashed = label.replace(/[-_.]/g, '');
      if (squashed !== brand.name && squashed.indexOf(brand.name) === 0 &&
          squashed.length > brand.name.length + 2) {
        hits.push('Domain starts with "' + brand.name + '" but adds extra text (' + registrable + ')');
      }
    }
    return hits;
  }

  /* ------------------------------------------------------------------ */
  /* Local heuristic — URL only, no network. Returns 0..1 + reasons.    */
  /* (Unchanged from v2.)                                                */
  /* ------------------------------------------------------------------ */
  function localHeuristic(rawUrl) {
    var parsed = parseUrl(rawUrl);
    var indicators = [];
    var score = 0.05;
    var features = {};

    function add(points, reason) {
      score += points;
      indicators.push(reason);
    }

    if (!parsed) {
      return {
        probability: 0.9,
        indicators: ['This does not look like a valid web address.'],
        features: {},
        decision_source: 'local_heuristic'
      };
    }

    var host = (parsed.hostname || '').toLowerCase();
    var pathAndQuery = (parsed.pathname || '') + (parsed.search || '');
    var registrable = getRegistrableDomain(host);
    var tld = (registrable.split('.').pop() || '').toLowerCase();
    var label = registrable.split('.')[0] || '';
    var digitCount = (rawUrl.match(/\d/g) || []).length;
    var hyphenCount = (host.match(/-/g) || []).length;
    var subdomainCount = Math.max(0, host.split('.').length - 2);
    var entropy = shannonEntropy(host + pathAndQuery);

    features = {
      url_length: rawUrl.length, has_ip_address: isIpHost(host),
      dot_count: (host.match(/\./g) || []).length, https: parsed.protocol === 'https:',
      url_entropy: Math.round(entropy * 100) / 100,
      subdomain_count: subdomainCount, digit_count: digitCount,
      tld: tld, hyphen_count: hyphenCount, host: host
    };

    if (isIpHost(host)) add(0.45, 'Website uses an IP address instead of a domain name.');
    if (parsed.protocol !== 'https:') add(0.12, 'Website does not use HTTPS.');
    if (host.indexOf('xn--') !== -1) add(0.35, 'Domain uses punycode (xn--) — it may be hiding non-Latin characters that look like real letters.');
    if (rawUrl.indexOf('@') !== -1) add(0.30, 'URL contains "@" — everything before it can be fake, the real site is after it.');
    if (SHORTENERS.indexOf(registrable) !== -1 || SHORTENERS.indexOf(host) !== -1) add(0.35, 'URL shortener (' + registrable + ') hides the real destination.');
    var suspiciousExt = null;
    for (var e = 0; e < SUSPICIOUS_EXTENSIONS.length; e++) {
      if (pathAndQuery.toLowerCase().indexOf(SUSPICIOUS_EXTENSIONS[e]) !== -1) {
        suspiciousExt = SUSPICIOUS_EXTENSIONS[e]; break;
      }
    }
    if (suspiciousExt) add(0.20, 'URL points to a potentially risky file type (' + suspiciousExt + ').');
    if (SUSPICIOUS_TLDS.indexOf(tld) !== -1) add(0.12, 'Unusual top-level domain (.' + tld + ') that is often used for phishing.');
    if (parsed.port && parsed.port !== '80' && parsed.port !== '443') add(0.12, 'URL uses an unusual port (' + parsed.port + ').');
    if (rawUrl.length > 200) add(0.07, 'URL is very long (' + rawUrl.length + ' characters).');
    else if (rawUrl.length > 120) add(0.08, 'URL is long (' + rawUrl.length + ' characters).');
    else if (rawUrl.length > 75) add(0.10, 'URL is longer than most legitimate links (' + rawUrl.length + ' characters).');
    if (digitCount >= 10) add(0.05, 'URL contains many numbers (' + digitCount + ' digits).');
    else if (digitCount >= 5) add(0.08, 'URL contains several numeric characters (' + digitCount + ' digits).');
    if (hyphenCount >= 2) add(0.10, 'Domain contains multiple hyphens.');
    else if (hyphenCount === 1 && label.indexOf('-') !== -1) add(0.05, 'Domain contains a hyphen.');
    if (subdomainCount >= 4) add(0.08, 'URL contains many subdomains.');
    else if (subdomainCount >= 3) add(0.10, 'URL contains multiple subdomains.');
    if (entropy > 4.2 && rawUrl.length > 30) add(0.08, 'URL looks random / high-entropy — a sign of a generated phishing link.');
    if (pathAndQuery.indexOf('//') !== -1) add(0.10, 'URL contains a redirect ("//") inside the address.');
    if (/%[0-9a-f]{2}/i.test(rawUrl) && (rawUrl.match(/%[0-9a-f]{2}/gi) || []).length >= 3) add(0.05, 'URL contains a lot of encoded characters (%..).');

    var lookalikes = findLookalike(host);
    for (var l = 0; l < lookalikes.length; l++) add(0.50, lookalikes[l]);

    var wordsHit = [];
    for (var w = 0; w < SUSPICIOUS_WORDS.length; w++) {
      if (label.indexOf(SUSPICIOUS_WORDS[w]) !== -1) wordsHit.push(SUSPICIOUS_WORDS[w]);
    }
    if (wordsHit.length && !isTrustedHost(host)) add(0.08, 'Domain contains urgent-sounding words: ' + wordsHit.join(', ') + '.');
    if (score >= 0.30 && /login|verify|secure|account|update/i.test(pathAndQuery)) add(0.05, 'Page asks you to log in / verify an account on a suspicious-looking address.');

    var probability = clamp(score, 0.02, 0.98);
    if (!indicators.length) indicators.push('No suspicious URL characteristics were detected.');
    return {
      probability: Math.round(probability * 100) / 100,
      indicators: indicators,
      features: features,
      decision_source: 'local_heuristic'
    };
  }

  /* ------------------------------------------------------------------ */
  /* v3 — SITE detection.                                                */
  /*                                                                     */
  /* content.js inspects the loaded page in the browser and sends back  */
  /* a small signals object (no HTML, no form contents, no passwords —  */
  /* only booleans / counts / brand names). scoreSiteSignals() turns    */
  /* those signals into extra probability points + human indicators.    */
  /*                                                                     */
  /* Weights (one weak signal alone cannot flip a verdict, but two      */
  /* strong signals together can):                                      */
  /*   password input present              +0.18                        */
  /*   login form present                  +0.10                        */
  /*   form sends data to another domain   +0.25                        */
  /*   page claims a brand it is not       +0.30                        */
  /*   hidden credential inputs            +0.12                        */
  /*   many external links/forms           +0.08                        */
  /*   favicon from another domain         +0.05                        */
  /*                                                                     */
  /* Strong-phishing rule: a password form PLUS either a brand          */
  /* mismatch or a cross-domain form action is credential theft in      */
  /* progress — the combined score is raised to at least 0.80           */
  /* (Phishing), even if the URL alone looked Safe. A Safe URL with a   */
  /* password-stealing form must NOT stay Safe.                         */
  /* ------------------------------------------------------------------ */
  function scoreSiteSignals(signals) {
    var s = signals || {};
    var added = 0;
    var indicators = [];
    function add(points, reason) { added += points; indicators.push('[Site] ' + reason); }

    var hasPassword = !!s.hasPasswordInput;
    var hasLogin = !!s.hasLoginForm;
    var brandMismatch = !!s.brandMismatch;
    var actionMismatch = !!s.formActionMismatch;

    if (hasPassword) add(0.18, 'This page has a password box.');
    if (hasLogin) add(0.10, 'This page has a login form.');
    if (actionMismatch) add(0.25, 'A form on this page sends your data to a different website than the one you are on.');
    if (brandMismatch) add(0.30, 'This page claims to be "' + (s.brandMentioned || 'a well-known brand') + '" but its real address is not ' + (s.brandDomain || 'that brand') + '.');
    if (s.hiddenCredentialInputs) add(0.12, 'This page hides extra password / login fields.');
    if (s.manyExternalLinks) add(0.08, 'Most links and forms on this page point to other websites.');
    if (s.faviconMismatch) add(0.05, 'The page icon (favicon) comes from a different website.');

    var strongPhishing = (hasPassword && brandMismatch) || (hasPassword && actionMismatch);
    return {
      added: Math.round(added * 100) / 100,
      indicators: indicators,
      strongPhishing: strongPhishing,
      hasPasswordInput: hasPassword,
      brandMismatch: brandMismatch,
      formActionMismatch: actionMismatch
    };
  }

  /* Combine a URL-only result with site signals. Returns a NEW result
   * object (the input is not mutated). Trusted-domain results are
   * returned unchanged — a login form on google.com is legitimate. */
  function combineUrlAndSite(urlResult, siteSignals, thresholds) {
    if (!urlResult) return urlResult;
    if (urlResult.source === 'trusted' || urlResult.decision_source === 'trusted_domain_rule') {
      return urlResult;
    }
    var site = scoreSiteSignals(siteSignals);
    if (!site.added && !site.strongPhishing) return urlResult;

    var combined = clamp((urlResult.probability || 0) + site.added, 0, 0.98);
    if (site.strongPhishing) combined = Math.max(combined, 0.80);

    var indicators = (urlResult.indicators || []).slice();
    site.indicators.forEach(function (ind) { indicators.push(ind); });

    var decision = urlResult.decision_source || 'backend_model';
    return {
      url: urlResult.url,
      verdict: verdictForProbability(combined, thresholds),
      probability: Math.round(combined * 100) / 100,
      indicators: indicators,
      decision_source: decision + '+site_check',
      model_version: urlResult.model_version,
      source: urlResult.source,
      backendAvailable: urlResult.backendAvailable,
      scannedAt: urlResult.scannedAt,
      siteSignals: site,
      urlProbability: urlResult.probability
    };
  }

  /* ------------------------------------------------------------------ */
  /* Backend — normalise v1 and v2 response shapes to the v2 contract.  */
  /* ------------------------------------------------------------------ */
  function normalizeBackendResponse(data, thresholds) {
    var rawProb = null;
    if (typeof data.phishing_probability === 'number') rawProb = data.phishing_probability;
    else if (typeof data.probability === 'number') rawProb = data.probability;
    else if (typeof data.model_phishing_probability === 'number') rawProb = data.model_phishing_probability;
    if (rawProb !== null && rawProb > 1) rawProb = rawProb / 100;
    if (rawProb === null) {
      var pred = String(data.prediction || data.verdict || '').toLowerCase();
      rawProb = pred.indexOf('phish') !== -1 ? 0.9 : 0.1;
    }
    var probability = clamp(rawProb, 0, 1);
    var verdict = verdictForProbability(probability, thresholds);
    var indicators = Array.isArray(data.indicators) && data.indicators.length
      ? data.indicators.map(String)
      : ['No indicators were returned by the backend.'];
    return {
      probability: Math.round(probability * 100) / 100,
      verdict: verdict,
      indicators: indicators,
      decision_source: data.decision_source || 'backend_model',
      model_version: data.model_version || data.model_name || 'backend v1 (unversioned)',
      usage: data.usage || null
    };
  }

  function fetchWithTimeout(url, options, timeoutMs) {
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, timeoutMs || BACKEND_TIMEOUT_MS);
    var opts = Object.assign({}, options || {}, { signal: controller.signal });
    return fetch(url, opts).then(function (res) {
      clearTimeout(timer);
      return res;
    }).catch(function (err) {
      clearTimeout(timer);
      throw err;
    });
  }

  /* tryBackend(url, apiUrl, timeoutMs, options)
   * options.token: Bearer token for Backend v3 (required there).
   * On HTTP error the thrown Error carries .status (401 / 429 / …)
   * and .detail so callers can tell "log in again" from
   * "monthly limit reached" from "backend down". */
  function tryBackend(rawUrl, apiUrl, timeoutMs, options) {
    var endpoint = (apiUrl || DEFAULT_API_URL).replace(/\/$/, '');
    var opts = options || {};
    var headers = { 'Content-Type': 'application/json' };
    if (opts.token) headers.Authorization = 'Bearer ' + opts.token;
    return fetchWithTimeout(endpoint, {
      method: 'POST',
      headers: headers,
      body: JSON.stringify({ url: rawUrl })
    }, timeoutMs || BACKEND_TIMEOUT_MS).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var err = new Error((data && data.detail) || ('Backend returned HTTP ' + response.status));
          err.status = response.status;
          err.detail = (data && data.detail) || '';
          err.data = data || null;
          throw err;
        }
        return data;
      });
    });
  }

  /* ------------------------- v3.1 — AUTH --------------------------- */
  function getAuth() {
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) {
      return Promise.resolve({
        token: _memoryAuth.token, user: _memoryAuth.user || null,
        expiresAt: _memoryAuth.expiresAt || 0
      });
    }
    return new Promise(function (resolve) {
      var keys = [AUTH_TOKEN_KEY, AUTH_USER_KEY, AUTH_EXPIRES_KEY];
      chrome.storage.local.get(keys, function (items) {
        resolve({
          token: items[AUTH_TOKEN_KEY] || null,
          user: items[AUTH_USER_KEY] || null,
          expiresAt: items[AUTH_EXPIRES_KEY] || 0
        });
      });
    });
  }

  function saveAuth(token, user) {
    var expiresAt = Date.now() + TOKEN_TTL_DAYS * 24 * 60 * 60 * 1000;
    _memoryAuth = { token: token, user: user || null, expiresAt: expiresAt, limitMonth: _memoryAuth.limitMonth };
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) {
      return Promise.resolve({ token: token, user: user || null, expiresAt: expiresAt });
    }
    return new Promise(function (resolve) {
      var obj = {};
      obj[AUTH_TOKEN_KEY] = token;
      obj[AUTH_USER_KEY] = user || null;
      obj[AUTH_EXPIRES_KEY] = expiresAt;
      chrome.storage.local.set(obj, function () {
        resolve({ token: token, user: user || null, expiresAt: expiresAt });
      });
    });
  }

  function clearAuth() {
    _memoryAuth = { token: null, user: null, expiresAt: 0, limitMonth: _memoryAuth.limitMonth };
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) {
      return Promise.resolve();
    }
    return new Promise(function (resolve) {
      chrome.storage.local.remove([AUTH_TOKEN_KEY, AUTH_USER_KEY, AUTH_EXPIRES_KEY], function () { resolve(); });
    });
  }

  function getLimitReached() {
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) {
      return Promise.resolve(_memoryAuth.limitMonth === currentMonthString());
    }
    return new Promise(function (resolve) {
      chrome.storage.local.get([LIMIT_KEY], function (items) {
        resolve(!!(items[LIMIT_KEY] && items[LIMIT_KEY].month === currentMonthString()));
      });
    });
  }

  function setLimitReached() {
    _memoryAuth.limitMonth = currentMonthString();
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) return Promise.resolve();
    return new Promise(function (resolve) {
      var obj = {}; obj[LIMIT_KEY] = { month: currentMonthString(), at: Date.now() };
      chrome.storage.local.set(obj, function () { resolve(); });
    });
  }

  function clearLimitReached() {
    _memoryAuth.limitMonth = null;
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.local) return Promise.resolve();
    return new Promise(function (resolve) {
      chrome.storage.local.remove([LIMIT_KEY], function () { resolve(); });
    });
  }

  function authRequest(path, apiUrl, body, token) {
    var base = apiBaseFromPredictUrl(apiUrl);
    var headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    return fetchWithTimeout(base + path, {
      method: body ? 'POST' : 'GET',
      headers: headers,
      body: body ? JSON.stringify(body) : undefined
    }, BACKEND_TIMEOUT_MS).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          var err = new Error((data && data.detail) || ('Backend returned HTTP ' + response.status));
          err.status = response.status; err.detail = (data && data.detail) || ''; err.data = data || null;
          throw err;
        }
        return data;
      });
    });
  }

  /* mode: 'login' or 'signup'. Signup takes plan ('free'|'pro'|'premium').
   * Returns { token, user }. Password is sent once over the local
   * connection and never stored. */
  function login(email, password, mode, plan, apiUrl) {
    var path = mode === 'signup' ? '/auth/signup' : '/auth/login';
    var body = { email: String(email || '').trim().toLowerCase(), password: String(password || '') };
    if (mode === 'signup') body.plan = plan || 'free';
    return getSettings().then(function (settings) {
      return authRequest(path, apiUrl || settings.apiUrl, body, null);
    }).then(function (data) {
      if (!data || !data.token) throw new Error('Login did not return a token.');
      return clearLimitReached().then(function () {
        return saveAuth(data.token, data.user || null);
      }).then(function () { return { token: data.token, user: data.user || null }; });
    });
  }

  function fetchMe(apiUrl) {
    return getAuth().then(function (auth) {
      if (!auth.token) { var e = new Error('Not logged in.'); e.status = 401; throw e; }
      return getSettings().then(function (settings) {
        return authRequest('/auth/me', apiUrl || settings.apiUrl, null, auth.token);
      });
    }).then(function (data) { return data.user || data; })
    .catch(function (err) {
      if (err && err.status === 401) return clearAuth().then(function () { throw err; });
      throw err;
    });
  }

  /* ------------------- v3.1 — SMART BACKEND RULE ------------------- */
  /* Pure decision function (no network, no storage) — used by the
   * background worker and by the Node logic tests.
   * combined: result after localHeuristic + combineUrlAndSite, with
   * .probability and .siteSignals (from scoreSiteSignals).
   * Returns { needed: bool, reason: string }. */
  function decideBackendNeeded(combined) {
    var c = combined || {};
    var site = c.siteSignals || {};
    var p = typeof c.probability === 'number' ? c.probability : 0;
    /* Strong site signal is the one exception to the "clearly
     * Phishing needs no backend" rule: a password-stealing form is
     * too serious to trust the local check alone. */
    if (site.strongPhishing) return { needed: true, reason: 'strong-site-signal' };
    if (p < 0.25) return { needed: false, reason: 'clearly-safe' };
    if (p >= 0.75) return { needed: false, reason: 'clearly-phishing' };
    var indicators = (c.indicators || []).join(' ');
    if (p >= 0.35 && /typosquat|shortener|IP address instead/i.test(indicators)) {
      return { needed: true, reason: 'suspicious-pattern' };
    }
    if (p >= 0.35) return { needed: true, reason: 'suspicious' };
    return { needed: true, reason: 'borderline' };
  }

  /* Full smart scan. siteSignals may be null (URL-only).
   * options.forceBackend: manual Scan — always call the backend when
   * logged in. options.token: override token (tests).
   * Never throws for 401/429/offline: it returns the local result
   * with flags (loginNeeded / authExpired / limitReached /
   * backendError) so the popup/background can show the right message
   * instead of crashing. */
  function analyzeUrlWithSite(rawUrl, siteSignals, options) {
    var opts = options || {};
    return getSettings().then(function (settings) {
      var thresholds = {
        safe: opts.safeThreshold != null ? opts.safeThreshold : settings.safeThreshold,
        phishing: opts.phishingThreshold != null ? opts.phishingThreshold : settings.phishingThreshold
      };
      var apiUrl = opts.apiUrl || settings.apiUrl;
      var parsed = parseUrl(rawUrl);
      var host = parsed ? (parsed.hostname || '').toLowerCase() : '';
      var scannedAt = new Date().toISOString();

      if (parsed && isTrustedHost(host)) {
        return {
          url: rawUrl, verdict: 'Safe', probability: 0.02,
          indicators: ['Trusted domain — exact match for a well-known site.'],
          decision_source: 'trusted_domain_rule',
          model_version: 'allowlist v2',
          source: 'trusted', backendAvailable: null, scannedAt: scannedAt
        };
      }

      var local = localHeuristic(rawUrl);
      var localResult = {
        url: rawUrl, verdict: verdictForProbability(local.probability, thresholds),
        probability: local.probability, indicators: local.indicators,
        decision_source: 'local_heuristic',
        model_version: 'local heuristic v2 (offline fallback)',
        source: 'local', backendAvailable: false, scannedAt: scannedAt
      };
      var combinedLocal = combineUrlAndSite(localResult, siteSignals, thresholds);
      combinedLocal.backendAvailable = false;

      var decision = opts.forceBackend
        ? { needed: true, reason: 'manual-scan' }
        : decideBackendNeeded(combinedLocal);
      if (!decision.needed) {
        combinedLocal.backendSkippedReason = decision.reason;
        return combinedLocal;
      }

      return getAuth().then(function (auth) {
        var token = opts.token || auth.token;
        if (!token) {
          combinedLocal.loginNeeded = true;
          combinedLocal.backendSkippedReason = decision.reason;
          combinedLocal.indicators = combinedLocal.indicators.concat(
            ['Log in in PhishGuard Settings to use the ML model — this is the local check only.']);
          return combinedLocal;
        }
        if (!opts.forceBackend) {
          return getLimitReached().then(function (limited) {
            if (limited) {
              combinedLocal.limitReached = true;
              combinedLocal.backendSkippedReason = 'limit-reached';
              combinedLocal.indicators = combinedLocal.indicators.concat(
                ['Monthly limit reached — upgrade to continue. Local check only.']);
              return combinedLocal;
            }
            return callBackend();
          });
        }
        return callBackend();

        function callBackend() {
          return tryBackend(rawUrl, apiUrl, BACKEND_TIMEOUT_MS, { token: token })
            .then(function (data) {
              var norm = normalizeBackendResponse(data, thresholds);
              var backendResult = {
                url: rawUrl, verdict: norm.verdict, probability: norm.probability,
                indicators: norm.indicators, decision_source: norm.decision_source,
                model_version: norm.model_version, source: 'backend',
                backendAvailable: true, scannedAt: scannedAt, usage: norm.usage || null
              };
              var combined = combineUrlAndSite(backendResult, siteSignals, thresholds);
              combined.backendAvailable = true;
              if (combined.usage && combined.usage.remaining === 0) { /* next call will 429; flag is set then */ }
              return clearLimitReached().then(function () { return combined; });
            })
            .catch(function (err) {
              if (err && err.status === 401) {
                return clearAuth().then(function () {
                  combinedLocal.authExpired = true;
                  combinedLocal.loginNeeded = true;
                  combinedLocal.backendSkippedReason = decision.reason;
                  combinedLocal.indicators = combinedLocal.indicators.concat(
                    ['Your login has expired — please log in again in Settings. Local check only.']);
                  return combinedLocal;
                });
              }
              if (err && err.status === 429) {
                return setLimitReached().then(function () {
                  combinedLocal.limitReached = true;
                  combinedLocal.backendSkippedReason = 'limit-reached';
                  combinedLocal.indicators = combinedLocal.indicators.concat(
                    ['Monthly limit reached — upgrade to continue. Local check only.']);
                  return combinedLocal;
                });
              }
              combinedLocal.backendError = String(err && err.message || err);
              combinedLocal.backendSkippedReason = decision.reason;
              return combinedLocal;
            });
        }
      });
    });
  }

  function getSettings() {
    var defaults = {
      apiUrl: DEFAULT_API_URL,
      autoScan: true,
      safeThreshold: DEFAULT_SAFE_THRESHOLD,
      phishingThreshold: DEFAULT_PHISHING_THRESHOLD,
      alarmSound: true,
      showSafePopup: true,
      showSuspiciousPopup: true
    };
    if (typeof chrome === 'undefined' || !chrome.storage || !chrome.storage.sync) {
      return Promise.resolve(defaults);
    }
    return new Promise(function (resolve) {
      chrome.storage.sync.get(defaults, function (items) {
        resolve({
          apiUrl: items.apiUrl || defaults.apiUrl,
          autoScan: items.autoScan !== false,
          safeThreshold: typeof items.safeThreshold === 'number' ? items.safeThreshold : defaults.safeThreshold,
          phishingThreshold: typeof items.phishingThreshold === 'number' ? items.phishingThreshold : defaults.phishingThreshold,
          alarmSound: items.alarmSound !== false,
          showSafePopup: items.showSafePopup !== false,
          showSuspiciousPopup: items.showSuspiciousPopup !== false
        });
      });
    });
  }

  /* Main entry point (v3.1): smart auto-scan — local first, backend
   * only when unsure (see analyzeUrlWithSite). Manual scans should
   * pass { forceBackend: true } so the backend is always called
   * when the user is logged in. Trusted domains never call it. */
  function analyzeUrl(rawUrl, options) {
    return analyzeUrlWithSite(rawUrl, null, options || {});
  }

  function testBackend(apiUrl, token) {
    return tryBackend('https://www.google.com/', apiUrl, BACKEND_TIMEOUT_MS, token ? { token: token } : {})
      .then(function () { return { ok: true }; })
      .catch(function (err) { return { ok: false, status: err && err.status, error: String(err && err.message || err) }; });
  }

  global.PhishGuard = {
    DEFAULT_API_URL: DEFAULT_API_URL,
    DEFAULT_SAFE_THRESHOLD: DEFAULT_SAFE_THRESHOLD,
    DEFAULT_PHISHING_THRESHOLD: DEFAULT_PHISHING_THRESHOLD,
    TRUSTED_DOMAINS: TRUSTED_DOMAINS,
    BRANDS: BRANDS,
    verdictForProbability: verdictForProbability,
    localHeuristic: localHeuristic,
    normalizeBackendResponse: normalizeBackendResponse,
    tryBackend: tryBackend,
    testBackend: testBackend,
    getSettings: getSettings,
    analyzeUrl: analyzeUrl,
    analyzeUrlWithSite: analyzeUrlWithSite,
    decideBackendNeeded: decideBackendNeeded,
    getAuth: getAuth,
    saveAuth: saveAuth,
    clearAuth: clearAuth,
    login: login,
    fetchMe: fetchMe,
    getLimitReached: getLimitReached,
    setLimitReached: setLimitReached,
    clearLimitReached: clearLimitReached,
    TOKEN_TTL_DAYS: TOKEN_TTL_DAYS,
    isTrustedHost: isTrustedHost,
    getRegistrableDomain: getRegistrableDomain,
    levenshtein: levenshtein,
    scoreSiteSignals: scoreSiteSignals,
    combineUrlAndSite: combineUrlAndSite
  };
})(typeof self !== 'undefined' ? self : this);
