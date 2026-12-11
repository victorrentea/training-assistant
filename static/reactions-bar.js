// The reactions bar (☕ ❤️ 👍 🤔 + 🖥️, each base with the stack of related emoji that opens
// above it, and the A/B/C/D vote in the 👍 stack), shared by the participant page and the
// host panel's floating reactions window (static/reactions-float.js). Moved out of
// participant.html verbatim (2026-12-11) so both pages run the same code instead of a fork.
//
// The catalog is NOT here: the daemon sends it (daemon/emoji/catalog.py is the single source
// of truth). The page wires in where a reaction goes and who sends it, through ReactionsBar:
//   post(path, body)    POST to the emoji API ('reaction' or 'abcd'); returns the fetch
//                       promise, or null when the page cannot send yet;
//   beforeSend(emoji, btn)  page-specific side effects of a tap;
//   onThrottled()       the daemon answered 429.
// Every function stays a global with its old name, so the rest of participant.html calls it
// exactly as before.
var ReactionsBar = {
  post: function () { return null; },
  beforeSend: function () {},
  onThrottled: function () {},
};

// The bar element. Looked up once and then held by reference: while the reactions float in
// a Document Picture-in-Picture window the bar lives in THAT document, where
// document.getElementById would no longer find it. A page without the markup (the host
// panel) gets a detached bar of the same shape.
var _emojiBarNode = null;
function _emojiBarEl() {
  if (_emojiBarNode) return _emojiBarNode;
  _emojiBarNode = document.getElementById('emoji-main-bar');
  if (!_emojiBarNode) {
    _emojiBarNode = document.createElement('div');
    _emojiBarNode.id = 'emoji-main-bar';
    _emojiBarNode.className = 'flex items-center gap-2 p-2 whisper-shadow rounded-full emoji-bar-surface';
    var sep = document.createElement('div');
    sep.id = 'emoji-tv-sep';
    sep.className = 'w-[1px] h-6 bg-outline-variant opacity-20';
    _emojiBarNode.appendChild(sep);
  }
  return _emojiBarNode;
}

// Shared reaction-button styling — one look for the bar, the stacks and the bell.
var EMOJI_BTN_CLASS = 'emoji-btn w-[3.25rem] h-[3.25rem] flex items-center justify-center rounded-full text-[1.625rem]';
// Reaction buttons use the shared tooltip component (static/tooltip.js);
// this only sets the attribute it reads, plus an aria-label for a11y.
function applyEmojiTip(btn, text) {
  btn.dataset.tip = text || '';
  if (text) btn.setAttribute('aria-label', text);
}
// Split the catalog into bar groups — a base emoji plus the stack of related
// ones that opens above it — and the stand-alone signals. Stack order is
// catalog order, first entry closest to the base. Unknown sections and stacked
// entries whose base is missing are dropped rather than guessed at.
function _emojiGroups(catalog) {
  var groups = [], byBase = {}, signals = [];
  catalog.forEach(function(def) {
    if (!def || !def.emoji) return;
    if (def.section === 'primary') {
      var g = { base: def, stack: [] };
      groups.push(g);
      byBase[def.emoji] = g;
    } else if (def.section === 'signal') {
      signals.push(def);
    }
  });
  catalog.forEach(function(def) {
    if (def && def.emoji && def.section === 'stacked' && byBase[def.stack_of]) byBase[def.stack_of].stack.push(def);
  });
  return { groups: groups, signals: signals };
}
// Which stacked emoji is under the finger? Forgiving on purpose: a finger is
// wider than the column, so anywhere in a widened band over the stack counts
// and the button nearest in height wins. Returns its index, or -1 (= release
// there cancels). `rects` are the stack buttons' client rects.
function _emojiStackHit(rects, x, y) {
  if (!rects || !rects.length) return -1;
  var SLACK_X = 24, SLACK_TOP = 24, SLACK_BOTTOM = 4;
  var top = Infinity, bottom = -Infinity, left = Infinity, right = -Infinity;
  rects.forEach(function(r) {
    top = Math.min(top, r.top); bottom = Math.max(bottom, r.bottom);
    left = Math.min(left, r.left); right = Math.max(right, r.right);
  });
  if (x < left - SLACK_X || x > right + SLACK_X || y < top - SLACK_TOP || y > bottom + SLACK_BOTTOM) return -1;
  var best = -1, bestDist = Infinity;
  rects.forEach(function(r, i) {
    var d = Math.abs(y - (r.top + r.bottom) / 2);
    if (d < bestDist) { bestDist = d; best = i; }
  });
  return best;
}

function sendEmoji(emoji, btn) {
  // A letter of the A/B/C/D vote is a tick: a second tap unticks it, without a reaction.
  if (ABCD_LETTERS.indexOf(emoji) >= 0 && !_toggleAbcd(emoji)) return;
  ReactionsBar.beforeSend(emoji, btn);
  if (typeof showDesktopEmojiFloat === 'function') showDesktopEmojiFloat(emoji, btn);
  var sent = ReactionsBar.post('reaction', { emoji: emoji });
  if (!sent) return;
  sent.then(function(r) {
    if (r.status === 429) ReactionsBar.onThrottled();
  }).catch(function(e) { console.error('emoji send failed', e); });
}
// The A/B/C/D vote in the 👍 stack (Victor, 2026-12-02): a tap ticks a letter (a green ✓ on it, several
// allowed), a second tap unticks it; next to each letter, the share of voters who ticked it — "50% of 20👥".
// Everything clears when the daemon's 5-minute idle reset is due.
var ABCD_LETTERS = ['🇦', '🇧', '🇨', '🇩'];
var _abcdPoll = null, _abcdPollTimer = null, _abcdMine = {};
function _applyAbcdPoll(poll) {
  clearTimeout(_abcdPollTimer);
  _abcdPoll = poll && poll.voters ? poll : null;
  if (_abcdPoll) _abcdPollTimer = setTimeout(function () { _abcdPoll = null; _abcdMine = {}; _renderAbcdPoll(); }, Math.max(1, _abcdPoll.resets_in_s) * 1000);
  _renderAbcdPoll();
}
function _applyMyAbcd(letters) {
  _abcdMine = {};
  (letters || []).forEach(function (l) { _abcdMine[l] = true; });
  _renderAbcdPoll();
}
// Ticks or unticks; true when it was a tick (the caller then also sends it as a reaction).
function _toggleAbcd(letter) {
  var on = !_abcdMine[letter];
  if (on) _abcdMine[letter] = true; else delete _abcdMine[letter];
  _renderAbcdPoll();
  var sent = ReactionsBar.post('abcd', { letter: letter, on: on });
  if (sent) sent.catch(function () { /* the next broadcast reconciles */ });
  return on;
}
function _renderAbcdPoll() {
  ABCD_LETTERS.forEach(function (letter) {
    var btn = _emojiBarEl().querySelector('.emoji-stack-btn[data-emoji="' + letter + '"]');
    if (!btn) return;
    btn.classList.toggle('abcd-ticked', !!_abcdMine[letter]);
    btn.setAttribute('aria-pressed', _abcdMine[letter] ? 'true' : 'false');
    var list = btn.parentNode, label = list.querySelector('.abcd-pct[data-emoji="' + letter + '"]');
    var n = _abcdPoll ? (_abcdPoll.counts[letter] || 0) : null;
    if (n === null) { if (label) label.remove(); return; }
    if (!label) {
      // Beside the button, not inside it: the button's hover look would cover the label too.
      label = list.ownerDocument.createElement('span');
      label.className = 'abcd-pct';
      label.dataset.emoji = letter;
      list.appendChild(label);
    }
    label.textContent = Math.round(100 * n / _abcdPoll.voters) + '% of ' + _abcdPoll.voters + '👥';
    label.style.top = (btn.offsetTop + btn.offsetHeight / 2) + 'px';
  });
}

// Build the reaction bar from the daemon's emoji catalog (the single source of
// truth — there is deliberately no hardcoded emoji list here). Runs once; the
// catalog is static for the life of the page.
function renderEmojiBar(catalog) {
  if (window._emojiBarRendered || !Array.isArray(catalog) || !catalog.length) return;
  window._emojiBarRendered = true;
  var bar = _emojiBarEl();
  var tvSep = bar.querySelector('#emoji-tv-sep');
  var parts = _emojiGroups(catalog);
  parts.groups.forEach(function(g) {
    var group = document.createElement('div');
    group.className = 'emoji-group' + (g.stack.length ? ' has-stack' : '');
    var base = document.createElement('button');
    base.type = 'button';
    base.className = EMOJI_BTN_CLASS + ' emoji-base';
    base.dataset.emoji = g.base.emoji;
    base.textContent = g.base.emoji;
    applyEmojiTip(base, g.base.title || '');
    group.appendChild(base);
    if (g.stack.length) {
      // Above the base the tooltip would cover the stack: show it to the side.
      base.dataset.tipSide = '';
      base.setAttribute('aria-haspopup', 'true');
      base.setAttribute('aria-expanded', 'false');
      var stack = document.createElement('div');
      stack.className = 'emoji-stack';
      var list = document.createElement('div');
      list.className = 'emoji-stack-list whisper-shadow emoji-bar-surface';
      g.stack.forEach(function(def) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = EMOJI_BTN_CLASS + ' emoji-stack-btn' + (ABCD_LETTERS.indexOf(def.emoji) >= 0 ? ' abcd-btn' : '');
        b.dataset.emoji = def.emoji;
        b.dataset.tipSide = '';
        b.textContent = def.emoji;
        applyEmojiTip(b, def.title || '');
        list.appendChild(b);
      });
      stack.appendChild(list);
      group.appendChild(stack);
    }
    bar.insertBefore(group, tvSep);
    _wireEmojiGroup(group);
  });
  parts.signals.forEach(function(def) {
    // Composite glyph (e.g. 🖥️ with a small ❌ badge); sends the plain emoji.
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = EMOJI_BTN_CLASS;
    applyEmojiTip(btn, def.title || '');
    btn.dataset.emoji = def.emoji;
    btn.addEventListener('click', function() { sendEmoji(btn.dataset.emoji, btn); });
    var wrap = document.createElement('span');
    wrap.style.cssText = 'position:relative;display:inline-block;';
    wrap.textContent = def.emoji;
    if (def.badge) {
      var badge = document.createElement('span');
      badge.style.cssText = 'position:absolute;font-size:0.55em;top:50%;left:50%;transform:translate(-50%,-50%);line-height:1;pointer-events:none;';
      badge.textContent = def.badge;
      wrap.appendChild(badge);
    }
    btn.appendChild(wrap);
    bar.appendChild(btn);
  });
  _renderAbcdPoll();  // a rebuilt stack gets its A/B/C/D shares back
}
// ── Emoji stacks: hover (mouse) / press-and-hold-and-slide (touch) ─────────────
var EMOJI_HOLD_MS = 300;          // touch: holding this long opens the stack
var EMOJI_HOVER_GRACE_MS = 220;   // mouse: crossing the gap to the stack keeps it open
var EMOJI_TAP_SLOP_PX = 12;       // touch: a finger drifting further is not a tap
var EMOJI_SWITCH_INTENT_MS = 90;  // floating window: hovering another base this long switches the stack
function _inFloatingWindow(el) { return el.ownerDocument.documentElement.classList.contains('rx-pip'); }
var _openEmojiGroup = null;
// A touch press is handled entirely by the pointer handlers below; the click the
// browser synthesises after it must not send a second emoji.
var _emojiClickBlockedUntil = 0;
function _emojiClickBlocked() { return Date.now() < _emojiClickBlockedUntil; }
function _openEmojiStack(group) {
  if (_openEmojiGroup && _openEmojiGroup !== group) _closeEmojiStack(_openEmojiGroup);
  clearTimeout(group._closeTimer);
  group.classList.add('stack-open');
  group.querySelector('.emoji-base').setAttribute('aria-expanded', 'true');
  _openEmojiGroup = group;
}
function _closeEmojiStack(group) {
  clearTimeout(group._closeTimer);
  group.classList.remove('stack-open');
  group.querySelector('.emoji-base').setAttribute('aria-expanded', 'false');
  _setEmojiStackTarget(group, null);
  if (_openEmojiGroup === group) _openEmojiGroup = null;
}
function _setEmojiStackTarget(group, btn) {
  if (group._stackTarget === btn) return;
  if (group._stackTarget) group._stackTarget.classList.remove('is-target');
  group._stackTarget = btn || null;
  if (btn) btn.classList.add('is-target');
}
function _wireEmojiGroup(group) {
  var base = group.querySelector('.emoji-base');
  var stackBtns = Array.prototype.slice.call(group.querySelectorAll('.emoji-stack-btn'));
  var hasStack = stackBtns.length > 0;

  // Mouse + keyboard: a click sends whatever was clicked.
  base.addEventListener('click', function() {
    if (_emojiClickBlocked()) return;
    sendEmoji(base.dataset.emoji, base);
  });
  stackBtns.forEach(function(b) {
    b.addEventListener('click', function() {
      if (_emojiClickBlocked()) return;
      sendEmoji(b.dataset.emoji, b);
    });
  });

  if (hasStack) {
    // Mouse: hovering the base (or the open stack — it is a child of the group)
    // shows the stack; leaving hides it after a short grace, like a menu.
    // In the floating window (html.rx-pip, static/reactions-float.js) the stack shows in a
    // column beside the bases and stays until another base is hovered; a short pause before
    // switching lets the mouse cut across a neighbour's base on its way to the stack.
    group.addEventListener('pointerenter', function(e) {
      if (e.pointerType !== 'mouse') return;
      clearTimeout(group._openTimer);
      if (_inFloatingWindow(group) && _openEmojiGroup && _openEmojiGroup !== group) {
        group._openTimer = setTimeout(function() { _openEmojiStack(group); }, EMOJI_SWITCH_INTENT_MS);
      } else {
        _openEmojiStack(group);
      }
    });
    group.addEventListener('pointerleave', function(e) {
      if (e.pointerType !== 'mouse') return;
      clearTimeout(group._openTimer);
      if (_inFloatingWindow(group)) return;
      clearTimeout(group._closeTimer);
      group._closeTimer = setTimeout(function() { _closeEmojiStack(group); }, EMOJI_HOVER_GRACE_MS);
    });
    // Keyboard: tabbing onto the base opens its stack so Tab can walk into it.
    // Only for visible focus — a tap focuses the button too, and must not open it.
    group.addEventListener('focusin', function(e) {
      var t = e.target;
      if (t && t.matches && t.matches(':focus-visible')) _openEmojiStack(group);
    });
    group.addEventListener('focusout', function(e) {
      if (_inFloatingWindow(group)) return;
      if (!group.contains(e.relatedTarget) && !group.matches(':hover')) _closeEmojiStack(group);
    });
  }

  // Touch / pen: quick tap sends the base; press-and-hold opens the stack, the
  // finger slides up over it (the emoji under it grows), and releasing sends
  // that one — releasing anywhere else cancels. Like an iOS accent picker.
  function beginHold(press) {
    if (press.holding || group._press !== press) return;
    press.holding = true;
    clearTimeout(press.timer);
    _openEmojiStack(group);
    try { if (navigator.vibrate) navigator.vibrate(8); } catch (_) {}
  }
  function endPress(e, cancel) {
    var press = group._press;
    if (!press || press.id !== e.pointerId) return;
    group._press = null;
    clearTimeout(press.timer);
    _emojiClickBlockedUntil = Date.now() + 700;
    if (press.holding) {
      var target = cancel ? null : group._stackTarget;
      if (target) sendEmoji(target.dataset.emoji, target);
      _closeEmojiStack(group);
    } else if (!cancel && !press.moved) {
      sendEmoji(base.dataset.emoji, base);
    }
  }
  base.addEventListener('pointerdown', function(e) {
    if (e.pointerType === 'mouse') return;
    e.preventDefault();  // no text selection, no focus ring, no emulated mouse events
    try { base.setPointerCapture(e.pointerId); } catch (_) {}
    var press = { id: e.pointerId, x: e.clientX, y: e.clientY, holding: false, moved: false, timer: null };
    group._press = press;
    if (hasStack) press.timer = setTimeout(function() { beginHold(press); }, EMOJI_HOLD_MS);
  });
  base.addEventListener('pointermove', function(e) {
    var press = group._press;
    if (!press || press.id !== e.pointerId) return;
    if (!press.holding) {
      if (press.moved) return;
      var dx = e.clientX - press.x, dy = e.clientY - press.y;
      if (hasStack && dy < -EMOJI_TAP_SLOP_PX && -dy > Math.abs(dx)) {
        beginHold(press);  // a quick swipe up is a pick too: no need to wait
      } else if (Math.abs(dx) > EMOJI_TAP_SLOP_PX || Math.abs(dy) > EMOJI_TAP_SLOP_PX) {
        press.moved = true;  // drifted away: neither a tap nor a hold
        clearTimeout(press.timer);
        return;
      }
      if (!press.holding) return;
    }
    var rects = stackBtns.map(function(b) { return b.getBoundingClientRect(); });
    var hit = _emojiStackHit(rects, e.clientX, e.clientY);
    _setEmojiStackTarget(group, hit >= 0 ? stackBtns[hit] : null);
  });
  base.addEventListener('pointerup', function(e) { endPress(e, false); });
  base.addEventListener('pointercancel', function(e) { endPress(e, true); });
  base.addEventListener('lostpointercapture', function(e) { endPress(e, true); });
  // A long press would otherwise pop the browser's context menu / callout.
  group.addEventListener('contextmenu', function(e) { e.preventDefault(); });
}
