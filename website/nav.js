/* PhishGuard Website v4 — nav.js
 * Small helper: highlight the current page in the top nav.
 * The mobile menu toggle and auth links are handled in app.js;
 * this file only marks the active link, so the nav still looks
 * right even if app.js has not loaded yet.
 */
(function () {
  function markActive() {
    var page = (window.location.pathname.split('/').pop() || 'index.html').replace('.html', '') || 'index';
    document.querySelectorAll('[data-nav]').forEach(function (a) {
      if (a.getAttribute('data-nav') === page) a.classList.add('active');
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', markActive);
  else markActive();
})();
