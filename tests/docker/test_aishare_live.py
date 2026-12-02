"""Hermetic E2E: AI-share survey — host starts it, participants are routed to
the Activity view and answer the questions one after another, the host reveals
every answer (anonymously) to everyone, then clears it."""
import os
import sys
import json
import urllib.request
import re
import uuid

sys.path.insert(0, "/app")
sys.path.insert(0, "/app/tests")

import pytest  # noqa: I001
from playwright.sync_api import expect, sync_playwright

from pages.host_page import HostPage
from pages.participant_page import ParticipantPage
from session_utils import fresh_session

HOST_USER = os.environ.get("HOST_USERNAME", "host")
HOST_PASS = os.environ.get("HOST_PASSWORD", "host")
BASE = "http://localhost:8000"
DAEMON_BASE = "http://localhost:1234"
SHOTS = os.environ.get("SCREENSHOT_DIR")


def _shot(page, name):
    if SHOTS:
        page.wait_for_timeout(1800)  # let the bell finish rising
        page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)


CHOICES = ["harness_work", "personal_sub", "agents_md", "mcp", "tools", "skill", "plugins", "custom_agent", "code_review", "nontech_pr"]


@pytest.mark.nightly
def test_aishare_survey_one_question_after_another_reveal_and_clear():
    session_id = fresh_session("AiShareE2E")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        host_ctx = browser.new_context(http_credentials={"username": HOST_USER, "password": HOST_PASS},
                                       viewport={"width": 1500, "height": 900})
        host_raw = host_ctx.new_page()
        host_raw.goto(f"{DAEMON_BASE}/host/{session_id}", wait_until="networkidle")
        host = HostPage(host_raw)

        pax = {}
        for name in ("Alice", "Bob"):
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            raw = ctx.new_page()
            raw.goto(f"{BASE}/{session_id}", wait_until="networkidle")
            pax[name] = ParticipantPage(raw)
            pax[name].join(name)
        alice, bob = pax["Alice"], pax["Bob"]
        cards = alice._page.locator("#aishare-questions .aishare-q")
        # Park Bob elsewhere: Start must pull him back to the Activity view.
        bob._page.evaluate("showView('notes')")

        # ── Host starts → everyone lands on the first question only
        host.open_aishare_tab()
        host.start_aishare()
        alice.wait_for_aishare()
        bob.wait_for_aishare()
        expect(cards).to_have_count(1)
        expect(alice._page.locator("#aishare-done")).to_be_hidden()

        # ── A multi's first tick shows the ♡ hearts first; the next question follows 3 s later, ❤️ or not
        harness = alice.aishare_card("harness_work")
        alice.choose_aishare("harness_work", 5)  # Other
        expect(harness).to_have_class(re.compile(r"\bticked\b"))
        alice._page.wait_for_timeout(1500)
        expect(cards).to_have_count(1)
        expect(cards).to_have_count(2, timeout=4000)
        # "Other": an "Any other" box (Add disabled while empty); a value added becomes a chip, ticked
        other_box = harness.locator(".aishare-other input")
        expect(other_box).to_have_attribute("placeholder", "Any other")
        expect(harness.locator(".aishare-other-save")).to_be_disabled()
        other_box.fill("Cursor")
        expect(harness.locator(".aishare-other-save")).to_be_enabled()
        other_box.press("Enter")
        expect(harness.locator(".aishare-other-chip.mine")).to_have_text(["✓ Cursor"])
        expect(other_box).to_have_value("")
        expect(harness.locator(".aishare-opt.selected")).to_have_count(1)
        # Multi: ticking Claude Code / Codex too, next to Other (no ❤️ since the question lost its hint)
        alice.choose_aishare("harness_work", 0)
        expect(harness.locator(".aishare-opt.selected")).to_have_count(2)
        # ── Each next answer brings in the next question
        for i, q in enumerate(CHOICES[1:], start=1):
            alice.choose_aishare(q, {"custom_agent": 1}.get(q, 0))
            expect(cards).to_have_count(i + 2, timeout=5000)
        # Dragging the slider (no release yet) must not unlock the last question
        alice._page.locator("#aishare-slider-ai_generated").evaluate(
            "el => { el.value = 70; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        alice._page.wait_for_timeout(1200)  # the debounced answer goes out and comes back over WS
        expect(cards).to_have_count(len(CHOICES) + 1)
        alice.set_aishare(80)
        expect(cards).to_have_count(len(CHOICES) + 2, timeout=5000)
        expect(alice._page.locator("#aishare-done")).to_be_hidden()
        alice.set_aishare(30, "review")
        # ── Optional: once answered, a press away from the dot answers a range centred on it (30 ± 20)
        review = alice.aishare_card("review")
        expect(review.locator(".aishare-track.answered")).to_have_count(1, timeout=5000)
        box = review.locator(".aishare-track").bounding_box()
        alice._page.mouse.click(box["x"] + 11 + (box["width"] - 22) * 0.5, box["y"] + box["height"] / 2)
        expect(review.locator(".aishare-thumb-val")).to_have_text(re.compile(r"^10…50%"))
        expect(alice._page.locator("#aishare-slider-review")).to_have_value("30")
        if SHOTS:
            review.screenshot(path=f"{SHOTS}/aishare-range.png")
        # ── Then: what burns their time. Until the reveal each sees
        #    only their own 🔥 — no tallies, no re-order — so nobody follows the crowd
        expect(cards).to_have_count(len(CHOICES) + 3, timeout=5000)
        expect(alice._page.locator("#aishare-done")).to_be_hidden()
        expect(alice.pain_ranking().first).to_have_text("Code Review: waiting / performing")
        alice.vote_pain("Context switching")
        expect(alice.aishare_card("devex_pain").locator(".aishare-rank-row.mine", has_text="Context switching")).to_have_count(1)
        # 🔥'd: ideas to try, inside its box; the others show none
        expect(alice.aishare_card("devex_pain").locator(".aishare-rank-row.mine .aishare-rank-tip")).to_contain_text("brain stamina")
        expect(alice.aishare_card("devex_pain").locator(".aishare-rank-tip:not(:empty)")).to_have_count(1)
        expect(alice.pain_ranking().first).to_have_text("Code Review: waiting / performing")
        # ── Last, at the very bottom: the knowledge-base question; answering it finishes the survey
        expect(cards).to_have_count(len(CHOICES) + 4, timeout=5000)
        expect(cards.last).to_have_attribute("data-q", "knowledge_base")
        expect(alice._page.locator("#aishare-done")).to_be_hidden()
        alice.choose_aishare("knowledge_base", 1)
        expect(alice._page.locator("#aishare-done")).to_contain_text("Thank you", timeout=5000)
        # …with confetti over the form (canvas-confetti draws on a canvas it adds to <body>)
        expect(alice._page.locator("body > canvas")).to_have_count(1, timeout=3000)
        alice.add_pain("Too many Jira fields")

        # Bob sees Alice's "Other" value as a chip without ticking Other; typing it again (case aside)
        # just ticks it, a new one adds a chip — live for Alice too, anonymous, no counts until revealed
        bob_harness = bob.aishare_card("harness_work")
        expect(bob_harness.locator(".aishare-other-chip")).to_have_text(["Cursor"], timeout=5000)
        bob_box = bob_harness.locator(".aishare-other input")
        bob_box.fill(" cursor ")
        bob_box.press("Enter")
        bob_box.fill("Zed")
        bob_harness.locator(".aishare-other-save").click()
        expect(bob_harness.locator(".aishare-other-chip")).to_have_text(["✓ Cursor", "✓ Zed"])
        expect(bob_harness.locator('.aishare-opt[data-i="5"]')).to_have_class(re.compile(r"\bselected\b"))  # a chip ticks Other
        expect(harness.locator(".aishare-other-chip")).to_have_text(["✓ Cursor", "Zed"], timeout=5000)
        harness.evaluate("el => el.scrollIntoView({block: 'start'})")
        alice._page.evaluate("document.getElementById('access-duration-toast')?.remove()")
        _shot(alice._page, "aishare-other")
        if SHOTS:
            harness.screenshot(path=f"{SHOTS}/aishare-other-card.png")
        for q in CHOICES:
            bob.choose_aishare(q, 1 if q == "agents_md" else (6 if q == "harness_work" else 0))
        bob.set_aishare(20)
        expect(bob.aishare_card("review")).to_be_visible(timeout=5000)
        bob.set_aishare(40, "review")
        # Bob's 🔥 on Alice's item takes it to the top — for the host; Alice sees no tally, no re-order
        bob.vote_pain("Too many Jira fields")
        bob.choose_aishare("knowledge_base", 0)
        expect(alice.aishare_card("devex_pain").locator(".aishare-status").last).to_have_text("👤 2", timeout=5000)
        expect(alice.pain_ranking().first).to_have_text("Code Review: waiting / performing")
        expect(alice._page.locator("#aishare-questions .aishare-rank-row.custom .aishare-rank-text")).to_have_text("Too many Jira fields")
        expect(alice._page.locator("#aishare-questions .aishare-rank-score", has_text=re.compile(r"\d"))).to_have_count(0)
        expect(host_raw.locator('#aishare-host-results [data-q="devex_pain"] .aishare-bar-label').first).to_have_text("Too many Jira fields", timeout=5000)
        alice.aishare_card("devex_pain").evaluate("el => el.scrollIntoView({block: 'start'})")
        alice._page.evaluate("document.getElementById('access-duration-toast')?.remove()")
        _shot(alice._page, "aishare-pax-ranking")
        # The host deletes an item: gone for everyone
        host_raw.locator('#aishare-host-results [data-q="devex_pain"] .aishare-host-rank-row', has_text="Documentation: missing or obsolete").locator(".aishare-host-rank-del").click()
        expect(alice._page.locator("#aishare-questions .aishare-rank-row", has_text="Documentation: missing or obsolete")).to_have_count(0, timeout=5000)

        # ── Nobody sees the others yet; the host sees everything, anonymously
        expect(host_raw.locator("#aishare-host-status")).to_contain_text("2 participants", timeout=5000)
        expect(alice.aishare_card("ai_generated").locator(".aishare-status")).to_have_text("👤 2", timeout=5000)
        expect(alice._page.locator("#aishare-questions .aishare-plot svg")).to_have_count(0)
        expect(host_raw.locator('#aishare-host-results [data-q="ai_generated"] .aishare-dot')).to_have_count(2)
        expect(host_raw.locator('#aishare-host-results [data-q="agents_md"] .aishare-bar-count')).to_have_text(["1", "1"])
        expect(host_raw.locator('#aishare-host-results [data-q="harness_work"] .aishare-other-chip')).to_have_text(["Cursor ×2", "Zed"])
        _shot(alice._page, "aishare-pax-hidden")

        # ── Host reveals → every question, with results, for everyone
        host.reveal_aishare(True)
        expect(alice.aishare_card("ai_generated").locator(".aishare-dot")).to_have_count(2, timeout=5000)
        expect(bob._page.locator("#aishare-questions .aishare-q")).to_have_count(len(CHOICES) + 4, timeout=5000)
        expect(bob.aishare_card("agents_md").locator(".count")).to_have_text(["1", "1"])
        expect(harness.locator(".aishare-other-chip")).to_have_text(["✓ Cursor×2", "Zed"])  # counts once revealed
        # The leaderboard slides into place; the top 3 (with any 🔥) catch fire
        expect(alice.pain_ranking().first).to_have_text("Too many Jira fields", timeout=5000)
        expect(alice._page.locator("#aishare-questions .aishare-rank-row .aishare-rank-score").first).to_have_text("2")
        expect(alice._page.locator("#aishare-questions .aishare-rank-row.burning")).to_have_count(2)
        expect(alice._page.locator("#aishare-questions .aishare-rank-score", has_text=re.compile(r"\d"))).to_have_count(2)  # no "🔥 0"
        alice.aishare_card("devex_pain").evaluate("el => el.scrollIntoView({block: 'start'})")
        alice._page.wait_for_timeout(600)  # the FLIP slide
        _shot(alice._page, "aishare-pax-ranking-revealed")
        # Anonymous: hovering a dot tells the %, never a name.
        alice._page.wait_for_timeout(1500)  # let the dots land on the curve
        _shot(alice._page, "aishare-pax-revealed")
        alice.aishare_card("harness_work").evaluate("el => el.scrollIntoView({block: 'start'})")
        alice._page.evaluate("document.getElementById('access-duration-toast')?.remove()")
        _shot(alice._page, "aishare-pax-harness")
        expect(alice.aishare_card("ai_generated").locator(".aishare-dot[data-value=\"20\"]")).to_have_attribute("data-tip", "20%")
        expect(alice._page.locator("#activity-aishare-section")).not_to_contain_text("Bob")
        _shot(host_raw, "aishare-host")

        # ── A participant moves a slider after the reveal → others see it live
        bob.set_aishare(55)
        expect(alice.aishare_card("ai_generated").locator('.aishare-dot[data-value="55"]')).to_have_count(1, timeout=5000)

        if SHOTS:
            alice.aishare_card("review").scroll_into_view_if_needed()
            alice._page.wait_for_timeout(1800)
            alice.aishare_card("review").screenshot(path=f"{SHOTS}/aishare-range-revealed.png")

        # ── Refresh keeps Alice's answers, her range and where she had scrolled to
        alice._page.evaluate("(v => v.scrollTop = v.scrollHeight / 2)(document.getElementById('activity-view'))")
        alice._page.wait_for_timeout(300)
        top_before = alice._page.evaluate("document.querySelector('[data-q=\"review\"]').getBoundingClientRect().top")
        alice._page.reload(wait_until="networkidle")
        alice.wait_for_aishare()
        alice._page.wait_for_timeout(2500)  # the restore re-applies until the charts have grown open
        top_after = alice._page.evaluate("document.querySelector('[data-q=\"review\"]').getBoundingClientRect().top")
        assert abs(top_after - top_before) < 4, (top_before, top_after)
        expect(alice.aishare_card("review").locator(".aishare-thumb-val")).to_have_text(re.compile(r"^10…50%"))
        expect(alice._page.locator("#aishare-slider-ai_generated")).to_have_value("80", timeout=5000)
        expect(alice.aishare_card("custom_agent").locator(".aishare-opt.selected")).to_have_attribute("data-i", "1")
        expect(alice.aishare_card("devex_pain").locator(".aishare-rank-row.mine", has_text="Context switching")).to_have_count(1)

        # ── Clear → the activity disappears for everyone
        host.clear_aishare()
        expect(alice._page.locator("#activity-aishare-section")).to_be_hidden(timeout=5000)
        expect(bob._page.locator("#activity-aishare-section")).to_be_hidden(timeout=5000)

        browser.close()


CROWD = [("Ana", 10), ("Bogdan Popescu", 35), ("Cristi", 40), ("Diana", 45), ("Elena Ionescu", 50),
         ("Florin", 55), ("George", 60), ("Horia", 60), ("Ioana", 62), ("Jean-Luc Picard", 65),
         ("Kamil", 70), ("Laura", 70), ("Mihai", 70), ("Nicoleta", 75), ("Ovidiu", 80),
         ("Paula", 80), ("Radu", 85), ("Sorin", 90), ("Tudor", 95), ("Zoe", 30),
         ("Andrei", 20), ("Bianca", 65), ("Cosmin", 55), ("Dan", 100)]


def _post(url, body, pid):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Participant-ID": pid})
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status < 300


@pytest.mark.nightly
def test_aishare_fits_a_crowd_of_25():
    """24 answers seeded over REST + one real browser: every answer is drawn."""
    session_id = fresh_session("AiShareCrowd")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        host_ctx = browser.new_context(http_credentials={"username": HOST_USER, "password": HOST_PASS},
                                       viewport={"width": 1500, "height": 900})
        host_raw = host_ctx.new_page()
        host_raw.goto(f"{DAEMON_BASE}/host/{session_id}", wait_until="networkidle")
        host = HostPage(host_raw)

        raw = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        raw.goto(f"{BASE}/{session_id}", wait_until="networkidle")
        victor = ParticipantPage(raw)
        victor.join("Victor Rentea")

        host.open_aishare_tab()
        host.start_aishare()
        victor.wait_for_aishare()
        for name, value in CROWD:
            pid = str(uuid.uuid4())
            _post(f"{BASE}/{session_id}/api/participant/register", {"name": name}, pid)
            _post(f"{BASE}/{session_id}/api/participant/aishare/value", {"question": "ai_generated", "value": value}, pid)
        expect(host_raw.locator("#aishare-host-status")).to_contain_text("24 participants", timeout=5000)

        host.reveal_aishare(True)  # opens every question, the last slider included
        victor.set_aishare(40)
        # Overlapping answers share a dot with their count inside: no column climbs over the page
        dots = victor.aishare_card("ai_generated").locator(".aishare-dot")
        expect(dots.first).to_be_visible(timeout=5000)
        raw.wait_for_function("""() => [...document.querySelectorAll('[data-q="ai_generated"] .aishare-dot')]
            .reduce((s, d) => s + +d.dataset.count, 0) === 25""", timeout=5000)
        assert dots.count() < 25
        _shot(raw, "aishare-crowd-pax")
        _shot(host_raw, "aishare-crowd-host")
        if SHOTS:
            dark = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="dark").new_page()
            dark.goto(f"{BASE}/{session_id}", wait_until="networkidle")
            ParticipantPage(dark).join("Dark Viewer")
            ParticipantPage(dark).wait_for_aishare()
            _shot(dark, "aishare-crowd-pax-dark")
        browser.close()
