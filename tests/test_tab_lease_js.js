// Tests for static/tab-lease.js (one live Interact tab per browser: the newest wins) and the
// one-panel rule of static/reactions-float.js.
// Run with: node tests/test_tab_lease_js.js   (Node >= 18: a real BroadcastChannel between
// the "tabs" below, which all live in this one process).

const fs = require('fs');
const path = require('path');
const vm = require('vm');

let passed = 0, failed = 0;
function assert(desc, ok) {
  if (ok) { passed++; console.log('  ✓ ' + desc); } else { failed++; console.log('  ✗ ' + desc); }
}
const tick = () => new Promise((r) => setTimeout(r, 20));

// Load a static script into a fresh fake window, as a browser tab would.
function loadInto(file, extra) {
  const win = Object.assign({
    BroadcastChannel, crypto: require('crypto').webcrypto, console, setTimeout, clearTimeout,
    listeners: {},
    addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); },
  }, extra || {});
  win.window = win;
  vm.createContext(win);
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'static', file), 'utf8'), win);
  return win;
}

const { TabLease } = loadInto('tab-lease.js');

console.log('\nyieldsTo: who gives way');
{
  const mine = { key: 'pax|s1|u1', tabId: 'b', at: 100 };
  const claim = (o) => Object.assign({ type: 'claim', key: 'pax|s1|u1', tabId: 'c', at: 100 }, o);
  assert('a newer claim of the same key wins', TabLease.yieldsTo(mine, claim({ at: 101 })));
  assert('an older claim does not', !TabLease.yieldsTo(mine, claim({ at: 99 })));
  assert('another key (another person, page kind or session) never', !TabLease.yieldsTo(mine, claim({ at: 101, key: 'pax|s1|u2' })));
  assert('its own echo never', !TabLease.yieldsTo(mine, claim({ at: 101, tabId: 'b' })));
  assert('same millisecond: the larger tab id wins…', TabLease.yieldsTo(mine, claim({ tabId: 'c' })));
  assert('…so exactly one of the two gives way', !TabLease.yieldsTo({ key: mine.key, tabId: 'c', at: 100 }, claim({ tabId: 'b' })));
  assert('a message that is not a claim is ignored', !TabLease.yieldsTo(mine, { type: 'hello', key: mine.key, tabId: 'z', at: 999 }));
}

console.log('\nleaseKey');
{
  assert('session ids compare case-insensitively', TabLease.leaseKey('pax', 'AbC', 'u1') === TabLease.leaseKey('pax', 'abc', 'u1'));
  assert('participant and host keys differ', TabLease.leaseKey('pax', 's', '') !== TabLease.leaseKey('host', 's', ''));
}

console.log('\nsafeReturnPath (no open redirect from the inactive page)');
{
  assert('keeps a same-origin path', TabLease.safeReturnPath('/abc/slides?x=1#y') === '/abc/slides?x=1#y');
  assert('refuses a protocol-relative URL', TabLease.safeReturnPath('//evil.example/') === '/');
  assert('refuses a backslash trick', TabLease.safeReturnPath('/\\evil.example') === '/');
  assert('refuses an absolute URL', TabLease.safeReturnPath('https://evil.example/') === '/');
}

console.log('\nleave: close if the browser allows it, else the inactive screen');
{
  const closable = { closed: false, close() { this.closed = true; }, location: { replace() { throw new Error('must not navigate'); } } };
  const sticky = { closed: false, close() {}, location: { pathname: '/abc/', search: '?as=X', hash: '#h', replaced: null, replace(u) { this.replaced = u; } } };
  const a = loadInto('tab-lease.js', closable);
  assert('a script-opened tab closes', a.TabLease.leave() === 'closed');
  const b = loadInto('tab-lease.js', sticky);
  assert('a user-opened tab steps aside', b.TabLease.leave() === 'inactive');
  assert('…to the inactive page, remembering where it was',
    sticky.location.replaced === '/static/inactive-tab.html#' + encodeURIComponent('/abc/?as=X#h'));
}

(async () => {
  console.log('\nclaim: the newest tab of the same key wins, over a real BroadcastChannel');
  {
    const yielded = [];
    const tabA = TabLease.claim('pax|s1|u1', () => yielded.push('A'), { tabId: 'A', now: () => 1000 });
    await tick();
    const tabB = TabLease.claim('pax|s1|u1', () => yielded.push('B'), { tabId: 'B', now: () => 2000 });
    const otherPerson = TabLease.claim('pax|s1|u2', () => yielded.push('other'), { tabId: 'P', now: () => 3000 });
    const hostPanel = TabLease.claim('host|s1|', () => yielded.push('host'), { tabId: 'H', now: () => 3000 });
    await tick();
    assert('the older tab gives way, once', yielded.join() === 'A' && !tabA.live);
    assert('the newer tab stays live', tabB.live);
    assert('another person in the same browser is untouched', otherPerson.live);
    assert('the host panel is untouched by a participant tab', hostPanel.live);

    // "Use Interact in this tab" on the inactive page reloads A's page: a fresh claim.
    const tabA2 = TabLease.claim('pax|s1|u1', () => yielded.push('A2'), { tabId: 'A2', now: () => 4000 });
    await tick();
    assert('taking over again makes the other tab give way', yielded.join() === 'A,B' && tabA2.live && !tabB.live);

    // A reload of the live tab is a new document with a new claim: nothing else to knock out.
    tabA2.release();
    const reloaded = TabLease.claim('pax|s1|u1', () => yielded.push('R'), { tabId: 'R', now: () => 5000 });
    await tick();
    assert('a reload of the live tab comes back live and knocks out no one', reloaded.live && yielded.join() === 'A,B');

    // Back/forward cache: a page parked there hears nothing; restored, it is the tab the person
    // looks at, so it claims again as the newest. Simulated: C's claim is sent while D is not
    // listening yet, D's claim while C is parked (a channel that drops the message).
    let t = 6000;
    const listeners = {};
    const cached = TabLease.claim('pax|s1|u1', () => yielded.push('C'), {
      tabId: 'C', now: () => t, addEventListener: (type, fn) => { listeners[type] = fn; } });
    await tick();
    assert('C is the newest so far (R gave way)', !reloaded.live && cached.live && yielded.join() === 'A,B,R');
    class Unheard extends BroadcastChannel { postMessage() {} }
    const d = TabLease.claim('pax|s1|u1', () => yielded.push('D'), { tabId: 'D', now: () => 7000, BroadcastChannel: Unheard });
    await tick();
    assert('(C, parked, never heard D)', cached.live);
    t = 8000;
    const e = TabLease.claim('pax|s1|u1', () => yielded.push('E'), { tabId: 'E', now: () => 7500 });
    await tick();
    assert('…and a normal newer claim still makes C (and D) give way', !cached.live && !d.live && e.live);
    let tz = 9000;
    const restored = TabLease.claim('pax|s1|u1', () => yielded.push('Z'), {
      tabId: 'Z', now: () => tz, addEventListener: (type, fn) => { listeners.z = fn; } });
    await tick();
    const other = TabLease.claim('pax|s1|u1', () => yielded.push('O'), { tabId: 'O', now: () => 9500, BroadcastChannel: Unheard });
    await tick();
    assert('(Z, parked, never heard O)', restored.live && other.live);
    tz = 10000;
    listeners.z({ persisted: true });  // Z comes back from the bfcache, later
    await tick();
    assert('a tab restored from the bfcache claims again and the other gives way', restored.live && !other.live);
    listeners.pageshow({ persisted: true });  // C gave way earlier: a dead lease stays dead
    await tick();
    assert('a lease that already gave way does not come back by itself', !cached.live && restored.live);

    // Two tabs opened in the same millisecond: exactly one survives.
    const x = TabLease.claim('pax|s2|u1', () => {}, { tabId: 'x', now: () => 10000 });
    const y = TabLease.claim('pax|s2|u1', () => {}, { tabId: 'y', now: () => 10000 });
    await tick();
    assert('simultaneous claims leave exactly one live tab', x.live !== y.live && y.live);

    [tabB, otherPerson, hostPanel, reloaded, cached, d, e, restored, other, x, y].forEach((l) => l.release());
  }

  assert('no BroadcastChannel (old browser): no lease, every tab stays live',
    TabLease.claim('k', () => {}, { BroadcastChannel: 'none' }) === null);

  console.log('\nfloating reactions: one panel per browser per session');
  {
    const { ReactionsFloat } = loadInto('reactions-float.js', { document: {}, matchMedia: () => ({ matches: false }) });
    const opened = (o) => Object.assign({ type: 'opened', sessionId: 'abc', tabId: 'other' }, o);
    assert('a panel opened by another tab of the same session closes mine', ReactionsFloat.closesFor('ABC', 'me', opened({})));
    assert('…not one of another session', !ReactionsFloat.closesFor('abc', 'me', opened({ sessionId: 'xyz' })));
    assert('…not my own announcement', !ReactionsFloat.closesFor('abc', 'me', opened({ tabId: 'me' })));
    assert('no API, no mouse: no float button', ReactionsFloat.supported() === false);
  }

  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed > 0 ? 1 : 0);
})();
