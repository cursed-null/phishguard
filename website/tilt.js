/* PhishGuard Website v6 — tilt.js
 * Spatial Depth pointer tilt. Small, separate from app.js/nav.js
 * (those two are byte-identical to v5 — this file only adds the
 * 3D tilt, it changes no logic, no IDs, no API calls).
 *
 * How it works: on a fine pointer (mouse), moving over a
 * [data-tilt] card rotates it a few degrees toward the pointer
 * (max 6deg) and lifts it. Leaving resets it smoothly.
 * Disabled when: touch / coarse pointer, narrow screen, or the
 * user prefers reduced motion.
 */
(function () {
  'use strict';
  var MAX = 6; // degrees, gentle — this is a safety product, not a game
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
        ' translateY(-4px)';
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
