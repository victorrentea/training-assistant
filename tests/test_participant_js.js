// Tests for pure helpers in static/participant.html
// Run with: node test_participant_js.js

const fs = require('fs');
const path = require('path');

// Pull a top-level `function name(...) { ... }` verbatim out of a source file,
// so the test exercises the SHIPPED code instead of a copy that can drift.
function extractFunction(file, name) {
  const src = fs.readFileSync(file, 'utf8');
  let start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error('function not found: ' + name + ' in ' + file);
  // Keep the `async` keyword: slicing from `function` alone yields a body with
  // a bare `await` in it, which is a SyntaxError once re-parsed.
  const asyncPrefix = 'async ';
  if (src.slice(start - asyncPrefix.length, start) === asyncPrefix) {
    start -= asyncPrefix.length;
  }
  let depth = 0, end = -1;
  for (let i = src.indexOf('{', start); i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) { end = i + 1; break; }
  }
  if (end < 0) throw new Error('unterminated function: ' + name);
  return src.slice(start, end);
}

const PARTICIPANT_HTML = path.join(__dirname, '..', 'static', 'participant.html');
// The reactions bar, shared by participant.html and the host's floating reactions window.
const REACTIONS_BAR_JS = path.join(__dirname, '..', 'static', 'reactions-bar.js');
// ── _zipWithFile: the participant's own wiki stars, added to the zip on its way out ──
const zipWithFile = new Function(
  extractFunction(PARTICIPANT_HTML, '_crc32') + ';' + extractFunction(PARTICIPANT_HTML, '_zipWithFile') +
  '; return { zipWithFile: _zipWithFile, crc32: _crc32 };')();
const zipChecks = (async () => {
  const text = 'window.__MY_STARS__ = ["Guardrails"]\n';
  const zlib = require('zlib');
  const emptyZip = Buffer.from('504b0506' + '00'.repeat(18), 'hex');
  const out = Buffer.from(await (await zipWithFile.zipWithFile(new Blob([emptyZip]), 'interact/my-stars.js', text)).arrayBuffer());
  const end = out.length - 22;
  const dirStart = out.readUInt32LE(end + 16);
  const nameLength = out.readUInt16LE(26);
  return {
    crc: typeof zlib.crc32 !== 'function' || zipWithFile.crc32(Buffer.from(text)) === zlib.crc32(Buffer.from(text)),
    entries: out.readUInt16LE(end + 10) === 1,
    stored: out.subarray(30 + nameLength, dirStart).toString() === text,
    listed: out.readUInt32LE(dirStart) === 0x02014b50 && out.readUInt32LE(dirStart + 42) === 0,
    name: out.subarray(dirStart + 46, dirStart + 46 + nameLength).toString() === 'interact/my-stars.js',
    notAZip: (await zipWithFile.zipWithFile(new Blob([Buffer.from('nope')]), 'a', 'b')).size === 4,
  };
})();

const restoreMarkTagsInCode = new Function(
  extractFunction(PARTICIPANT_HTML, 'restoreMarkTagsInCode') + '; return restoreMarkTagsInCode;'
)();

function largestRemainder(floats) {
  const floors = floats.map(Math.floor);
  const remainder = 100 - floors.reduce((a, b) => a + b, 0);
  const order = floats.map((v, i) => [v - Math.floor(v), i])
    .sort((a, b) => b[0] - a[0]);
  for (let i = 0; i < Math.min(remainder, order.length); i++) floors[order[i][1]]++;
  return floors;
}

let passed = 0, failed = 0;

function assert(description, condition) {
  if (condition) {
    console.log(`  ✓ ${description}`);
    passed++;
  } else {
    console.error(`  ✗ ${description}`);
    failed++;
  }
}

function sum(arr) { return arr.reduce((a, b) => a + b, 0); }

console.log('largestRemainder()');

// Bug regression: all-zero input (totalVotes=0) must not throw
// (bars are hidden when totalVotes=0 so the actual values don't matter, just no crash)
assert('zero votes — does not throw',
  (() => { try { largestRemainder([0, 0, 0, 0]); return true; } catch { return false; } })()
);

// Percentages always sum to 100
assert('equal split 4 options sums to 100',
  sum(largestRemainder([25, 25, 25, 25])) === 100
);
assert('uneven split sums to 100',
  sum(largestRemainder([33.33, 33.33, 33.34])) === 100
);
assert('single option 100% sums to 100',
  sum(largestRemainder([100])) === 100
);
assert('8 options small fractions sum to 100',
  sum(largestRemainder([12.5, 12.5, 12.5, 12.5, 12.5, 12.5, 12.5, 12.5])) === 100
);

// Largest remainder goes to the highest fractional part
const r = largestRemainder([33.33, 33.33, 33.34]);
assert('largest fraction gets the extra point (index 2 = 34)',
  r[2] === 34
);

// ── restoreMarkTagsInCode() — host highlights inside code spans ──────────────
// Regression: the host highlighted `proposal` inside `` `proposal.md` `` and the
// summary rendered the literal text "<mark>proposal</mark>.md" in monospace,
// because markdown does not parse HTML inside code. The summary renderer now
// revives the highlighter's own <mark> sentinels after marked escaped them.
console.log('\nrestoreMarkTagsInCode()');

assert('code with no marks is returned untouched',
  restoreMarkTagsInCode('npm i -g foo') === 'npm i -g foo'
);
assert('the reported bug: `<mark>proposal</mark>.md` becomes a real highlight',
  restoreMarkTagsInCode('&lt;mark&gt;proposal&lt;/mark&gt;.md') === '<mark>proposal</mark>.md'
);
assert('other escaped angle brackets stay escaped (text unchanged)',
  restoreMarkTagsInCode('npm i&lt;mark&gt; -g &lt;anythin&lt;/mark&gt;g&gt;')
    === 'npm i<mark> -g &lt;anythin</mark>g&gt;'
);
assert('several marks in one span are all revived',
  restoreMarkTagsInCode('a&lt;mark&gt;b&lt;/mark&gt;c&lt;mark&gt;d&lt;/mark&gt;')
    === 'a<mark>b</mark>c<mark>d</mark>'
);
assert('unbalanced open tag is dropped, never printed literally',
  restoreMarkTagsInCode('foo&lt;mark&gt;bar') === 'foobar'
);
assert('stray close tag is dropped, never printed literally',
  restoreMarkTagsInCode('foo&lt;/mark&gt;bar') === 'foobar'
);
assert('out-of-order tags are dropped',
  restoreMarkTagsInCode('&lt;/mark&gt;a&lt;mark&gt;') === 'a'
);
assert('nested opens are dropped (never emit invalid nesting)',
  restoreMarkTagsInCode('&lt;mark&gt;a&lt;mark&gt;b&lt;/mark&gt;c&lt;/mark&gt;') === 'abc'
);

// Regression: the profile-card name editor snapped shut on its own. The initial
// state load is async, so a participant could open the crayon editor before the
// deferred activity-view preselect fired; that focus() blurred the editor and
// the blur handler committed and closed it. The preselect now yields to any
// edit already in progress.
console.log('\n_ensureNameInputPreselected()');

function runPreselect(activeElement) {
  const focused = [];
  const input = {tagName: 'INPUT', value: 'Auto Name',
                 focus: () => focused.push('focus'), select: () => focused.push('select')};
  const scheduled = [];
  const sandbox = {
    document: {
      getElementById: (id) => (id === 'activity-name-input' ? input : null),
      get activeElement() { return activeElement; },
    },
    setTimeout: (fn) => scheduled.push(fn),
  };
  const fn = new Function('document', 'setTimeout',
    'var _namePreselected = false;' +
    extractFunction(PARTICIPANT_HTML, '_ensureNameInputPreselected') +
    '; return _ensureNameInputPreselected;'
  )(sandbox.document, sandbox.setTimeout);
  fn();
  scheduled.forEach((cb) => cb());
  return focused;
}

assert('preselects the name field when nothing else is focused',
  runPreselect({tagName: 'BODY'}).join() === 'focus,select'
);
assert('the reported bug: does NOT steal focus from the open name editor',
  runPreselect({tagName: 'INPUT', id: 'name-edit-input'}).length === 0
);
assert('does not steal focus from a textarea the participant is typing in',
  runPreselect({tagName: 'TEXTAREA'}).length === 0
);
assert('does not steal focus from a contenteditable',
  runPreselect({tagName: 'DIV', isContentEditable: true}).length === 0
);


// ── Files tab folder tree ───────────────────────────────────────────────────

const buildFileTree = new Function(
  extractFunction(PARTICIPANT_HTML, 'finalizeFileNode') + ';' +
  extractFunction(PARTICIPANT_HTML, 'buildFileTree') + '; return buildFileTree;'
)();
const parseFilesMd = new Function(
  extractFunction(PARTICIPANT_HTML, 'parseFilesMd') + '; return parseFilesMd;'
)();

console.log('buildFileTree()');

const SAMPLE = [
  'README.md',
  'src/main/java/victor/training/cleancode/ComplexIfs.java',
  'src/main/java/victor/training/cleancode/Immutability.java',
  'src/main/java/victor/training/cleancode/fp/Optionals.java',
  'src/main/java/victor/training/cleancode/fp/Streams.java',
  'src/test/java/victor/training/cleancode/ComplexIfsTest.java',
];
const tree = buildFileTree(SAMPLE);

assert('root keeps its own file', tree.files.map(f => f.name).join() === 'README.md');
assert('root is not collapsed into src', tree.folders.length === 1 && tree.folders[0].name === 'src');

const src = tree.folders[0];
assert('src stays a node because it branches',
  src.folders.map(f => f.name).join() === 'main/java/victor/training/cleancode,test/java/victor/training/cleancode');

const main = src.folders[0];
assert('single-child chain is collapsed into one node',
  main.name === 'main/java/victor/training/cleancode');
assert('folders come before files', main.folders.length === 1 && main.folders[0].name === 'fp');
assert('files of the collapsed node are kept',
  main.files.map(f => f.name).join() === 'ComplexIfs.java,Immutability.java');
assert('leaf folder holds its files sorted',
  main.folders[0].files.map(f => f.name).join() === 'Optionals.java,Streams.java');
assert('file entries keep their full path',
  main.files[0].path === 'src/main/java/victor/training/cleancode/ComplexIfs.java');

// A folder with a file of its own must NOT be collapsed into its single child,
// or that file would be orphaned.
const guard = buildFileTree(['a/b/c.java', 'a/d.java']);
assert('no collapse when the folder has files of its own',
  guard.folders[0].name === 'a' && guard.folders[0].files.map(f => f.name).join() === 'd.java');
assert('the single child still renders below it',
  guard.folders[0].folders[0].name === 'b');

const mixed = buildFileTree(['Zebra.java', 'alpha.java']);
assert('sorting is case-insensitive',
  mixed.files.map(f => f.name).join() === 'alpha.java,Zebra.java');

assert('empty input yields an empty root',
  buildFileTree([]).folders.length === 0 && buildFileTree([]).files.length === 0);

console.log('parseFilesMd()');

const MD = [
  '# Files opened this session',
  '',
  '## [clean-code-java](https://github.com/victorrentea/clean-code-java) — branch `master` ',
  '',
  '- [src/a/B.java](https://github.com/victorrentea/clean-code-java/blob/master/src/a/B.java) — 09:41 ',
  '- [src/a/C.java](https://github.com/victorrentea/clean-code-java/blob/solved/src/a/C.java) — 10:05 · branch `solved` ',
  '- src/a/Draft.java — 11:20 ',
].join('\n');
const repos = parseFilesMd(MD);

assert('one repo parsed', repos.length === 1);
assert('repo name and branch parsed',
  repos[0].name === 'clean-code-java' && repos[0].branch === 'master');
assert('three entries parsed', repos[0].entries.length === 3);
assert('linked entry keeps path and href',
  repos[0].entries[0].path === 'src/a/B.java' &&
  repos[0].entries[0].href.endsWith('/blob/master/src/a/B.java'));
assert('time parsed', repos[0].entries[0].time === '09:41');
assert('divergent branch chip parsed', repos[0].entries[1].branch === 'solved');
assert('same-branch entry has no chip', repos[0].entries[0].branch === '');
assert('unlinked entry has no href and keeps its path',
  repos[0].entries[2].href === null && repos[0].entries[2].path === 'src/a/Draft.java');

const dated = parseFilesMd([
  '## [r](https://github.com/o/r) — branch `main` ',
  '- [a.java](https://github.com/o/r/blob/main/a.java) — Aug 4 09:41 ',
].join('\n'));
assert('dated times parse', dated[0].entries[0].time === 'Aug 4 09:41');

// A path containing a space must not vanish from the tree. build_blob_url
// now percent-encodes it (%20), but the regex itself is widened from `\S+`
// to `[^)]+` so it survives even a literal, unencoded space defensively.
const percentEncoded = parseFilesMd([
  '## [r](https://github.com/o/r) — branch `main` ',
  '- [src/my folder/a.py](https://github.com/o/r/blob/main/src/my%20folder/a.py) — 09:41 ',
].join('\n'));
assert('href with a percent-encoded space is captured whole',
  percentEncoded[0].entries[0].href === 'https://github.com/o/r/blob/main/src/my%20folder/a.py');

const literalSpace = parseFilesMd([
  '## [r](https://github.com/o/r) — branch `main` ',
  '- [src/my folder/a.py](https://github.com/o/r/blob/main/src/my folder/a.py) — 09:41 ',
].join('\n'));
assert('href with a literal, unencoded space is still captured whole',
  literalSpace[0].entries[0].href === 'https://github.com/o/r/blob/main/src/my folder/a.py');

// A path containing parentheses degrades once build_blob_url percent-encodes
// them to %28/%29 — confirm the href group survives that shape too.
const withParens = parseFilesMd([
  '## [r](https://github.com/o/r) — branch `main` ',
  '- [src/a(1).java](https://github.com/o/r/blob/main/src/a%281%29.java) — 09:41 ',
].join('\n'));
assert('href with percent-encoded parens is captured whole',
  withParens[0].entries[0].href === 'https://github.com/o/r/blob/main/src/a%281%29.java');

// ── Files-unread decision ───────────────────────────────────────────────────
// Timestamps in opened-files.md move on every re-open, which rewrites the
// document and fires files_count_updated with an UNCHANGED count. Only a
// genuine increase in the count may flag the tab unread.

const shouldFlagFilesUnread = new Function(
  extractFunction(PARTICIPANT_HTML, 'shouldFlagFilesUnread') + '; return shouldFlagFilesUnread;'
)();

console.log('shouldFlagFilesUnread()');

assert('equal counts do not flag (a re-opened file)', shouldFlagFilesUnread(3, 3) === false);
assert('a higher count flags (a genuinely new file)', shouldFlagFilesUnread(4, 3) === true);
assert('a lower count does not flag', shouldFlagFilesUnread(2, 3) === false);

// ── Landing tab + follow default ────────────────────────────────────────────
// A participant should arrive where the trainer already is: on the Slides tab,
// with "follow" ticked, without touching anything. But an explicit signal — a
// deep link, or a tab this participant chose earlier — must always beat that
// default, and a session with no deck must not dump anyone on a blank canvas.

const VIEWS_SRC =
  'var VIEWS = ' +
  fs.readFileSync(PARTICIPANT_HTML, 'utf8').match(/var VIEWS = (\[[^\]]*\]);/)[1] +
  '; var TAB_URL_SLUGS = ' +
  fs.readFileSync(PARTICIPANT_HTML, 'utf8').match(/var TAB_URL_SLUGS = (\{[^}]*\});/)[1] +
  ';';
const computeLandingView = new Function(
  VIEWS_SRC + extractFunction(PARTICIPANT_HTML, '_computeLandingView') +
  '; return _computeLandingView;'
)();

console.log('\n_computeLandingView()');

assert('first visit with a deck lands on Slides',
  computeLandingView({ urlTab: '', savedView: null, hasSlides: true }) === 'slides');
assert('first visit with NO deck falls back to Activity',
  computeLandingView({ urlTab: '', savedView: null, hasSlides: false }) === 'activity');
assert('a live poll/quiz beats the Slides default',
  computeLandingView({ urlTab: '', savedView: null, hasSlides: true, hasLiveActivity: true }) === 'activity');
assert('a live poll/quiz does not override a deep link',
  computeLandingView({ urlTab: 'slides', savedView: null, hasSlides: true, hasLiveActivity: true }) === 'slides');
assert('a remembered tab beats the Slides default',
  computeLandingView({ urlTab: '', savedView: 'activity', hasSlides: true }) === 'activity');
assert('a deep link beats both the remembered tab and the default',
  computeLandingView({ urlTab: 'files', savedView: 'activity', hasSlides: true }) === 'files');
assert('an unknown URL segment is ignored, default still applies',
  computeLandingView({ urlTab: 'nope', savedView: null, hasSlides: true }) === 'slides');
assert('the /wiki-tab deep link opens the Wiki tab (/wiki is the full-screen wiki)',
  computeLandingView({ urlTab: 'wiki-tab', savedView: null, hasSlides: true }) === 'wiki');
assert('past-slides deep link is preserved',
  computeLandingView({ urlTab: 'past-slides', savedView: null, hasSlides: true }) === 'past-slides');
assert('a remembered Agenda tab with no agenda still falls back to Slides',
  computeLandingView({ urlTab: '', savedView: 'agenda', hasSlides: true, hasAgenda: false }) === 'slides');
assert('a remembered Notes tab with no notes still falls back to Slides',
  computeLandingView({ urlTab: '', savedView: 'notes', hasSlides: true, hasNotes: null }) === 'slides');
assert('a remembered Summary tab with a summary is kept',
  computeLandingView({ urlTab: '', savedView: 'summary', hasSlides: true, hasSummary: '2026-08-13T10:00:00Z' }) === 'summary');

// LS lives in an object literal, so pull the whole `var LS = {...}` block and run
// it against a localStorage stub — this exercises the shipped accessors.
function extractObjectLiteral(file, prefix) {
  const src = fs.readFileSync(file, 'utf8');
  const start = src.indexOf(prefix);
  if (start < 0) throw new Error('not found: ' + prefix);
  let depth = 0, end = -1;
  for (let i = src.indexOf('{', start); i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}' && --depth === 0) { end = i + 1; break; }
  }
  if (end < 0) throw new Error('unterminated object literal: ' + prefix);
  return src.slice(start, end) + ';';
}

function makeLS(store) {
  const localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: (k) => { delete store[k]; },
    key: (i) => Object.keys(store)[i] ?? null,
    get length() { return Object.keys(store).length; },
  };
  return new Function('localStorage', extractObjectLiteral(PARTICIPANT_HTML, 'var LS = {') + 'return LS;')(localStorage);
}

console.log('\nLS follow/view defaults');

assert('follow is ON for a participant who never touched it', makeLS({}).getFollow() === true);
assert('an explicit untick is respected', makeLS({ 'new:slides_follow': '0' }).getFollow() === false);
assert('an explicit tick is respected', makeLS({ 'new:slides_follow': '1' }).getFollow() === true);
assert('no stored tab reads as null (so the default can apply)', makeLS({}).getView() === null);
assert('a stored tab is returned verbatim', makeLS({ 'new:current_view': 'notes' }).getView() === 'notes');
{
  const store = { 'new:current_view': 'notes' };
  makeLS(store).clearView();
  assert('clearView forgets the remembered tab', !('new:current_view' in store));
}

// ── Emoji bar: groups (base + stack above) and the touch hit test ───────────

console.log('\nemoji bar groups');
const emojiGroups = new Function(
  extractFunction(REACTIONS_BAR_JS, '_emojiGroups') + '; return _emojiGroups;'
)();
{
  const catalog = [
    { emoji: '❤️', title: '', section: 'primary' },
    { emoji: '🔥', title: '', section: 'stacked', stack_of: '❤️' },
    { emoji: '☕', title: 'break', section: 'primary' },
    { emoji: '👏', title: 'Applause!', section: 'stacked', stack_of: '❤️' },
    { emoji: '🖥️', title: 'screen', section: 'signal', badge: '❌' },
    { emoji: '🍕', title: 'Pizza', section: 'stacked', stack_of: '☕' },
    { emoji: '😢', title: 'orphan', section: 'stacked', stack_of: '🤔' },
    { emoji: '🎉', title: 'stale', section: 'overflow' },
  ];
  const r = emojiGroups(catalog);
  assert('bases render in catalog order', r.groups.map((g) => g.base.emoji).join() === '❤️,☕');
  assert('a stack keeps catalog order (first = closest to its base)',
    r.groups[0].stack.map((d) => d.emoji).join() === '🔥,👏');
  assert('a stacked emoji listed after another base still lands on its own base',
    r.groups[1].stack.map((d) => d.emoji).join() === '🍕');
  assert('signals stay separate', r.signals.map((d) => d.emoji).join() === '🖥️');
  assert('a stacked emoji whose base is missing is dropped, not promoted',
    !JSON.stringify(r).includes('orphan'));
  assert('an unknown (e.g. stale "overflow") section is ignored', !JSON.stringify(r).includes('stale'));
}

console.log('\nemoji stack touch hit test');
const emojiStackHit = new Function(
  extractFunction(REACTIONS_BAR_JS, '_emojiStackHit') + '; return _emojiStackHit;'
)();
{
  // A column of three 48px buttons, bottom one first (as the stack renders).
  const rects = [
    { left: 100, right: 148, top: 600, bottom: 648 },
    { left: 100, right: 148, top: 552, bottom: 600 },
    { left: 100, right: 148, top: 504, bottom: 552 },
  ];
  assert('finger on the bottom button picks it', emojiStackHit(rects, 124, 630) === 0);
  assert('finger on the top button picks it', emojiStackHit(rects, 124, 510) === 2);
  assert('a finger slightly beside the column still counts', emojiStackHit(rects, 165, 575) === 1);
  assert('slightly above the top still picks the top one', emojiStackHit(rects, 124, 490) === 2);
  assert('far to the side cancels', emojiStackHit(rects, 220, 575) === -1);
  assert('back down on the base (below the stack) cancels', emojiStackHit(rects, 124, 680) === -1);
  assert('no stack, no hit', emojiStackHit([], 124, 600) === -1);
}

// ── Host-machine auto session switch ────────────────────────────────────────
// The security boundary is "can this browser reach the trainer's 127.0.0.1:1234".
// These tests pin the client half: no traffic at all without the cookie, no
// navigation when the session is unchanged, and a fresh UUID when it changes.

function runHostMachinePoll({ cookie, activeSessionId, currentSessionId }) {
  const calls = [];
  const removed = [];
  let navigatedTo = null;

  const sandbox = {
    document: { cookie },
    fetch: (url) => {
      calls.push(url);
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ session_id: activeSessionId }),
      });
    },
    AbortSignal: { timeout: () => null },
    uuidStore: { removeItem: (k) => removed.push(k) },
    window: { get location() { return { set href(v) { navigatedTo = v; } }; } },
  };

  const src =
    'var _sessionId = ' + JSON.stringify(currentSessionId) + ';' +
    'var HOST_MACHINE_DAEMON = "http://127.0.0.1:1234";' +
    'var HOST_MACHINE_TIMEOUT_MS = 800;' +
    'var _uuidStore = uuidStore;' +
    extractFunction(PARTICIPANT_HTML, '_onHostMachine') + ';' +
    extractFunction(PARTICIPANT_HTML, '_pollForNewSession') + ';' +
    'return _pollForNewSession;';

  const fn = new Function('document', 'fetch', 'AbortSignal', 'uuidStore', 'window', src)(
    sandbox.document, sandbox.fetch, sandbox.AbortSignal, sandbox.uuidStore, sandbox.window
  );
  return fn().then(() => ({ calls, removed, navigatedTo }));
}

// ---- updateLinkCount() --------------------------------------------------
// The slides viewer's top-left badge counts the deck's clickable material.
// Two things it must not do: count a footer link stamped on every slide once
// per slide, and count internal jump-to-page annotations at all.
// Slides are drawn lazily, so the count cannot come from the <a> overlays (only
// the pages around the viewport have them): collectLinks() feeds every page's
// link annotations through addExternalLinks() into pager.linkUrls.
const linkTo = (url) => ({ subtype: 'Link', rect: [10, 10, 90, 30], url });
const jumpTo = (dest) => ({ subtype: 'Link', rect: [10, 10, 90, 30], dest });
function runLinkCount(annotationsPerPage, scrollTop = 0) {
  const badge = { style: {}, dataset: {} };
  const value = { textContent: null };
  const sandbox = {
    document: {
      baseURI: 'https://interact.example/abc123/slides',
      getElementById: (id) =>
        id === 'slides-link-count' ? badge : id === 'slides-link-count-value' ? value : null,
    },
    Slides: { front: { el: { scrollTop }, pager: { linkUrls: null } } },
  };
  // syncLinkCountScroll() comes along because updateLinkCount() calls it: the
  // badge rides the deck's scroll offset, and a sandbox without it would throw.
  const fns = new Function('document', 'Slides',
    extractFunction(PARTICIPANT_HTML, 'addExternalLinks') + '\n' +
    extractFunction(PARTICIPANT_HTML, 'updateLinkCount') + '\n' +
    extractFunction(PARTICIPANT_HTML, 'syncLinkCountScroll') + '; return { addExternalLinks, updateLinkCount };'
  )(sandbox.document, sandbox.Slides);
  if (annotationsPerPage) {   // null: the deck's links are not collected yet
    const urls = new Set();
    annotationsPerPage.forEach((annotations) => fns.addExternalLinks(urls, annotations));
    sandbox.Slides.front.pager.linkUrls = urls;
  }
  fns.updateLinkCount();
  return {
    display: badge.style.display,
    tip: badge.dataset.tip,
    value: value.textContent,
    transform: badge.style.transform,
  };
}

console.log('updateLinkCount()');
{
  const repeated = runLinkCount([
    [linkTo('https://a.example')], [linkTo('https://a.example'), linkTo('https://b.example')]]);
  assert('a link repeated across slides counts once',
    repeated.value === '2' && repeated.display === 'flex');

  const internal = runLinkCount([[jumpTo('slide3')], [jumpTo('slide7')]]);
  assert('internal jump-to-page annotations are not links',
    internal.value === '0' && internal.display === 'none');

  const none = runLinkCount([[], []]);
  assert('a deck without links shows no badge at all',
    none.display === 'none' && none.value === '0');

  const pending = runLinkCount(null);
  assert('no badge while the deck\'s links are still being collected',
    pending.display === 'none' && pending.value === '0');

  const notLinks = runLinkCount([[{ subtype: 'Widget', rect: [0, 0, 9, 9], url: 'https://a.example' },
    { subtype: 'Link', rect: [5, 5, 5, 5], url: 'https://b.example' }, null]]);
  assert('only link annotations with an area count',
    notLinks.value === '0');

  const one = runLinkCount([[linkTo('https://a.example')]]);
  assert('the tooltip is singular for exactly one link',
    /^1 link in these slides/.test(one.tip));

  const many = runLinkCount([[linkTo('https://a.example')], [linkTo('https://b.example')]]);
  assert('the tooltip repeats the number the badge shows',
    /^2 links in these slides/.test(many.tip));

  // The badge rides the deck's scroll: it has said its piece by the time the
  // participant is reading, so it leaves with the first slide.
  const top = runLinkCount([[linkTo('https://a.example')]], 0);
  assert('an unscrolled deck leaves the badge where the CSS puts it',
    top.transform === '');

  const scrolled = runLinkCount([[linkTo('https://a.example')]], 240);
  assert('scrolling the deck carries the badge up by the same amount',
    scrolled.transform === 'translateY(-240px)');
}

// ── notesLineBlocks(): one keyed node per source line ────────────────────────
// The notes tab reconciles line by line so a live edit only replaces the line
// that changed (and flashes it). These assertions pin the two things that
// makes possible: a stable key per line, and paragraph gaps without gap nodes.
{
  const notesHelpers = new Function(
    extractFunction(PARTICIPANT_HTML, '_hashStr') + '\n'
    + extractFunction(PARTICIPANT_HTML, 'notesIndentWidth') + '\n'
    + extractFunction(PARTICIPANT_HTML, 'computeNotesFolds') + '\n'
    + extractFunction(PARTICIPANT_HTML, 'notesLineBlocks')
    + '; return { notesLineBlocks, computeNotesFolds, notesIndentWidth };'
  )();
  const { notesLineBlocks, computeNotesFolds, notesIndentWidth } = notesHelpers;

  console.log('\nnotesLineBlocks()');

  const simple = notesLineBlocks('alpha\nbeta\n\ngamma');
  assert('every source line becomes its own node',
    simple.map((l) => l.text).join('|') === 'alpha|beta|gamma');
  assert('a blank line is a gap on the preceding line, not a node of its own',
    simple[1].paraEnd === true && simple[0].paraEnd === false);
  assert('the last line never carries a trailing gap',
    simple[2].paraEnd === false);

  assert('trailing newlines do not produce empty nodes',
    notesLineBlocks('alpha\n\n\n').length === 1);

  const before = notesLineBlocks('alpha\nbeta\ngamma');
  const after = notesLineBlocks('alpha\nBETA edited\ngamma');
  assert('editing one line leaves the other keys untouched',
    before[0].key === after[0].key && before[2].key === after[2].key);
  assert('the edited line gets a new key, so it re-renders and flashes',
    before[1].key !== after[1].key);

  const dupes = notesLineBlocks('- todo\n- todo\n- todo');
  assert('identical lines still get distinct keys (occurrence-numbered)',
    new Set(dupes.map((l) => l.key)).size === 3);

  const appended = notesLineBlocks('- todo\n- todo\n- todo\n- new one');
  assert('appending after duplicates does not renumber the existing ones',
    dupes.every((l, i) => l.key === appended[i].key));

  // ── Gutter numbers: what the trainer's editor shows, blanks included ──────
  const numbered = notesLineBlocks('alpha\n\n\nbeta');
  assert('the gutter numbers the line in the FILE, not among the rendered ones',
    numbered.map((l) => l.num).join('|') === '1|4');

  // ── Indentation folding, VS Code style ───────────────────────────────────
  assert('a tab counts as an indent step, so tabs and spaces nest together',
    notesIndentWidth('\t- x') === 4 && notesIndentWidth('    - x') === 4);

  const tree = computeNotesFolds(notesLineBlocks(
    'chapter\n  sub one\n    detail\n  sub two\nnext chapter'
  ));
  assert('a chapter owns every deeper line under it',
    tree[0].foldEnd === 3);
  assert('a sub-chapter owns only its own deeper lines',
    tree[1].foldEnd === 2 && tree[3].foldEnd === 3);
  assert('a line with nothing nested under it is not foldable',
    tree[2].foldEnd === 2 && tree[4].foldEnd === 4);

  const overBlank = computeNotesFolds(notesLineBlocks('chapter\n  sub\n\n  sub after blank\nnext'));
  assert('a blank line does not end a fold range',
    overBlank[0].foldEnd === 2);
}

console.log('\nWiki follow');

assert('wiki follow is ON for a participant who never touched it', makeLS({}).getWikiFollow() === true);
assert('an explicit wiki untick is respected', makeLS({ 'new:wiki_follow': '0' }).getWikiFollow() === false);
{
  const store = { 'new:wiki_follow': '0' };
  makeLS(store).clear();
  assert('clear() forgets the wiki follow choice', !('new:wiki_follow' in store));
}

// The shipped follow functions, wired to a fake page: the wiki view, its Follow
// box, the nav entry and the iframe (whose postMessage calls are recorded).
const pendingAsync = [];
function makeWikiFollow({ onHost = false, followed = true, onWiki = true, ready = true, fetch = null } = {}) {
  const classes = () => {
    const set = new Set();
    return { add: (c) => set.add(c), remove: (c) => set.delete(c), contains: (c) => set.has(c),
             toggle: (c, on) => (on ? set.add(c) : set.delete(c)) };
  };
  const posted = [];
  const frameWindow = { postMessage: (msg, origin) => posted.push({ msg, origin }) };
  const els = {
    'wiki-view': { style: { display: onWiki ? '' : 'none' } },
    'wiki-follow-checkbox': { checked: followed },
    'wiki-follow-controls': { style: { display: 'none' } },
    'wiki-frame': { contentWindow: frameWindow },
  };
  const nav = { classList: classes() };
  const label = { classList: classes(), offsetWidth: 1 };
  const document = {
    getElementById: (id) => els[id] || null,
    querySelector: (sel) => (sel === '[data-nav="wiki"]' ? nav : sel === 'label[for="wiki-follow-checkbox"]' ? label : null),
  };
  const names = ['_isWikiViewSelected', '_isWikiFollowEnabled', '_postWikiFollow', '_applyHostWikiFollow',
    '_onIncomingHostWikiNote', '_onWikiFrameMessage', '_onWikiFollowChange',
    '_postWikiTakeaways', '_onIncomingWikiTakeaways', '_postWikiDay', '_onIncomingWikiDay', '_postWikiStars', '_onIncomingWikiStars', '_starWikiNote',
    '_sendWikiStar', '_sendWikiDone'];
  const LS = makeLS({});
  const fetched = [];
  const fakeFetch = (url, opts) => { fetched.push({ url, opts }); return fetch ? fetch(url, opts) : Promise.reject(new Error('offline')); };
  const api = new Function('document', 'location', 'LS', '_onHostMachine', 'fetch', '_sessionId', '_myUUID',
    'var _hostWikiNote = null, _wikiFrameReady = ' + ready + ', _wikiFollowBlinkAt = 0, _wikiTakeaways = [], _wikiDays = [], _wikiGreyPast = true;\n' +
    'var _wikiStarCounts = {}, _wikiMyStars = [], _wikiStarrers = 0, _wikiStarQueue = Promise.resolve(), _wikiStarsInFlight = 0, _wikiStarsRevealed = false, _wikiDone = false;\n' +
    names.map((n) => extractFunction(PARTICIPANT_HTML, n)).join('\n') +
    '\nreturn { ' + names.join(', ') +
    ', hostNote: function () { return _hostWikiNote; }, isReady: function () { return _wikiFrameReady; } };'
  )(document, { origin: 'https://interact.example' }, LS, () => onHost, fakeFetch, 'sess1', 'my-uuid');
  return { api, posted, els, nav, label, frameWindow, LS, fetched };
}

{
  const w = makeWikiFollow();
  w.api._onIncomingHostWikiNote('Concepts/Clean-Code');
  assert('a followed host note is posted into the wiki iframe, same origin only',
    w.posted.length === 1 && w.posted[0].msg.type === 'wiki-follow' &&
    w.posted[0].msg.slug === 'Concepts/Clean-Code' && w.posted[0].origin === 'https://interact.example');
  w.api._onIncomingHostWikiNote(null);
  assert('the host closing the note is posted as null (takes the ring away)', w.posted.length === 2 && w.posted[1].msg.slug === null);
}
{
  const w = makeWikiFollow({ onHost: true });
  w.api._onIncomingHostWikiNote('Home');
  assert('the host machine never follows itself', w.posted.length === 0 && w.api.hostNote() === null);
}
{
  const w = makeWikiFollow({ followed: false });
  w.api._onIncomingHostWikiNote('Home');
  assert('unticked: nothing is posted, the Follow label blinks red',
    w.posted.length === 0 && w.label.classList.contains('follow-blink-red'));
  w.els['wiki-follow-checkbox'].checked = true;
  w.api._onWikiFollowChange(true);
  assert('ticking Follow rings the note the host has open right away',
    w.posted.length === 1 && w.posted[0].msg.slug === 'Home' && w.LS.getWikiFollow() === true);
}
{
  const w = makeWikiFollow({ onWiki: false });
  w.api._onIncomingHostWikiNote('Home');
  assert('on another tab: kept for later, the Wiki entry blinks, nothing posted into a hidden iframe',
    w.posted.length === 0 && w.api.hostNote() === 'Home' && w.nav.classList.contains('wiki-nav-blink'));
  w.api._onIncomingHostWikiNote(null);
  assert('the blink stops once the host closed the note', !w.nav.classList.contains('wiki-nav-blink'));
}
{
  const w = makeWikiFollow({ ready: false });
  w.api._onIncomingHostWikiNote('Home');
  assert('before the wiki graph is up nothing is posted', w.posted.length === 0);
  w.api._onWikiFrameMessage({ source: {}, origin: 'https://interact.example', data: { type: 'wiki-ready' } });
  assert('a message from anything but the wiki iframe is ignored', w.posted.length === 0 && !w.api.isReady());
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-ready' } });
  const follows = w.posted.filter((p) => p.msg.type === 'wiki-follow');
  assert("the wiki's 'ready' sends the host note it missed", follows.length === 1 && follows[0].msg.slug === 'Home');
}
{
  const w = makeWikiFollow({ onHost: true, followed: false, onWiki: false });
  w.api._onIncomingWikiTakeaways(['Self-review']);
  assert('starred notes are posted into the wiki iframe even on the host machine, unticked, on another tab',
    w.posted.length === 1 && w.posted[0].msg.type === 'wiki-takeaways' &&
    w.posted[0].msg.slugs.join() === 'Self-review' && w.posted[0].origin === 'https://interact.example');
  w.api._onIncomingWikiTakeaways(undefined);
  assert('a missing set clears the stars', w.posted.length === 2 && w.posted[1].msg.slugs.length === 0);
}
{
  const w = makeWikiFollow({ ready: false });
  w.api._onIncomingWikiTakeaways(['Self-review', 'Autonomy']);
  assert('before the wiki graph is up no stars are posted', w.posted.length === 0);
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-ready' } });
  const stars = w.posted.filter((p) => p.msg.type === 'wiki-takeaways');
  assert("the wiki's 'ready' sends the stars it missed", stars.length === 1 && stars[0].msg.slugs.join() === 'Self-review,Autonomy');
}
{
  const w = makeWikiFollow({ onHost: true, followed: false, onWiki: false });
  w.api._onIncomingWikiDay([2]);
  assert('the days the trainer shows are posted into the wiki iframe',
    w.posted.length === 1 && w.posted[0].msg.type === 'wiki-day' && w.posted[0].msg.days.join() === '2');
  w.api._onIncomingWikiDay(undefined);
  assert('no days show every day', w.posted.length === 2 && w.posted[1].msg.days.length === 0);
  assert('earlier days shine grey unless the trainer unticked it', w.posted[1].msg.grey_past === true);
  w.api._onIncomingWikiDay([1, 2], false);
  assert("the trainer's 'grey earlier' tick is posted with the days", w.posted.length === 3 && w.posted[2].msg.grey_past === false);
}
{
  const w = makeWikiFollow({ ready: false });
  w.api._onIncomingWikiDay([1]);
  assert('before the wiki graph is up no day is posted', w.posted.length === 0);
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-ready' } });
  const sent = w.posted.filter((p) => p.msg.type === 'wiki-day');
  assert("the wiki's 'ready' sends the day it missed", sent.length === 1 && sent[0].msg.days.join() === '1');
}
{
  const w = makeWikiFollow({ ready: false });
  w.api._onIncomingWikiStars({ 'Self-review': 2 }, ['Self-review']);
  assert('before the wiki graph is up no star counts are posted', w.posted.length === 0);
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-ready' } });
  const sent = w.posted.filter((p) => p.msg.type === 'wiki-stars');
  assert("the wiki's 'ready' sends the star counts and this participant's own stars",
    sent.length === 1 && sent[0].msg.counts['Self-review'] === 2 && sent[0].msg.mine.join() === 'Self-review');
  w.api._onIncomingWikiStars({ 'Self-review': 3 });
  const last = w.posted[w.posted.length - 1].msg;
  assert('a broadcast (counts only) keeps the own stars', last.counts['Self-review'] === 3 && last.mine.join() === 'Self-review');
}
{
  const w = makeWikiFollow({ fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({ counts: { Autonomy: 1 }, mine: ['Autonomy'] }) }) });
  w.api._onWikiFrameMessage({ source: {}, origin: 'https://interact.example', data: { type: 'wiki-star', slug: 'Autonomy', starred: true } });
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://evil.example', data: { type: 'wiki-star', slug: 'Autonomy', starred: true } });
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-star', slug: 42, starred: true } });
  assert('a star from anything but the wiki iframe, or malformed, is never sent', w.fetched.length === 0);
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-star', slug: 'Autonomy', starred: true } });
  pendingAsync.push(new Promise((r) => setTimeout(r, 0)).then(() => {
    const call = w.fetched[0];
    assert("the wiki's star goes out with this participant's id",
      w.fetched.length === 1 && call.url === '/sess1/api/participant/wiki/star' &&
      call.opts.headers['X-Participant-ID'] === 'my-uuid' && JSON.parse(call.opts.body).slug === 'Autonomy');
    const back = w.posted.filter((p) => p.msg.type === 'wiki-stars').pop();
    assert('the saved stars are posted back into the wiki', back && back.msg.mine.join() === 'Autonomy' && back.msg.counts.Autonomy === 1);
  }));
}
{
  const w = makeWikiFollow();
  w.api._onIncomingWikiStars({ Autonomy: 4 }, []);
  w.api._starWikiNote('Autonomy', true);
  pendingAsync.push(new Promise((r) => setTimeout(r, 0)).then(() => {
    const back = w.posted.filter((p) => p.msg.type === 'wiki-stars').pop();
    assert('a star that was not saved: the wiki gets the stored state back', back && back.msg.mine.length === 0 && back.msg.counts.Autonomy === 4);
  }));
}
{
  // A quick star-unstar: the second click waits for the first answer, so the daemon
  // gets them in click order, and the wiki is told only the last answer.
  const answers = [];
  const w = makeWikiFollow({ fetch: () => new Promise((resolve) => answers.push(resolve)) });
  const reply = (mine) => answers.shift()({ ok: true, json: () => Promise.resolve({ counts: { Autonomy: mine.length }, mine }) });
  const tick = () => new Promise((r) => setTimeout(r, 0));
  w.api._starWikiNote('Autonomy', true);
  w.api._starWikiNote('Autonomy', false);
  w.api._onIncomingWikiStars({ Autonomy: 7 }); // a broadcast meanwhile
  const starsPosted = () => w.posted.filter((p) => p.msg.type === 'wiki-stars');
  pendingAsync.push(tick().then(() => {
    assert('quick clicks: only the first is on its way', w.fetched.length === 1 && JSON.parse(w.fetched[0].opts.body).starred === true);
    assert('quick clicks: nothing is posted into the wiki while they are on their way', starsPosted().length === 0);
    reply(['Autonomy']);
    return tick().then(tick);
  }).then(() => {
    assert('quick clicks: the second goes out once the first is answered',
      w.fetched.length === 2 && JSON.parse(w.fetched[1].opts.body).starred === false);
    assert('quick clicks: the first answer is not shown, the star does not flicker', starsPosted().length === 0);
    reply([]);
    return tick().then(tick);
  }).then(() => {
    const sent = starsPosted();
    assert('quick clicks: the wiki gets the last answer, once', sent.length === 1 && sent[0].msg.mine.length === 0);
  }));
}
{
  const w = makeWikiFollow();
  w.api._onIncomingHostWikiNote('Home');
  w.els['wiki-follow-checkbox'].checked = false;
  w.api._onWikiFollowChange(false);
  assert('unticking Follow takes the ring away and is remembered',
    w.posted.length === 2 && w.posted[1].msg.slug === null && w.LS.getWikiFollow() === false);
}

{
  // The wiki's Done button: relayed to the daemon with this participant's UUID, and the
  // private/revealed state carried into the wiki with the stars (Victor, 2026-11-12).
  const w = makeWikiFollow({ ready: true, fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({ done: true, revealed: false }) }) });
  w.api._onIncomingWikiStars({}, ['Autonomy'], 3, false, false);
  const first = w.posted.filter((p) => p.msg.type === 'wiki-stars').pop();
  assert('wiki stars: the private state goes into the wiki', first && first.msg.revealed === false && first.msg.done === false);
  w.api._onWikiFrameMessage({ source: w.frameWindow, origin: 'https://interact.example', data: { type: 'wiki-done', done: true } });
  pendingAsync.push(new Promise((r) => setTimeout(r, 0)).then(() => new Promise((r) => setTimeout(r, 0))).then(() => {
    const call = w.fetched.pop();
    assert('wiki Done: posted to the daemon as this participant',
      call && call.url === '/sess1/api/participant/wiki/done' && call.opts.headers['X-Participant-ID'] === 'my-uuid' &&
      JSON.parse(call.opts.body).done === true);
    const back = w.posted.filter((p) => p.msg.type === 'wiki-stars').pop();
    assert('wiki Done: the wiki is told it was saved', back && back.msg.done === true);
  }));
}

const hostMachineResults = [];
Promise.all([
  runHostMachinePoll({ cookie: '', activeSessionId: 'newone', currentSessionId: 'oldone' })
    .then((r) => hostMachineResults.push(['no cookie => never touches localhost', r.calls.length === 0 && r.navigatedTo === null])),
  runHostMachinePoll({ cookie: 'ON_HOST_MACHINE=true', activeSessionId: 'samest', currentSessionId: 'samest' })
    .then((r) => hostMachineResults.push(['unchanged session => no navigation', r.calls.length === 1 && r.navigatedTo === null && r.removed.length === 0])),
  runHostMachinePoll({ cookie: 'ON_HOST_MACHINE=true', activeSessionId: 'newone', currentSessionId: 'oldone' })
    .then((r) => hostMachineResults.push(['new session => fresh UUID, then navigate', r.navigatedTo === '/newone/' && r.removed.join() === 'workshop_participant_uuid'])),
  ...pendingAsync,
  zipChecks.then((c) => Object.entries(c).forEach(([what, ok]) => hostMachineResults.push(['_zipWithFile: ' + what, ok]))),
]).then(() => {
  hostMachineResults.forEach(([desc, ok]) => assert(desc, ok));
  console.log(`\n${passed} passed, ${failed} failed`);
  if (failed > 0) process.exit(1);
});
