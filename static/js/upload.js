/* VideoLearn – upload page: working drag & drop, client-side validation (server remains authoritative). */
(function () {
  'use strict';
  var form = document.getElementById('upload-form');
  if (!form) return;
  form.noValidate = true; // we show our own messages; the browser's built-in validation stays active without JS
  var ALLOWED = ['mp4', 'mov', 'avi', 'mkv', 'm4v'];
  var maxMb = parseInt(form.dataset.maxMb, 10) || 500;
  var maxBytes = maxMb * 1024 * 1024;

  var $ = function (id) { return document.getElementById(id); };
  var title = $('title'), titleErr = $('title-error'), input = $('video'), zone = $('dropzone'), vErr = $('video-error');
  var card = $('file-card'), nameEl = $('file-name'), sizeEl = $('file-size'), warn = $('file-warning');
  var submitBtn = $('submit-btn'), cancel = $('cancel-link'), status = $('upload-status');
  var submitting = false;

  function fmt(bytes) {
    if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(2) + ' GiB';
    if (bytes >= 1048576) return (bytes / 1048576).toFixed(1) + ' MiB';
    return Math.max(1, Math.round(bytes / 1024)) + ' KiB';
  }
  function ext(name) { var i = name.lastIndexOf('.'); return i < 0 ? '' : name.slice(i + 1).toLowerCase(); }
  function show(el, msg) { el.textContent = msg; el.hidden = !msg; }
  function setVideoError(msg) { show(vErr, msg); zone.classList.toggle('is-invalid', !!msg); input.setAttribute('aria-invalid', msg ? 'true' : 'false'); }
  function setTitleError(msg) { show(titleErr, msg); title.setAttribute('aria-invalid', msg ? 'true' : 'false'); }

  /* Returns an error string for the current file, or '' when acceptable. Also updates the soft warning. */
  function checkFile(file) {
    show(warn, '');
    if (!file) return 'Please choose a lecture video.';
    if (ALLOWED.indexOf(ext(file.name)) < 0) return 'Unsupported file type. Use MP4, MOV, AVI, MKV or M4V.';
    if (file.size <= 0) return 'This file is empty.';
    if (file.size >= maxBytes) return 'This file (' + fmt(file.size) + ') is larger than the ' + maxMb + ' MiB request limit.';
    if (file.size > maxBytes * 0.97) show(warn, 'This file is close to the ' + maxMb + ' MiB request limit. Form overhead counts towards the limit, so the server may still reject it.');
    return '';
  }
  function renderFile() {
    var f = input.files && input.files[0];
    if (!f) { card.hidden = true; zone.hidden = false; return; }
    nameEl.textContent = f.name; sizeEl.textContent = fmt(f.size) + ' · ' + (ext(f.name) || 'unknown').toUpperCase();
    card.hidden = false; zone.hidden = true;
  }
  function validateFile() {
    var f = input.files && input.files[0];
    var err = checkFile(f);
    setVideoError(f ? err : '');
    if (err && f) { clearFile(true); setVideoError(err); return false; } // reject unusable files so they are never submitted
    renderFile();
    return !err;
  }
  function clearFile(keepError) {
    input.value = ''; card.hidden = true; zone.hidden = false; show(warn, '');
    if (!keepError) setVideoError('');
  }

  input.addEventListener('change', validateFile);
  $('file-remove').addEventListener('click', function () { clearFile(); input.focus(); });
  $('file-replace').addEventListener('click', function () { zone.hidden = false; input.click(); });

  /* Drag & drop – assigns the dropped file to the real <input name="video"> so it is submitted with the form. */
  ['dragenter', 'dragover'].forEach(function (t) { zone.addEventListener(t, function (e) { e.preventDefault(); zone.classList.add('is-dragover'); }); });
  ['dragleave', 'dragend'].forEach(function (t) { zone.addEventListener(t, function () { zone.classList.remove('is-dragover'); }); });
  zone.addEventListener('drop', function (e) {
    e.preventDefault(); zone.classList.remove('is-dragover');
    var files = e.dataTransfer && e.dataTransfer.files;
    if (!files || !files.length) return;
    if (typeof DataTransfer === 'undefined') { setVideoError('Drag & drop is not supported by this browser. Please use Browse Files.'); return; }
    var dt = new DataTransfer(); dt.items.add(files[0]);
    input.files = dt.files;
    validateFile();
    if (files.length > 1 && input.files.length) show(warn, 'Only one video can be uploaded at a time. Using “' + files[0].name + '”.');
  });
  // Dropping a file elsewhere on the page would make the browser navigate away from the form.
  ['dragover', 'drop'].forEach(function (t) { window.addEventListener(t, function (e) { if (!zone.contains(e.target)) e.preventDefault(); }); });

  title.addEventListener('input', function () { if (title.value.trim()) setTitleError(''); });

  form.addEventListener('submit', function (e) {
    if (submitting) { e.preventDefault(); return; } // duplicate submission prevention
    var problems = 0;
    var t = title.value.trim();
    if (!t) { setTitleError('Please enter a lecture title.'); problems++; }
    else if (t.length > 200) { setTitleError('The title must be 200 characters or fewer.'); problems++; }
    else setTitleError('');
    var f = input.files && input.files[0];
    var err = checkFile(f);
    if (err) { setVideoError(err); problems++; } else setVideoError('');
    if (problems) {
      e.preventDefault();
      (title.getAttribute('aria-invalid') === 'true' ? title : input).focus();
      return;
    }
    submitting = true;
    submitBtn.disabled = true; submitBtn.querySelector('span').textContent = 'Uploading…';
    cancel.setAttribute('aria-disabled', 'true'); cancel.style.pointerEvents = 'none'; cancel.style.opacity = '.5';
    status.hidden = false;
  });

  // Returning with the browser's Back button must not leave the form stuck in the "uploading" state.
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    submitting = false; submitBtn.disabled = false; submitBtn.querySelector('span').textContent = 'Upload & Generate';
    cancel.removeAttribute('aria-disabled'); cancel.style.pointerEvents = ''; cancel.style.opacity = ''; status.hidden = true;
    renderFile();
  });
})();
