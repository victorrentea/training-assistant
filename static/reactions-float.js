// Floating reactions: the reactions bar in an always-on-top mini window, so a participant
// sitting in the trainer's Zoom/Teams meeting keeps ☕ ❤️ 👍 🤔 🖥️ on screen without the
// Interact tab (Victor, 2026-12-11) — Zoom's own floating controls, for Interact.
//
// Document Picture-in-Picture (Chromium desktop, Chrome/Edge 116+): requestWindow() needs a
// user gesture, opens a window that floats over every other one and closes when the opener
// tab closes. The page's OWN bar element is moved into it, not copied: the buttons keep
// their listeners, which run in the opener window — same send functions, same endpoints,
// same rate limits, the A/B/C/D ticks and shares updating in place. Closing the window
// ('pagehide', whoever closes it) puts the bar back where it was.
//
// One panel per browser per session: a panel that opens tells the other tabs, and a tab
// whose panel belongs to the same session closes its own (the participant page and the
// host panel of one browser share a session). A tab that gives way to a newer one
// (static/tab-lease.js) closes its panel first, so the panel always belongs to the live tab.
var ReactionsFloat = (function () {
  'use strict';

  var CHANNEL = 'interact-float-panel';
  var _pip = null;          // the PiP window while it is open
  var _opening = false;
  var _bar = null, _home = null, _homeNext = null;
  var _opts = null;
  var _themeObserver = null;
  var _tabId = (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Math.random()).slice(2);
  var _channel = typeof BroadcastChannel === 'function' ? new BroadcastChannel(CHANNEL) : null;

  // Shown only where it can work and makes sense: the API exists (Chromium desktop) and the
  // pointer is a mouse — not a phone or a tablet, which have no floating windows anyway.
  function supported() {
    return 'documentPictureInPicture' in window &&
      !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
  }

  function isOpen() { return !!_pip; }

  // Does a panel of `mySessionId` close for the announcement `msg` from another tab?
  function closesFor(mySessionId, myTabId, msg) {
    return !!msg && msg.type === 'opened' && msg.tabId !== myTabId &&
      String(msg.sessionId || '').toLowerCase() === String(mySessionId || '').toLowerCase();
  }
  if (_channel) _channel.onmessage = function (e) {
    if (_pip && _opts && closesFor(_opts.sessionId, _tabId, e.data)) close();
  };

  // The window's size from the bar's shape (static/reactions-bar.css, html.rx-pip): a left
  // column of the bases and stand-alone buttons, a right column as tall as the longest stack,
  // plus room on the right for the A/B/C/D shares and on top for the heading.
  var HEADING_PX = 20;
  function _panelSize(bar, heading) {
    var cell = 41;  // 2.45rem button + the gap
    var left = bar.querySelectorAll(':scope > .emoji-group, :scope > button').length || 5;
    var right = 1;
    bar.querySelectorAll('.emoji-stack-list').forEach(function (list) {
      right = Math.max(right, list.querySelectorAll('.emoji-stack-btn').length);
    });
    var rows = Math.max(left + 0.4, right);  // + the separator's thin line
    return {
      width: Math.round(2 * cell + 7 + 12 + 104),
      height: Math.round(rows * cell + 12 + (heading ? HEADING_PX : 0)),
    };
  }

  // Each stylesheet of the page, into the PiP document (Chrome's recipe: the rules when they
  // are readable, a <link> to the same URL when the sheet is cross-origin).
  function _copyStyles(doc) {
    Array.prototype.forEach.call(document.styleSheets, function (sheet) {
      try {
        var css = Array.prototype.map.call(sheet.cssRules, function (r) { return r.cssText; }).join('\n');
        var style = doc.createElement('style');
        style.textContent = css;
        doc.head.appendChild(style);
      } catch (e) {
        if (!sheet.href) return;
        var link = doc.createElement('link');
        link.rel = 'stylesheet';
        link.href = sheet.href;
        if (sheet.media && sheet.media.mediaText) link.media = sheet.media.mediaText;
        doc.head.appendChild(link);
      }
    });
  }

  // html.dark / html.light (static/theme.js) follow the page, also when it changes meanwhile.
  function _mirrorTheme(doc) {
    var src = document.documentElement, dst = doc.documentElement;
    function sync() {
      dst.className = src.className;
      dst.classList.add('rx-pip');
      dst.style.colorScheme = src.style.colorScheme;
    }
    sync();
    _themeObserver = new MutationObserver(sync);
    _themeObserver.observe(src, { attributes: true, attributeFilter: ['class', 'style'] });
  }

  function _putBack() {
    if (!_bar) return;
    // Back in the page's bar, no stack stays open over its base.
    if (typeof _openEmojiGroup !== 'undefined' && _openEmojiGroup) _closeEmojiStack(_openEmojiGroup);
    var next = _homeNext && _homeNext.parentNode === _home ? _homeNext : null;
    if (_home) _home.insertBefore(_bar, next);
    _bar = _home = _homeNext = null;
  }

  function _onClosed() {
    if (!_pip) return;  // already handled (close() and then 'pagehide')
    if (_themeObserver) { _themeObserver.disconnect(); _themeObserver = null; }
    _putBack();
    _pip = null;
    var opts = _opts;
    if (opts && typeof opts.onChange === 'function') opts.onChange(false);
  }

  // opts: { bar, sessionId, title, heading, onChange(open) }; `heading` is the small line on
  // top of the window (none when left out). Call it from a click: the browser refuses a PiP
  // window without a user gesture.
  async function open(opts) {
    if (_pip || _opening || !supported() || !opts || !opts.bar) return null;
    _opening = true;
    try {
      var size = _panelSize(opts.bar, opts.heading);
      var win = await window.documentPictureInPicture.requestWindow({ width: size.width, height: size.height });
      _opts = opts;
      _pip = win;
      var doc = win.document;
      doc.title = opts.title || 'Interact reactions';
      _copyStyles(doc);
      _mirrorTheme(doc);
      _bar = opts.bar;
      _home = _bar.parentNode;
      _homeNext = _bar.nextSibling;
      if (opts.heading) {
        var h = doc.createElement('div');
        h.className = 'rx-pip-heading';
        h.textContent = opts.heading;
        doc.body.appendChild(h);
      }
      doc.body.appendChild(_bar);
      // The right column starts on the first chapter's stack, not empty.
      var first = _bar.querySelector('.emoji-group.has-stack');
      if (first && typeof _openEmojiGroup !== 'undefined' && !_openEmojiGroup) _openEmojiStack(first);
      win.addEventListener('pagehide', _onClosed, { once: true });
      if (_channel) _channel.postMessage({ type: 'opened', sessionId: opts.sessionId, tabId: _tabId });
      if (typeof opts.onChange === 'function') opts.onChange(true);
      return win;
    } catch (e) {
      console.warn('[reactions-float] could not open the floating window', e);
      return null;
    } finally {
      _opening = false;
    }
  }

  function close() {
    if (!_pip) return;
    var win = _pip;
    try { win.close(); } catch (e) {}
    // 'pagehide' puts the bar back; if the window was already gone, do it here.
    if (_pip === win && win.closed) _onClosed();
  }

  function toggle(opts) {
    if (_pip) { close(); return Promise.resolve(null); }
    return open(opts);
  }

  return { supported: supported, isOpen: isOpen, open: open, close: close, toggle: toggle, closesFor: closesFor };
})();
