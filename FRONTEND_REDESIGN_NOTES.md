# VideoLearn – Liquid Glass frontend: integration notes

Copy these into your existing project, preserving paths (overwrite `templates/layout.html`, `index.html`, `upload.html`, `video.html`):

    templates/layout.html  index.html  upload.html  video.html  _components.html  _icons.html
    static/css/style.css
    static/js/main.js  dashboard.js  upload.js  study.js
    static/images/logo.svg  favicon.svg

No backend file is changed. Run as before with `python app.py`.

External dependency (unchanged in purpose): MathJax 3.2.2 (`tex-svg.js`) from jsDelivr, loaded only on the study page.
The old GitHub-markdown CSS CDN link is no longer used. If MathJax cannot load, formulas remain visible as plain `$...$` text.

Design tokens (colours, radii, blur, spacing, motion) are CSS custom properties at the top of `static/css/style.css`.
Theme preference is stored in `localStorage` under `videolearn-theme`.
