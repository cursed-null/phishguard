/* PhishGuard Extension v3.2 — tilt.js
 * Spatial Depth pointer tilt, shared by the popup and the warning
 * page. NEW file in v3.2 — it adds 3D tilt only; it changes no
 * logic, no IDs, no API calls, no thresholds, no sounds.
 *
 * How it works: on a fine pointer (mouse), moving over a
 * [data-tilt] card rotates it a few degrees toward the pointer
 * and lifts it. Leaving resets it smoothly.
 * MAX is 3deg — half the website's 6deg — on purpose: the popup
 * is small (390 px wide, 300x300 px alert), so a big tilt would
 * look messy and make text hard to read. Gentle depth only.
 * Disabled when: touch / coarse pointer, or the user prefers
 * reduced motion. The alert popup in content.js has its own
 * identical 3deg tilt built into showAlert() (content scripts
 * cannot load this file), so the two stay in sync.
 */
(function () {
  'use strict';
  var MAX = 3; // degrees, gentle — small popup, safety product, not a game
  var fine = window.matchMedia('(pointer: fine)').matches;
  var reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!fine || reduced) return;

  function bind(el) {
    el.addEventListener('pointermove', function (e) {
      var r = el.getBoundingClientRect();
      var px = (e.clientX - r.left) / r.width - 0.5;   // -0.5 .. 0.5
      var py = (e.clientY - r.top) / r.height - 0.5;
      el.classList.add('tilting');
      el.style.transform =
        'perspective(900px) rotateY(' + (px * MAX * 2).toFixed(2) + 'deg)' +
        ' rotateX(' + (-py * MAX * 2).toFixed(2) + 'deg)' +
        ' translateY(-2px)';
    });
    el.addEventListener('pointerleave', function () {
      el.classList.remove('tilting');
      el.style.transform = '';
    });
  }

  function init() {
    document.querySelectorAll('[data-tilt]').forEach(bind);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
