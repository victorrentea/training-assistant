// One live Interact tab per browser (Victor, 2026-12-11).
//
// Participants — and Victor on the host panel — leave several tabs of the same session
// open, each holding a WebSocket, timers and a heavy DOM for nothing. Every Interact page
// claims a lease when it loads; the NEWEST claim wins, and an older tab with the same key
// gives way: it first tries window.close() (allowed only for a tab a script opened), and
// when that does not close it, it leaves for /static/inactive-tab.html — a plain screen
// whose one button brings this tab back as the live one (reloading the page claims again,
// so the other tab gives way in turn). Leaving the page is what makes "inactive" complete:
// sockets, timers, pollers, animations, media, pdf.js workers and the DOM all go with it.
//
// The key is (page kind, session, identity):
//   participant page — 'pax|<session>|<participant uuid>' (the uuid is in localStorage, so
//                      every tab of one browser profile is the same person);
//   host panel       — 'host|<session>|' (the panel has one identity: __host__).
// A participant tab and the host panel never knock each other out, nor do two people:
// testing as several participants means several browser contexts (incognito, another
// profile, another Playwright context), each with its own uuid — and its own
// BroadcastChannel partition, so they cannot even hear each other.
//
// Coordination is a BroadcastChannel; a browser without one simply keeps every tab live.
(function (global) {
  'use strict';

  var CHANNEL = 'interact-live-tab';

  function leaseKey(kind, sessionId, identity) {
    return [kind || '', String(sessionId || '').toLowerCase(), identity || ''].join('|');
  }

  // Does the tab holding `mine` give way to the claim `theirs`? Only for the same key, from
  // another tab, and only to a newer claim; equal timestamps are broken by tab id, so of two
  // tabs that claim in the same millisecond exactly one stays.
  function yieldsTo(mine, theirs) {
    if (!mine || !theirs || theirs.type !== 'claim') return false;
    if (theirs.key !== mine.key || theirs.tabId === mine.tabId) return false;
    if (theirs.at !== mine.at) return theirs.at > mine.at;
    return String(theirs.tabId) > String(mine.tabId);
  }

  function _newTabId() {
    try { if (global.crypto && global.crypto.randomUUID) return global.crypto.randomUUID(); } catch (e) {}
    return Date.now().toString(36) + Math.random().toString(36).slice(2);
  }

  // Claim the lease for `key`. `onYield(claim)` runs once, when a newer tab claims the same
  // key; the lease is over from then on. Returns null where BroadcastChannel is missing.
  // `env` is for tests: { BroadcastChannel, now, tabId, addEventListener }.
  function claim(key, onYield, env) {
    env = env || {};
    var BC = env.BroadcastChannel || global.BroadcastChannel;
    if (typeof BC !== 'function') return null;
    var now = env.now || Date.now;
    var channel = new BC(CHANNEL);
    var lease = { key: key, tabId: env.tabId || _newTabId(), at: 0, live: true };

    function announce() {
      // Never go back in time: a re-claim must beat this tab's own earlier claim.
      lease.at = Math.max(now(), lease.at + 1);
      channel.postMessage({ type: 'claim', key: lease.key, tabId: lease.tabId, at: lease.at });
    }
    function end() {
      if (!lease.live) return;
      lease.live = false;
      try { channel.close(); } catch (e) {}
    }
    channel.onmessage = function (e) {
      if (!lease.live || !yieldsTo(lease, e.data)) return;
      end();
      if (typeof onYield === 'function') onYield(e.data);
    };
    announce();
    // Back from the back/forward cache: the person is looking at this tab, so it is the newest.
    var listen = env.addEventListener || (global.addEventListener && global.addEventListener.bind(global));
    if (listen) listen('pageshow', function (e) { if (e && e.persisted && lease.live) announce(); });

    return {
      get live() { return lease.live; },
      get tabId() { return lease.tabId; },
      reclaim: function () { if (lease.live) announce(); },
      release: end,
    };
  }

  // Only a same-origin path may come back from the inactive page (no open redirect).
  function safeReturnPath(raw) {
    var s = String(raw || '');
    if (s.charAt(0) !== '/' || s.charAt(1) === '/' || s.charAt(1) === '\\') return '/';
    return s;
  }

  // Leave quietly: close the tab when the browser allows it, otherwise swap the page for the
  // inactive screen (replace(): Back does not return to the page that just gave way).
  function leave() {
    try { global.close(); } catch (e) {}
    if (global.closed) return 'closed';
    var here = global.location.pathname + global.location.search + global.location.hash;
    global.location.replace('/static/inactive-tab.html#' + encodeURIComponent(here));
    return 'inactive';
  }

  // The page's own lease, claimed as early as the page can (an inline script in <head>, before
  // the heavy scripts load), so an older tab gives way the moment a newer one starts loading.
  // When it gives way: TabLease.beforeLeave() (set later by the page: drop the socket, close
  // the floating reactions…), then leave().
  function claimPage(key) {
    var api = global.TabLease;
    api.current = claim(key, function (msg) {
      try { if (typeof api.beforeLeave === 'function') api.beforeLeave(msg); } catch (e) { console.error('[tab-lease]', e); }
      leave();
    });
    return api.current;
  }

  global.TabLease = { leaseKey: leaseKey, yieldsTo: yieldsTo, claim: claim, claimPage: claimPage, leave: leave,
                      safeReturnPath: safeReturnPath, current: null, beforeLeave: null };
})(typeof window !== 'undefined' ? window : globalThis);
