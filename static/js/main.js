/* VideoLearn – shared behaviour: theme, dialogs, copy, flashes, tooltips, delete confirmation. */
(function () {
  'use strict';
  var root = document.documentElement;
  var VL = window.VideoLearn = window.VideoLearn || {};

  /* ---------- Theme ---------- */
  var KEY = 'videolearn-theme';
  function storedTheme() { try { var t = localStorage.getItem(KEY); return (t === 'light' || t === 'dark') ? t : null; } catch (e) { return null; } }
  function systemTheme() { return (window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light'; }
  function applyTheme(t) {
    root.setAttribute('data-theme', t);
    document.querySelectorAll('.js-theme-toggle').forEach(function (b) {
      b.setAttribute('aria-label', t === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
      b.setAttribute('aria-pressed', t === 'dark' ? 'true' : 'false');
    });
  }
  applyTheme(root.getAttribute('data-theme') || storedTheme() || systemTheme());
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('.js-theme-toggle');
    if (!btn) return;
    var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    try { localStorage.setItem(KEY, next); } catch (err) { /* storage unavailable: theme still applies for this page */ }
  });
  if (window.matchMedia) {
    var mq = matchMedia('(prefers-color-scheme: dark)');
    var onChange = function () { if (!storedTheme()) applyTheme(systemTheme()); };
    if (mq.addEventListener) mq.addEventListener('change', onChange); else if (mq.addListener) mq.addListener(onChange);
  }

  /* ---------- Dialog helper (native <dialog>) ---------- */
  var openers = new WeakMap();
  VL.openDialog = function (dlg, opener) {
    if (!dlg) return;
    openers.set(dlg, opener || document.activeElement);
    if (typeof dlg.showModal === 'function') { if (!dlg.open) dlg.showModal(); }
    else { dlg.setAttribute('open', ''); }
    root.classList.add('scroll-lock');
  };
  VL.closeDialog = function (dlg) {
    if (!dlg || !dlg.open) return;
    if (typeof dlg.close === 'function') dlg.close(); else { dlg.removeAttribute('open'); dlg.dispatchEvent(new Event('close')); }
  };
  document.addEventListener('close', function (e) {
    var dlg = e.target;
    if (!(dlg instanceof HTMLDialogElement)) return;
    if (!document.querySelector('dialog[open]')) root.classList.remove('scroll-lock');
    var op = openers.get(dlg);
    if (op && document.contains(op) && typeof op.focus === 'function') op.focus();
  }, true);
  document.addEventListener('click', function (e) {
    var closeBtn = e.target.closest('.js-dialog-close');
    if (closeBtn) { VL.closeDialog(closeBtn.closest('dialog')); return; }
    // click on the backdrop (the dialog element itself, outside the panel) closes it
    if (e.target instanceof HTMLDialogElement && e.target.classList.contains('modal')) VL.closeDialog(e.target);
  });
  document.addEventListener('keydown', function (e) { // fallback Esc for browsers without native <dialog>
    if (e.key !== 'Escape') return;
    var open = document.querySelector('dialog[open]');
    if (open && typeof open.showModal !== 'function') VL.closeDialog(open);
  });

  /* ---------- Clipboard ---------- */
  VL.copyText = function (text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy') ? resolve() : reject(new Error('copy failed')); } catch (err) { reject(err); }
      document.body.removeChild(ta);
    });
  };
  VL.flashCopied = function (btn, ok) {
    var label = btn.querySelector('span');
    if (!label) return;
    if (!btn.dataset.label) btn.dataset.label = label.textContent;
    label.textContent = ok ? 'Copied' : 'Copy failed';
    btn.classList.toggle('is-copied', ok);
    clearTimeout(btn._t);
    btn._t = setTimeout(function () { label.textContent = btn.dataset.label; btn.classList.remove('is-copied'); }, 1800);
  };
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-copy-target]');
    if (!btn) return;
    var src = document.querySelector(btn.getAttribute('data-copy-target'));
    if (!src) return;
    VL.copyText(src.textContent.trim()).then(function () { VL.flashCopied(btn, true); }, function () { VL.flashCopied(btn, false); });
  });

  /* ---------- Flash messages ---------- */
  function dismiss(flash) {
    flash.classList.add('is-leaving');
    setTimeout(function () { var box = flash.parentNode; flash.remove(); if (box && box.classList.contains('flashes') && !box.children.length) box.remove(); }, 240);
  }
  document.addEventListener('click', function (e) { var b = e.target.closest('.js-flash-close'); if (b) dismiss(b.closest('.flash')); });
  document.querySelectorAll('.flash[data-autohide="true"]').forEach(function (f) { setTimeout(function () { if (document.contains(f)) dismiss(f); }, 8000); });

  /* ---------- Tooltips (tap support for touch devices) ---------- */
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('.tip__btn');
    document.querySelectorAll('.tip.is-open').forEach(function (t) { if (!btn || t !== btn.parentNode) { t.classList.remove('is-open'); t.querySelector('.tip__btn').setAttribute('aria-expanded', 'false'); } });
    if (btn) { var open = btn.parentNode.classList.toggle('is-open'); btn.setAttribute('aria-expanded', open ? 'true' : 'false'); }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    document.querySelectorAll('.tip.is-open').forEach(function (t) { t.classList.remove('is-open'); t.querySelector('.tip__btn').setAttribute('aria-expanded', 'false'); });
  });

  /* ---------- Refresh links keep the current URL (and tab hash) ---------- */
  document.addEventListener('click', function (e) {
    var a = e.target.closest('.js-reload');
    if (a) { e.preventDefault(); location.reload(); }
  });

  /* ---------- Delete confirmation ---------- */
  var pendingForm = null;
  document.addEventListener('submit', function (e) {
    var form = e.target.closest ? e.target.closest('.js-delete-form') : null;
    if (!form) return;
    var dlg = document.getElementById('confirm-delete-dialog');
    var title = form.getAttribute('data-title') || 'This lecture';
    if (!dlg || typeof dlg.showModal !== 'function') { // fallback: native confirm
      if (!window.confirm('Delete "' + title + '"? This cannot be undone.')) e.preventDefault();
      return;
    }
    e.preventDefault();
    pendingForm = form;
    dlg.querySelector('.js-delete-name').textContent = title; // textContent: safe for untrusted titles
    VL.openDialog(dlg, form.querySelector('button[type="submit"]'));
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.js-delete-confirm')) return;
    var dlg = document.getElementById('confirm-delete-dialog');
    var form = pendingForm; pendingForm = null;
    if (!form) return;
    var btn = e.target.closest('.js-delete-confirm'); btn.disabled = true;
    HTMLFormElement.prototype.submit.call(form); // regular POST with the form's CSRF token
  });
  document.addEventListener('close', function (e) { if (e.target.id === 'confirm-delete-dialog') pendingForm = null; }, true);
})();
