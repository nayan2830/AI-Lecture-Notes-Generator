/* VideoLearn – dashboard: summary/transcript dialogs, search clear button, thumbnails, fullscreen preview. */
(function () {
  'use strict';
  var VL = window.VideoLearn;

  /* ----- Text dialog (summary + transcript). Content is set with textContent only. ----- */
  var dlg = document.getElementById('text-dialog');
  if (dlg) {
    var titleEl = document.getElementById('text-dialog-title');
    var subEl = document.getElementById('text-dialog-sub');
    var bodyEl = document.getElementById('text-dialog-body');
    var copyBtn = dlg.querySelector('.js-dialog-copy');
    var openText = function (heading, lectureTitle, text, emptyMsg, opener) {
      titleEl.textContent = heading;
      subEl.textContent = lectureTitle || '';
      var has = !!(text && text.trim());
      bodyEl.textContent = has ? text.trim() : emptyMsg;
      bodyEl.style.fontStyle = has ? '' : 'italic';
      copyBtn.disabled = !has;
      VL.openDialog(dlg, opener);
      var scroller = dlg.querySelector('.modal__body'); if (scroller) scroller.scrollTop = 0;
    };
    document.addEventListener('click', function (e) {
      var more = e.target.closest('.js-read-more');
      if (more) { openText('Summary', more.dataset.title, more.dataset.body, 'No summary available.', more); return; }
      var tr = e.target.closest('.js-show-transcript');
      if (tr) { e.preventDefault(); openText('Transcript', tr.dataset.title, tr.dataset.body, 'Transcript not available yet. It is created during processing.', tr); }
    });
    copyBtn.addEventListener('click', function () {
      VL.copyText(bodyEl.textContent).then(function () { VL.flashCopied(copyBtn, true); }, function () { VL.flashCopied(copyBtn, false); });
    });
  }

  /* ----- Search: clear-text button + Escape ----- */
  var form = document.querySelector('form.search');
  if (form) {
    var input = form.querySelector('input[name="q"]');
    var clear = form.querySelector('.search__clear');
    var sync = function () { clear.hidden = !input.value; };
    input.addEventListener('input', sync); sync();
    clear.addEventListener('click', function () {
      input.value = ''; sync(); input.focus();
      if (new URLSearchParams(location.search).get('q')) location.href = form.dataset.clearUrl; // leave an active search
    });
    input.addEventListener('keydown', function (e) { if (e.key === 'Escape' && input.value) { input.value = ''; sync(); } });
  }

  /* ----- Missing thumbnails: show fallback if the image fails to load ----- */
  function watchThumb(img) {
    var mark = function () { img.closest('.thumb').classList.add('thumb--missing'); };
    if (img.complete && img.naturalWidth === 0) mark(); else img.addEventListener('error', mark, { once: true });
  }
  document.querySelectorAll('.thumb__img').forEach(watchThumb);

  /* ----- Fullscreen preview: the <video> is only created when asked, so the page never preloads lecture files ----- */
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('.js-play-preview');
    if (!btn) return;
    var thumb = btn.closest('.thumb');
    if (thumb.querySelector('.thumb__video')) return;
    var video = document.createElement('video');
    video.className = 'thumb__video'; video.controls = true; video.playsInline = true; video.preload = 'metadata';
    video.src = btn.dataset.src;
    var msg = null;
    var cleanup = function () {
      video.pause(); video.remove(); if (msg) msg.remove(); btn.hidden = false;
      document.removeEventListener('fullscreenchange', onFs); document.removeEventListener('webkitfullscreenchange', onFs);
    };
    var onFs = function () { if (!document.fullscreenElement && !document.webkitFullscreenElement) cleanup(); };
    video.addEventListener('error', function () {
      if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();
      video.remove(); btn.hidden = false;
      msg = document.createElement('div'); msg.className = 'thumb__msg'; msg.setAttribute('role', 'alert');
      msg.textContent = 'Video unavailable or unsupported by this browser.'; thumb.appendChild(msg);
      setTimeout(function () { if (msg) msg.remove(); }, 6000);
    });
    thumb.appendChild(video); btn.hidden = true;
    var fs = video.requestFullscreen || video.webkitRequestFullscreen;
    var go = function () { var p = video.play(); if (p && p.catch) p.catch(function () { /* user can press play */ }); };
    if (fs) {
      document.addEventListener('fullscreenchange', onFs); document.addEventListener('webkitfullscreenchange', onFs);
      var r = fs.call(video); if (r && r.then) r.then(go, go); else go();
    } else if (video.webkitEnterFullscreen) { video.addEventListener('loadedmetadata', function () { try { video.webkitEnterFullscreen(); } catch (err) {} }); go(); }
    else go();
  });
})();
