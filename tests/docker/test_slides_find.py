"""
Hermetic E2E test: Cmd/Ctrl+F in the Slides view finds text across the WHOLE deck.

The viewer draws pages lazily, so the browser's own find only sees the pages near
the viewport. The "design-patterns" fixture has 8 pages, each reading
"Page N of 8 - Design Patterns"; "7 of 8" therefore exists on page 7 only, a page
that is not drawn when the deck opens at page 1.
"""

import base64
import os
import sys
import time
import urllib.request

sys.path.insert(0, "/app")
sys.path.insert(0, "/app/tests")

from playwright.sync_api import expect, sync_playwright

from pages.participant_page import ParticipantPage
from session_utils import fresh_session

BASE = "http://localhost:8000"
DAEMON_BASE = os.environ.get("DAEMON_BASE", "http://localhost:1234")
HOST_USER = os.environ.get("HOST_USERNAME", "host")
HOST_PASS = os.environ.get("HOST_PASSWORD", "testpass")
SHOTS = os.environ.get("SCREENSHOT_DIR")
SLUG = "design-patterns"


def _prime(session_id):
    auth = base64.b64encode(f"{HOST_USER}:{HOST_PASS}".encode()).decode()
    req = urllib.request.Request(f"{DAEMON_BASE}/{session_id}/api/slides/check/{SLUG}?force=true",
                                 headers={"Authorization": f"Basic {auth}"})
    urllib.request.urlopen(req, timeout=37)


def _wait(fn, timeout=10.0, msg=""):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.2)
    raise AssertionError(msg or "condition not met")


def test_find_searches_pages_that_are_not_drawn():
    session_id = fresh_session("SlidesFind")
    _prime(session_id)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(viewport={"width": 1280, "height": 800}).new_page()
        page.goto(f"{BASE}/{session_id}", wait_until="networkidle")
        pax = ParticipantPage(page)
        pax.join("Finder")
        pax.open_slide(SLUG)
        page.wait_for_selector("#pdf-pages section.pdf-blank, #pdf-pages section", timeout=10000)

        bar = page.locator("#slides-find")
        expect(bar).not_to_be_visible()
        # Page 7 is far away: not drawn yet.
        assert page.locator('#pdf-pages section[data-page="7"] .textLayer').count() == 0

        page.keyboard.press("Control+f")
        expect(bar).to_be_visible()
        page.keyboard.type("7 of 8")
        expect(page.locator("#slides-find-count")).to_have_text("1 of 1", timeout=10000)

        hit = page.locator('#pdf-pages section[data-page="7"] .textLayer .find-cur')
        expect(hit).to_have_count(1, timeout=10000)
        _wait(lambda: page.evaluate("""() => {
            const r = document.querySelector('.find-cur').getBoundingClientRect();
            const v = document.getElementById('pdf-pages').getBoundingClientRect();
            return r.top >= v.top && r.bottom <= v.bottom;
        }"""), msg="matched text was not scrolled into view")
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/slides-find-light.png")

        # Several matches: the search starts at the page being read (7), next / previous wrap
        # around, Enter and Shift+Enter work too.
        page.fill("#slides-find-input", "design patterns")
        expect(page.locator("#slides-find-count")).to_have_text("7 of 8", timeout=10000)
        page.keyboard.press("Enter")
        expect(page.locator("#slides-find-count")).to_have_text("8 of 8")
        expect(page.locator('#pdf-pages section[data-page="8"] .textLayer .find-cur')).to_have_count(1, timeout=10000)
        page.keyboard.press("Enter")
        expect(page.locator("#slides-find-count")).to_have_text("1 of 8")
        expect(page.locator('#pdf-pages section[data-page="1"] .textLayer .find-cur')).to_have_count(1, timeout=10000)
        page.keyboard.press("Shift+Enter")
        expect(page.locator("#slides-find-count")).to_have_text("8 of 8")
        page.click("#slides-find-next")
        expect(page.locator("#slides-find-count")).to_have_text("1 of 8")

        page.fill("#slides-find-input", "zebra")
        expect(page.locator("#slides-find-count")).to_have_text("No results", timeout=5000)
        expect(page.locator(".textLayer .find-cur, .textLayer .find-hit")).to_have_count(0)

        # Dark theme, for the screenshot.
        page.evaluate("document.documentElement.classList.add('dark'); document.documentElement.classList.remove('light')")
        page.fill("#slides-find-input", "7 of 8")
        expect(page.locator("#slides-find-count")).to_have_text("1 of 1", timeout=10000)
        page.wait_for_timeout(600)
        if SHOTS:
            page.screenshot(path=f"{SHOTS}/slides-find-dark.png")

        page.keyboard.press("Escape")
        expect(bar).not_to_be_visible()
        expect(page.locator(".textLayer .find-cur, .textLayer .find-hit")).to_have_count(0)

        # Outside the Slides view the shortcut is left to the browser.
        page.evaluate("showView('activity')")
        page.wait_for_timeout(300)
        page.keyboard.press("Control+f")
        expect(bar).not_to_be_visible()
        browser.close()
