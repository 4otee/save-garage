// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// Display: the theme (Dark, Light, or System, which follows the operating system) and the size of the interface text
// (100% to 200%), chosen from the Display button in the top bar (ui/appearance.css holds the light colours and the
// sizes). Light goes on <html> as data-theme="light" and a larger size as data-text-size="125" ... "200"; Dark and 100%
// set nothing, so the page looks exactly as it did before unless something is chosen. The choices are kept in this
// browser's localStorage, as the language and the colour-vision set are (save-garage-theme, save-garage-text-size).
// Reset to default forgets both. Only Save Garage's own colours change: game colours (paint, liveries, clothing and
// hair swatches, the 3D models, the map art) are drawn from the game's own values, which the light theme doesn't touch.
// This file runs in <head>, before the page is drawn, so a chosen theme and size show from the first frame (no flash of
// the dark page before a light one). Like the other scripts the page loads at start it uses no lookbehind and no class
// static blocks (tests/test_boot_check_157.py).
(function () {
  var THEME_KEY = 'save-garage-theme';
  var SIZE_KEY = 'save-garage-text-size';
  var THEMES = ['dark', 'light', 'system'];
  var SIZES = ['100', '125', '150', '175', '200'];
  var THEME_NAMES = {'dark': 'Dark', 'light': 'Light', 'system': 'System'};
  var THEME_DESCS = {
    'dark': 'The standard Save Garage look, with night colours.',
    'light': 'Off-white backgrounds and dark text, for bright rooms.',
    'system': 'Follows your system’s light or dark setting.'
  };
  // the page's own colour behind the browser's parts (scroll bars, the address bar on phones), as tokens.css's --sg-bg
  var META = {'dark': {scheme: 'dark', color: '#100f27'}, 'light': {scheme: 'light', color: '#f7f4f1'}};
  var root = document.documentElement;
  var memory = {};            // the choices when this browser keeps nothing (private windows, storage turned off)
  var storageOk = true;
  var lightQuery = null;
  try { lightQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null; } catch (e) { lightQuery = null; }

  // the kept value under key, or null for none. Anything else found there (an old or damaged value) is removed, so it
  // can't come back on the next start.
  function kept(key, valid) {
    if (!storageOk) return memory[key] || null;
    var v;
    try { v = window.localStorage.getItem(key); } catch (e) { storageOk = false; return memory[key] || null; }
    if (v == null) return null;
    if (typeof v === 'string' && valid.indexOf(v) >= 0) return v;
    try { window.localStorage.removeItem(key); } catch (e) { /* storage refused: the value is ignored all the same */ }
    return null;
  }
  function keep(key, v) {
    memory[key] = v;
    if (!storageOk) return;
    try {
      if (v == null) window.localStorage.removeItem(key); else window.localStorage.setItem(key, v);
    } catch (e) { storageOk = false; }
  }
  var systemIsLight = function () { return !!(lightQuery && lightQuery.matches); };
  // what is in use: the theme chosen (dark when nothing is), the theme shown (dark or light), and the text size
  function current() {
    var theme = kept(THEME_KEY, THEMES) || 'dark';
    var shown = theme === 'system' ? (systemIsLight() ? 'light' : 'dark') : theme;
    return {theme: theme, shown: shown, size: kept(SIZE_KEY, SIZES) || '100'};
  }
  function setMeta(name, content) {
    var m = document.querySelector('meta[name="' + name + '"]');
    if (m && m.getAttribute('content') !== content) m.setAttribute('content', content);
  }
  function apply() {
    var c = current();
    if (c.shown === 'light') root.setAttribute('data-theme', 'light'); else root.removeAttribute('data-theme');
    if (c.size === '100') root.removeAttribute('data-text-size'); else root.setAttribute('data-text-size', c.size);
    setMeta('color-scheme', META[c.shown].scheme);
    setMeta('theme-color', META[c.shown].color);
    sync();
    return c;
  }
  function chooseTheme(v) {
    if (THEMES.indexOf(v) < 0) return current();
    keep(THEME_KEY, v);
    return apply();
  }
  function chooseSize(v) {
    v = String(v);
    if (SIZES.indexOf(v) < 0) return current();
    keep(SIZE_KEY, v);
    return apply();
  }
  function reset() {
    keep(THEME_KEY, null);
    keep(SIZE_KEY, null);
    return apply();
  }

  apply();                    // now, before the page is drawn
  if (lightQuery) {           // the system switches between light and dark while the page is open
    var onSystem = function () { if (current().theme === 'system') apply(); };
    if (lightQuery.addEventListener) lightQuery.addEventListener('change', onSystem);
    else if (lightQuery.addListener) lightQuery.addListener(onSystem);
  }
  // another tab of Save Garage changed it
  window.addEventListener('storage', function (e) { if (e.key === THEME_KEY || e.key === SIZE_KEY || e.key === null) apply(); });

  // ------------------------------------------------------------ the Display dialog
  var dlg = null, from = null;
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function themeOption(v, on) {
    var id = 'ap-theme-' + v;
    return '<label class="cv-opt ap-opt" for="' + id + '">' +
      '<input class="sg-radio" type="radio" name="ap-theme" id="' + id + '" value="' + v + '"' + (on ? ' checked' : '') +
      ' aria-describedby="' + id + '-desc">' +
      '<span class="cv-opt-name">' + esc(THEME_NAMES[v]) + '</span>' +
      '<span class="ap-preview" data-theme-preview="' + v + '" aria-hidden="true"><i></i><i></i></span>' +
      '<span class="cv-opt-desc" id="' + id + '-desc">' + esc(THEME_DESCS[v]) + '</span>' +
      '</label>';
  }
  function sizeOption(v, on) {
    var id = 'ap-size-' + v;
    return '<label class="ap-size" for="' + id + '">' +
      '<input class="sg-radio" type="radio" name="ap-size" id="' + id + '" value="' + v + '"' + (on ? ' checked' : '') + '>' +
      '<span class="ap-size-name" data-no-i18n>' + v + '%</span>' +
      (v === '100' ? '<span class="ap-tag">Default</span>' : '') +
      '</label>';
  }
  function systemNote(c) { return systemIsLight() ? 'Your system is set to light right now.' : 'Your system is set to dark right now.'; }
  function body() {
    var c = current();
    return '<div class="dialog-box">' +
      '<h2 id="ap-title" tabindex="-1">Display</h2>' +
      '<p class="cv-lead" id="ap-lead">Choose the theme and text size that are easiest for you to read. Game colours such as paint, liveries and clothing always look as they do in the game. Your choices are kept on this computer.</p>' +
      '<fieldset class="cv-opts ap-themes"><legend>Theme</legend>' +
      THEMES.map(function (v) { return themeOption(v, v === c.theme); }).join('') +
      '</fieldset>' +
      '<p class="cv-system" id="ap-system"' + (c.theme === 'system' ? '' : ' hidden') + '>' + esc(systemNote(c)) + '</p>' +
      '<fieldset class="cv-opts ap-sizes" aria-describedby="ap-size-note"><legend>Text size</legend>' +
      '<div class="ap-size-row">' + SIZES.map(function (v) { return sizeOption(v, v === c.size); }).join('') + '</div>' +
      '</fieldset>' +
      '<p class="cv-note" id="ap-size-note">Larger text makes buttons and fields larger too. Long lines wrap instead of being cut off.</p>' +
      '<p class="vh" id="ap-status" role="status" aria-live="polite"></p>' +
      '<div class="dialog-actions">' +
      '<button class="btn" type="button" id="ap-reset">Reset to default</button>' +
      '<button class="btn" type="button" id="ap-close">Close</button>' +
      '</div></div>';
  }
  // the dialog's controls agree with what is in use (it can change from another tab or the system)
  function sync() {
    if (!dlg) return;
    var c = current();
    var i, radios = dlg.querySelectorAll('input[name="ap-theme"]');
    for (i = 0; i < radios.length; i++) radios[i].checked = radios[i].value === c.theme;
    radios = dlg.querySelectorAll('input[name="ap-size"]');
    for (i = 0; i < radios.length; i++) radios[i].checked = radios[i].value === c.size;
    var sys = dlg.querySelector('#ap-system');
    if (sys) {
      sys.hidden = c.theme !== 'system';
      var t = systemNote(c);
      if (sys.getAttribute('data-en') !== t) { sys.setAttribute('data-en', t); sys.textContent = t; }
    }
  }
  function say(text) {
    var st = dlg && dlg.querySelector('#ap-status');
    if (!st) return;
    st.textContent = '';                    // a new text each time, so the same choice said twice is still read out
    setTimeout(function () { st.textContent = text; }, 30);
  }
  // Tab and Shift+Tab go round the dialog: the checked theme, the checked size, Reset, Close
  function stops() {
    var out = [];
    var names = ['ap-theme', 'ap-size'];
    for (var n = 0; n < names.length; n++) {
      var on = dlg.querySelector('input[name="' + names[n] + '"]:checked') || dlg.querySelector('input[name="' + names[n] + '"]');
      if (on) out.push(on);
    }
    var btns = dlg.querySelectorAll('button:not(:disabled)');
    for (var i = 0; i < btns.length; i++) out.push(btns[i]);
    return out;
  }
  function close() { if (dlg) dlg.close(); }
  // the dialog's end: gone from the page, and the keyboard back where it was. Once only (see ui/colour-vision.js).
  function finish(d) {
    if (d !== dlg) return;
    var back = from;
    from = null; dlg = null;
    d.remove();
    if (back && back.isConnected) back.focus({preventScroll: true});
  }
  function open(opener) {
    if (dlg && dlg.open) return;
    if (dlg) finish(dlg);
    from = opener || (document.activeElement !== document.body ? document.activeElement : null);
    var d = dlg = document.createElement('dialog');
    d.className = 'dialog cv-dlg ap-dlg';
    d.id = 'ap-dialog';
    d.setAttribute('aria-labelledby', 'ap-title');
    d.setAttribute('aria-describedby', 'ap-lead');
    d.innerHTML = body();
    d.addEventListener('change', function (e) {
      var t = e.target;
      if (!t || !t.checked) return;
      if (t.name === 'ap-theme') say(THEME_NAMES[chooseTheme(t.value).theme]);
      else if (t.name === 'ap-size') say(chooseSize(t.value).size + '%');
    });
    d.addEventListener('click', function (e) {
      if (e.target === d) { close(); return; }                    // the backdrop
      var b = e.target.closest ? e.target.closest('button') : null;
      if (!b) return;
      if (b.id === 'ap-close') close();
      else if (b.id === 'ap-reset') { reset(); say('Reset to default'); }
    });
    d.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { e.stopPropagation(); return; }   // closes this dialog only, not a view behind it
      if (e.key !== 'Tab') return;
      var s = stops();
      if (!s.length) return;
      var i = s.indexOf(document.activeElement);
      if (i < 0) return;
      // between the stops by hand: the browser's own order would visit every radio of a group that has none checked
      var next = e.shiftKey ? (i === 0 ? s.length - 1 : i - 1) : (i === s.length - 1 ? 0 : i + 1);
      e.preventDefault();
      s[next].focus();
    });
    d.addEventListener('close', function () { finish(d); });
    document.body.appendChild(d);
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
    var first = d.querySelector('input[name="ap-theme"]:checked');
    if (first) first.focus();
  }

  function start() {
    var pill = document.getElementById('ap-pill');
    if (pill) pill.addEventListener('click', function () { open(pill); });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();

  // for the tests and for other scripts: the choices, what is in use, and choosing
  window.SGAppearance = {
    THEME_KEY: THEME_KEY,
    SIZE_KEY: SIZE_KEY,
    THEMES: THEMES.slice(),
    SIZES: SIZES.slice(),
    current: current,
    chooseTheme: chooseTheme,
    chooseSize: chooseSize,
    reset: reset,
    open: open,
    close: close
  };
})();
