import json
import os
import threading
from datetime import datetime
from pathlib import Path

import pytest

from daemon.wiki import builder
from daemon.wiki.publisher import POLL_INTERVAL_S, SETTLE_S, WikiPublisher, session_title


class Clock:
    def __init__(self, now: float):
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _page(folder: Path, name: str, text: str, mtime: float) -> None:
    path = folder / "wiki" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.utime(path, (mtime, mtime))


class Harness:
    """A publisher whose build/upload are recorded, run synchronously."""

    def __init__(self, tmp_path: Path):
        self.folder = tmp_path / "2026-09-25 AI@Rabo"
        self.folder.mkdir()
        self.clock = Clock(1_000_000.0)
        self.builds: list[str] = []
        self.uploads: list[tuple[str, bytes]] = []
        self.changes: list[str | None] = []
        self.fail_build = False
        self.publisher = WikiPublisher(
            upload=lambda sid, payload: self.uploads.append((sid, payload)),
            on_change=self.changes.append,
            build=self._build,
            clock=self.clock,
        )

    def _build(self, wiki_dir: Path, title: str) -> bytes:
        if self.fail_build:
            raise builder.WikiBuildError("boom")
        self.builds.append(title)
        return f"site-{len(self.builds)}".encode()

    def tick(self, session_id="e2etst", folder=None):
        self.clock.advance(POLL_INTERVAL_S)
        self.publisher.tick(session_id, folder or self.folder)

    def page(self, name="Home.md", text="# Home", age=SETTLE_S + 1):
        _page(self.folder, name, text, self.clock.now - age)


@pytest.fixture
def h(tmp_path, monkeypatch):
    # Run the build thread inline so assertions see its effects immediately.
    class _Inline:
        def __init__(self, target, args, **_):
            self._target, self._args = target, args

        def start(self):
            self._target(*self._args)

    monkeypatch.setattr(threading, "Thread", _Inline)
    return Harness(tmp_path)


def test_no_wiki_folder_publishes_nothing(h):
    h.tick()
    assert h.builds == [] and h.changes == []


def test_settled_wiki_is_built_uploaded_and_announced(h):
    h.page()
    h.tick()
    assert h.builds == ["AI@Rabo"]
    assert h.uploads == [("e2etst", b"site-1")]
    assert len(h.changes) == 1 and h.changes[0] is not None
    assert h.publisher.updated_at == h.changes[0]


def test_waits_while_the_summarizer_is_still_writing(h):
    h.page(age=1)
    h.tick()
    assert h.builds == []
    h.clock.advance(SETTLE_S)
    h.tick()
    assert h.builds == ["AI@Rabo"]


def test_unchanged_wiki_is_not_rebuilt(h):
    h.page()
    for _ in range(5):
        h.tick()
    assert len(h.builds) == 1


def test_edited_wiki_is_rebuilt(h):
    h.page()
    h.tick()
    h.page("Chat Memory.md", "# Chat memory")
    h.tick()
    assert len(h.builds) == 2
    assert len(h.changes) == 2


def test_polls_at_most_every_interval(h, monkeypatch):
    calls = []
    monkeypatch.setattr("daemon.wiki.publisher.fingerprint", lambda d: calls.append(d))
    h.page()
    h.tick()
    h.publisher.tick("e2etst", h.folder)  # same instant: skipped
    assert len(calls) == 1


def test_reconnect_resends_the_cached_site_without_rebuilding(h):
    h.page()
    h.tick()
    h.publisher.invalidate()
    h.tick()
    assert len(h.builds) == 1
    assert h.uploads == [("e2etst", b"site-1"), ("e2etst", b"site-1")]


def test_reconnect_before_any_publish_is_a_no_op(h):
    h.publisher.invalidate()
    h.tick()
    assert h.uploads == []


def test_new_session_hides_the_old_wiki_until_its_own_is_built(h, tmp_path):
    h.page()
    h.tick()
    other = tmp_path / "2026-09-26 Other"
    other.mkdir()
    h.tick(session_id="newses", folder=other)
    assert h.changes[-1] is None
    assert h.publisher.updated_at is None
    assert h.uploads[-1][0] == "e2etst"  # nothing uploaded for the new session


def test_deleted_wiki_is_withdrawn(h):
    h.page()
    h.tick()
    (h.folder / "wiki" / "Home.md").unlink()
    h.tick()
    assert h.changes[-1] is None


def test_failed_build_is_not_retried_in_a_loop(h):
    h.fail_build = True
    h.page()
    h.tick()
    h.fail_build = False
    h.tick()
    assert h.builds == []  # same content, still inside the back-off
    assert h.changes == []


def test_obsidian_settings_do_not_count_as_content(tmp_path):
    (tmp_path / ".obsidian").mkdir()
    (tmp_path / ".obsidian" / "workspace.md").write_text("x")
    assert builder.fingerprint(tmp_path) is None
    (tmp_path / "Home.md").write_text("# Home")
    assert builder.fingerprint(tmp_path)[0] == 1


def test_an_embedded_image_counts_as_content_but_not_as_a_page(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "deck-12.png").write_bytes(b"png")
    assert builder.fingerprint(tmp_path) is None  # images alone are not a wiki
    (tmp_path / "Home.md").write_text("# Home")
    before = builder.fingerprint(tmp_path)
    (tmp_path / "assets" / "deck-12.png").write_bytes(b"re-rendered png")
    assert builder.fingerprint(tmp_path) != before


def test_home_page_becomes_the_landing_page(tmp_path):
    wiki_dir, out = tmp_path / "wiki", tmp_path / "out"
    wiki_dir.mkdir()
    out.mkdir()
    (out / "Home.html").write_text("home")
    builder._use_home_as_landing_page(wiki_dir, out)
    assert (out / "index.html").read_text() == "home"


def test_vault_without_home_gets_a_generated_index(tmp_path):
    (tmp_path / "Skills.md").write_text("# Skills")
    (tmp_path / "Hooks.md").write_text("# Hooks")
    builder._write_fallback_index(tmp_path, "AI@JAX")
    index = (tmp_path / "index.md").read_text()
    assert 'title: "AI@JAX"' in index
    assert index.index("[[Hooks]]") < index.index("[[Skills]]")


def test_vault_with_home_gets_no_generated_index(tmp_path):
    (tmp_path / "Home.md").write_text("# Home")
    builder._write_fallback_index(tmp_path, "AI@JAX")
    assert not (tmp_path / "index.md").exists()


def test_explicit_index_is_left_alone(tmp_path):
    wiki_dir, out = tmp_path / "wiki", tmp_path / "out"
    wiki_dir.mkdir()
    out.mkdir()
    (wiki_dir / "index.md").write_text("# Index")
    (out / "index.html").write_text("index")
    (out / "Home.html").write_text("home")
    builder._use_home_as_landing_page(wiki_dir, out)
    assert (out / "index.html").read_text() == "index"


def test_missing_quartz_install_says_how_to_fix_it(tmp_path, monkeypatch):
    monkeypatch.setenv("QUARTZ_DIR", str(tmp_path / "nowhere"))
    with pytest.raises(builder.WikiBuildError, match="setup-quartz.sh"):
        builder.build_site(tmp_path, "t", tmp_path / "out")


@pytest.mark.parametrize(
    "folder, title",
    [("2026-09-25 AI@Rabo", "AI@Rabo"), ("2026-09-21..23 Arch@DB", "Arch@DB"), ("e2e-test", "e2e-test")],
)
def test_session_title_drops_the_date(folder, title):
    assert session_title(Path(folder)) == title


def test_reconnect_retries_a_publish_that_failed_while_railway_was_down(h):
    """Regression: the first upload after a push hit Railway mid-redeploy and then
    sat out the 5-minute back-off although Railway came back seconds later."""
    h.page()
    h.fail_build = True
    h.tick()
    h.fail_build = False
    h.publisher.invalidate()
    h.tick()
    assert h.builds == ["AI@Rabo"]


def test_note_badges_count_pictures_and_external_links_in_the_note_only(tmp_path):
    chrome = '<div class="sidebar"><img src="logo.png"><a class="external" href="https://x">x</a></div>'
    (tmp_path / "Skills.html").write_text(
        f'{chrome}<article class="popover-hint"><p><img src="./assets/slide-3.png"></p>'
        '<a href="https://a" class="external" target="_blank">a</a>'
        '<a href="./Hooks" class="internal">Hooks</a>'
        '<a href="https://b" class="external" target="_blank">b</a></article>'
    )
    (tmp_path / "Hooks.html").write_text(f'{chrome}<article class="popover-hint"><p>plain</p></article>')
    (tmp_path / "talks").mkdir()
    (tmp_path / "talks" / "Demo.html").write_text(
        '<article class="popover-hint"><a class="external" href="https://c">c</a></article>'
    )
    (tmp_path / "404.html").write_text('<article class="popover-hint"><img src="x.png"></article>')
    builder.write_note_badges(tmp_path)
    badges = json.loads((tmp_path / builder.BADGES_FILE).read_text())
    assert badges == {
        "Skills": {"img": True, "links": 2, "anchors": 0, "shorts": 0},
        "talks/Demo": {"img": False, "links": 1, "anchors": 0, "shorts": 0},
    }


def test_note_badges_count_anchors_and_a_played_short_is_not_a_link(tmp_path):
    chrome = '<div class="sidebar">⚓ 🎬 <a class="external" href="https://x">🎬 x</a></div>'
    (tmp_path / "SQL.html").write_text(
        f'{chrome}<article class="popover-hint">'
        '<li>⚓ <em>Query de 3 pagini A4</em>: rescris</li>'
        '<li>Bash. ⚓ <em>Fork bomb</em></li>'
        '<li><a href="https://youtu.be/abc" class="external">🎬 Argentina<svg class="external-icon"></svg></a></li>'
        '<li>🎬 Unlinked short</li>'
        '<a href="https://docs" class="external">docs</a></article>'
    )
    (tmp_path / "Moments.html").write_text(
        '<article class="popover-hint"><p>⚓ <em>Two dice</em></p></article>'
    )
    builder.write_note_badges(tmp_path)
    badges = json.loads((tmp_path / builder.BADGES_FILE).read_text())
    assert badges == {
        "SQL": {"img": False, "links": 1, "anchors": 2, "shorts": 2},
        "Moments": {"img": False, "links": 0, "anchors": 1, "shorts": 0},
    }


def test_note_versions_change_with_the_note_text_or_its_pictures_only(tmp_path):
    def versions(article: str, chrome: str = "") -> dict[str, str]:
        (tmp_path / "Note.html").write_text(f'{chrome}<article class="popover-hint">{article}</article>')
        (tmp_path / "Plain.html").write_text("<p>no note on this page</p>")
        builder.write_note_badges(tmp_path)
        return json.loads((tmp_path / builder.VERSIONS_FILE).read_text())

    first = versions('<p>Lead</p><img src="slide-1.png">')
    assert list(first) == ["Note"]  # a page without a note has no version
    assert versions('<p>Lead</p><img src="slide-1.png">', chrome="<nav>other notes</nav>") == first
    assert versions('<p>Lead, reworded</p><img src="slide-1.png">') != first
    assert versions('<p>Lead</p><img src="slide-2.png">') != first


def test_a_star_is_written_into_its_note_without_a_rebuild(h):
    from daemon.wiki import stars

    stars.forget_cache()
    h.page("Drift.md", "# Drift\n")
    h.tick()
    assert len(h.builds) == 1
    (h.folder / stars.STARS_FILE).write_text('{"stars": {"Drift": ["a", "b"]}}')
    stars.forget_cache()
    stars._version += 1  # what a saved star does
    h.tick()
    h.tick()
    assert (h.folder / "wiki" / "Drift.md").read_text() == "# Drift\n- ⭐ 2\n"
    assert len(h.builds) == 1
    stars.forget_cache()


def test_wiki_meta_says_when_built_and_whether_a_note_cites_the_zoom_chat(tmp_path):
    wiki, out = tmp_path / "wiki", tmp_path / "out"
    wiki.mkdir()
    out.mkdir()
    (wiki / "Hooks.md").write_text("# Hooks\n- [Book](https://x) (💬 Zoom chat)\n")
    builder.write_wiki_meta(wiki, out)
    meta = json.loads((out / builder.META_FILE).read_text())
    assert meta["zoom_chat"] is True
    assert datetime.fromisoformat(meta["built_at"]).tzinfo is not None

    (wiki / "Hooks.md").write_text("# Hooks\n- in-person day, no chat\n")
    builder.write_wiki_meta(wiki, out)
    assert json.loads((out / builder.META_FILE).read_text())["zoom_chat"] is False
