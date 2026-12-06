/* VideoLearn – study workspace: accessible tabs, MathJax typesetting, video error state. */
(function () {
  'use strict';
  var root = document.getElementById('study-tabs');
  if (!root) return;
  var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
  var panels = tabs.map(function (t) { return document.getElementById(t.getAttribute('aria-controls')); });
  var typeset = new WeakSet();

  function typesetPanel(panel) {
    if (typeset.has(panel)) return;
    var run = function () {
      if (!window.MathJax || !MathJax.typesetPromise) return;
      typeset.add(panel);
      (MathJax.startup && MathJax.startup.promise ? MathJax.startup.promise : Promise.resolve())
        .then(function () { return MathJax.typesetPromise([panel]); })
        .catch(function (err) { typeset.delete(panel); if (window.console) console.warn('MathJax typesetting failed:', err); });
    };
    if (window.MathJax && MathJax.typesetPromise) run();
    else window.addEventListener('load', run, { once: true }); // MathJax is deferred; also harmless if it never loads (offline)
  }

  function select(tab, opts) {
    opts = opts || {};
    tabs.forEach(function (t, i) {
      var on = t === tab;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      panels[i].hidden = !on;
    });
    var panel = panels[tabs.indexOf(tab)];
    typesetPanel(panel);
    if (opts.focus) tab.focus();
    if (opts.updateHash) { try { history.replaceState(null, '', '#' + tab.id.replace('tab-', '')); } catch (e) {} }
    if (opts.scrollIntoView && tab.scrollIntoView) tab.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  function fromHash() {
    var id = (location.hash || '').replace('#', '');
    var t = id && document.getElementById('tab-' + id);
    return t && tabs.indexOf(t) >= 0 ? t : tabs[0];
  }

  tabs.forEach(function (tab, i) {
    tab.addEventListener('click', function () { select(tab, { updateHash: true, scrollIntoView: true }); });
    tab.addEventListener('keydown', function (e) {
      var n = tabs.length, next = null;
      if (e.key === 'ArrowRight') next = tabs[(i + 1) % n];
      else if (e.key === 'ArrowLeft') next = tabs[(i - 1 + n) % n];
      else if (e.key === 'Home') next = tabs[0];
      else if (e.key === 'End') next = tabs[n - 1];
      if (next) { e.preventDefault(); select(next, { focus: true, updateHash: true, scrollIntoView: true }); }
    });
  });
  window.addEventListener('hashchange', function () { select(fromHash(), { scrollIntoView: true }); });
  select(fromHash(), { scrollIntoView: true });

  /* ----- Video playback error state ----- */
  var video = document.getElementById('lecture-video');
  var err = document.getElementById('player-error');
  if (video && err) {
    video.addEventListener('error', function () { err.hidden = false; });
    video.addEventListener('loadedmetadata', function () { err.hidden = true; });
  }
})();
