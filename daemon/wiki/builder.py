"""Build a session's wiki/ folder into a static Quartz site.

The wiki is an Obsidian vault written by the training-summarizer skill into the
session folder. Quartz (open source, installed by scripts/setup-quartz.sh) turns it
into browsable HTML with Obsidian's graph view, backlinks and search. One build per
session, from that session's folder only — nothing from other sessions can leak in.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

from daemon.wiki.downloads import write_downloads
from daemon.wiki.star_lines import strip_star_line

ASSETS_DIR = Path(__file__).parent / "quartz"
TOOLTIP_JS = Path(__file__).parents[2] / "static" / "tooltip.js"
BUILD_TIMEOUT_S = 300

# Same exclusions as the materials zip, plus the vault's own settings folder.
_IGNORED = shutil.ignore_patterns(".obsidian", ".DS_Store", "Icon", "Icon\r", "~$*")


class WikiBuildError(RuntimeError):
    """Quartz is missing or the build failed."""


def quartz_dir() -> Path:
    return Path(
        os.environ.get("QUARTZ_DIR") or Path.home() / ".cache" / "training-assistant" / "quartz"
    ).expanduser()


def find_wiki_dir(session_folder: Path | None) -> Path | None:
    if session_folder is None:
        return None
    wiki = session_folder / "wiki"
    return wiki if wiki.is_dir() else None


# Slides and screenshots the summarizer embeds with ![[assets/…]]: re-rendering one
# without touching its page must still republish the site.
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}


def _content_files(wiki_dir: Path):
    for path in wiki_dir.rglob("*"):
        if path.suffix.lower() in {".md", *_IMAGE_SUFFIXES} and ".obsidian" not in path.relative_to(wiki_dir).parts:
            yield path


class Fingerprint(NamedTuple):
    count: int  # pages and images
    newest: int  # mtime_ns of the latest write that changed what the site shows
    digest: str  # what the site is built from: equal digests, same site


# path -> (mtime_ns, size, digest of the page without its star line, mtime_ns that digest dates from)
_page_digests: dict[Path, tuple[int, int, bytes, int]] = {}


def fingerprint(wiki_dir: Path) -> Fingerprint | None:
    """The vault's pages and images, as the site sees them; None if it has no page.

    A stat per file — cheap enough to poll every few seconds. A page is read only when
    its stat changed, and its star line is left out of the digest: the daemon rewrites
    that line on every star, which must not cost a build (star_lines.py).
    """
    count = newest = 0
    pages = False
    combined = hashlib.sha1()
    for path in sorted(_content_files(wiki_dir)):
        try:
            st = path.stat()
            if path.suffix == ".md":
                part, changed = _page_digest(path, st)
            else:
                part, changed = f"{st.st_mtime_ns}:{st.st_size}".encode(), st.st_mtime_ns
        except (OSError, UnicodeDecodeError):
            continue
        pages = pages or path.suffix == ".md"
        count += 1
        newest = max(newest, changed)
        combined.update(path.relative_to(wiki_dir).as_posix().encode() + b"\0" + part + b"\0")
    return Fingerprint(count, newest, combined.hexdigest()) if pages else None


def _page_digest(path: Path, st: os.stat_result) -> tuple[bytes, int]:
    """The page's digest without its star line, and when that digest last changed."""
    cached = _page_digests.get(path)
    if cached and cached[:2] == (st.st_mtime_ns, st.st_size):
        return cached[2], cached[3]
    digest = hashlib.sha1(strip_star_line(path.read_text(encoding="utf-8")).encode()).digest()
    changed = cached[3] if cached and cached[2] == digest else st.st_mtime_ns
    _page_digests[path] = (st.st_mtime_ns, st.st_size, digest, changed)
    return digest, changed


def _prepare_quartz(qdir: Path) -> None:
    if not (qdir / "node_modules").is_dir():
        raise WikiBuildError(f"Quartz is not installed in {qdir} — run scripts/setup-quartz.sh")
    shutil.copy(ASSETS_DIR / "quartz.config.ts", qdir)
    shutil.copy(ASSETS_DIR / "quartz.layout.ts", qdir)
    shutil.copy(ASSETS_DIR / "custom.scss", qdir / "quartz" / "styles" / "custom.scss")
    # The tab's favicon: the participant page's Wiki icon (Material Symbols "hub"), not
    # Quartz's crystal (Victor, 2026-10-21), 256px: the glyph in white on a transparent
    # background (Victor, 2026-10-29 - indigo #818cf8 since 2026-10-23, and white on a
    # #3341a0 square before that).
    shutil.copy(ASSETS_DIR / "icon.png", qdir / "quartz" / "static" / "icon.png")
    for script in ("note-pane.ts", "graph-badges.ts", "graph-takeaway.ts"):
        shutil.copy(ASSETS_DIR / script, qdir / "quartz" / "components" / "scripts" / script)
    # Replaces Quartz's own: the wiki follows the participant page's theme picker.
    shutil.copy(ASSETS_DIR / "darkmode.inline.ts", qdir / "quartz" / "components" / "scripts" / "darkmode.inline.ts")
    # The app's one tooltip component (data-tip), so the wiki doesn't grow a second one.
    shutil.copy(TOOLTIP_JS, qdir / "quartz" / "components" / "scripts" / "tooltip.js")
    patch = subprocess.run(
        [sys.executable, str(ASSETS_DIR / "patch-graph.py"),
         str(qdir / "quartz" / "components" / "scripts" / "graph.inline.ts")],
        capture_output=True, text=True,
    )
    if patch.returncode != 0:
        raise WikiBuildError(f"Graph patch failed: {patch.stderr.strip() or patch.stdout.strip()}")


def build_site(wiki_dir: Path, title: str, out_dir: Path) -> None:
    """Render wiki_dir into out_dir with Quartz. Raises WikiBuildError."""
    qdir = quartz_dir()
    _prepare_quartz(qdir)
    with tempfile.TemporaryDirectory(prefix="wiki-content-") as tmp:
        content = Path(tmp) / "content"
        shutil.copytree(wiki_dir, content, ignore=_IGNORED)
        # The graph shows live counts; a line frozen at build time would contradict it.
        for page in content.rglob("*.md"):
            text = page.read_text(encoding="utf-8")
            if (bare := strip_star_line(text)) != text:
                page.write_text(bare, encoding="utf-8")
        _write_fallback_index(content, title)
        try:
            result = subprocess.run(
                # nice: the build must never make the trainer's machine stutter mid-demo
                ["nice", "-n", "10", "npx", "quartz", "build", "-d", str(content), "-o", str(out_dir)],
                cwd=qdir,
                env={**os.environ, "WIKI_TITLE": title},
                capture_output=True,
                text=True,
                timeout=BUILD_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired as exc:
            raise WikiBuildError(f"Quartz build timed out after {BUILD_TIMEOUT_S}s") from exc
    if result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-15:])
        raise WikiBuildError(f"Quartz build failed:\n{tail}")
    _use_home_as_landing_page(wiki_dir, out_dir)
    write_note_badges(out_dir)
    write_wiki_meta(wiki_dir, out_dir)
    write_downloads(wiki_dir, title, out_dir)


BADGES_FILE = "note-badges.json"
VERSIONS_FILE = "note-versions.json"
META_FILE = "wiki-meta.json"


def write_wiki_meta(wiki_dir: Path, out_dir: Path) -> None:
    """Write {built_at, zoom_chat} for the graph's "LLM-generated from:" Sources badge.

    built_at (UTC, ISO) is shown on the badge, so the room sees how fresh the wiki is.
    zoom_chat says whether any note cites the Zoom chat - the summarizer tags those
    links "💬 Zoom chat" - so the sources list names it only on a day that had one
    (Victor, 2026-12-07).
    """
    zoom_chat = any(
        "zoom chat" in page.read_text(encoding="utf-8", errors="replace").lower()
        for page in wiki_dir.rglob("*.md")
        if ".obsidian" not in page.relative_to(wiki_dir).parts
    )
    meta = {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "zoom_chat": zoom_chat}
    (out_dir / META_FILE).write_text(json.dumps(meta), encoding="utf-8")


class _NoteScan(HTMLParser):
    """Counts pictures, external links and emotional anchors in a page's note.

    Only the note (<article class="popover-hint">): the page chrome around it (sidebar,
    footer) is the same on every page. An anchor is a memorable moment the summarizer
    tags with ⚓ (``⚓ *Fork bomb*``), counted in ``anchors``, or a short played in the
    room, 🎬 (linked to its video or not), counted apart in ``shorts``: the graph draws
    it as an anchor of another colour. A 🎬 link is that short, not a source to read:
    it is not counted as a link.
    """

    def __init__(self) -> None:
        super().__init__()
        self.depth = 0  # >0 while inside the note's <article>
        self.img = False
        self.links = 0
        self.anchors = 0
        self.shorts = 0
        self.link_text: list[str] | None = None  # the open external link's text
        self.note = False  # the page has a note at all
        self._digest = hashlib.sha1()  # its text and pictures: what a reader sees change

    @property
    def version(self) -> str:
        return self._digest.hexdigest()[:10]

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if self.depth:
            self.depth += tag == "article"
            self.img = self.img or tag == "img"
            if tag == "img":
                self._digest.update(f"<img {dict(attrs).get('src')}>".encode())
            if tag == "a" and "external" in classes:
                self.link_text = []
        elif tag == "article" and "popover-hint" in classes:
            self.depth = 1
            self.note = True

    def handle_endtag(self, tag):
        if self.depth and tag == "a" and self.link_text is not None:
            self.links += _SHORT not in "".join(self.link_text)
            self.link_text = None
        if self.depth and tag == "article":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self._digest.update(data.encode())
            self.anchors += data.count(_ANCHOR)
            self.shorts += data.count(_SHORT)
            if self.link_text is not None:
                self.link_text.append(data)


_ANCHOR = "\u2693"  # ⚓
_SHORT = "\U0001F3AC"  # 🎬


def write_note_badges(out_dir: Path) -> None:
    """Write {slug: {img, links, anchors, shorts}} for the graph's badges on its dots (patch-graph.py).

    The graph marks the notes worth opening: one with a picture (a slide, a screenshot),
    how many external links it holds and how many emotional anchors (⚓ moments, 🎬
    shorts). Slugs are Quartz's full slugs (the path
    without .html, as in static/contentIndex.json), which the graph simplifies like its
    node ids. Notes with none of them are left out. index.html is listed too: either it is
    the vault's own index note (node id "/"), or a copy of Home that no dot asks for.

    Next to it, {slug: version} for every note: a digest of its text and pictures. A note
    read on a browser whose version changed since gets a pulsing ✏️ on its dot there
    (note-pane.ts), until it is opened again.
    """
    badges = {}
    versions = {}
    for page in sorted(out_dir.rglob("*.html")):
        slug = page.relative_to(out_dir).with_suffix("").as_posix()
        if slug == "404":
            continue
        scan = _NoteScan()
        scan.feed(page.read_text(encoding="utf-8", errors="replace"))
        if scan.note:
            versions[slug] = scan.version
        if scan.img or scan.links or scan.anchors or scan.shorts:
            badges[slug] = {
                "img": scan.img,
                "links": scan.links,
                "anchors": scan.anchors,
                "shorts": scan.shorts,
            }
    (out_dir / BADGES_FILE).write_text(json.dumps(badges, ensure_ascii=False), encoding="utf-8")
    (out_dir / VERSIONS_FILE).write_text(json.dumps(versions, ensure_ascii=False), encoding="utf-8")


def _write_fallback_index(content: Path, title: str) -> None:
    """Without index.md or Home.md the site root is Quartz's 404 page.

    The summarizer writes Home.md last (or not at all on a partial run), so a vault
    published mid-run would show participants a 404. List every page instead.
    """
    if (content / "index.md").exists() or (content / "Home.md").exists():
        return
    pages = sorted(
        (p.relative_to(content).with_suffix("").as_posix() for p in content.rglob("*.md")),
        key=str.lower,
    )
    links = "\n".join(f"- [[{page}]]" for page in pages)
    (content / "index.md").write_text(f"---\ntitle: {json.dumps(title)}\n---\n\n{links}\n", encoding="utf-8")


SITE_NAME = "Summary Wiki"
TITLE_SUFFIX = f" · {SITE_NAME}"  # must match pageTitleSuffix in quartz/quartz.config.ts


def _use_home_as_landing_page(wiki_dir: Path, out_dir: Path) -> None:
    """The summarizer names the vault's entry page Home.md, not index.md.

    Quartz's site root is index.md. Copying Home's page over the root (same folder
    depth, so its relative links still resolve) keeps Home as the hub node in the
    graph, which renaming it would lose.
    """
    if (wiki_dir / "index.md").exists():
        return
    home = out_dir / "Home.html"
    if home.is_file():
        # The hub page's tab reads "Summary Wiki", not "Home · Summary Wiki".
        page = home.read_text(encoding="utf-8")
        home.write_text(page.replace(f"<title>Home{TITLE_SUFFIX}</title>", f"<title>{SITE_NAME}</title>", 1), encoding="utf-8")
        shutil.copy(home, out_dir / "index.html")


def zip_site(site_dir: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(site_dir.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(site_dir).as_posix())
    return buffer.getvalue()
