"""The reactions bar's A/B/C/D vote: several letters per participant, a second tap
unticks, anonymous counts, forgotten 5 minutes after the last tick."""
import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient
from unittest.mock import AsyncMock, patch

from daemon.emoji.abcd_poll import IDLE_RESET_S, AbcdPoll


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def poll(clock):
    return AbcdPoll(clock)


def test_several_letters_per_participant_and_untick(poll):
    poll.vote("u1", "🇦")
    poll.vote("u2", "🇦")
    poll.vote("u3", "🇧")
    poll.vote("u1", "🇩")
    assert poll.counts() == {"🇦": 2, "🇧": 1, "🇨": 0, "🇩": 1}
    assert poll.voters() == 3 and poll.mine("u1") == ["🇦", "🇩"]
    poll.vote("u3", "🇧", on=False)  # their only tick gone: no longer a voter
    assert poll.voters() == 2 and poll.counts()["🇧"] == 0 and poll.mine("u3") == []


def test_only_letters_are_votes(poll):
    assert not poll.vote("u1", "❤️")
    assert poll.counts() == {"🇦": 0, "🇧": 0, "🇨": 0, "🇩": 0}
    assert poll.resets_in_s() == 0


def test_resets_five_minutes_after_the_last_vote(poll, clock):
    poll.vote("u1", "🇦")
    clock.t += IDLE_RESET_S - 60
    poll.vote("u2", "🇧")  # a new vote restarts the countdown
    clock.t += 120
    assert poll.counts()["🇦"] == 1 and poll.resets_in_s() == IDLE_RESET_S - 120
    clock.t += IDLE_RESET_S
    assert poll.counts() == {"🇦": 0, "🇧": 0, "🇨": 0, "🇩": 0}
    poll.vote("u3", "🇨")  # the next question starts from zero
    assert poll.counts() == {"🇦": 0, "🇧": 0, "🇨": 1, "🇩": 0}


@pytest.fixture
def client(poll):
    from daemon.emoji import router
    from daemon.participant.state import participant_state
    router.emoji_rate_limiter.reset()
    participant_state.emoji_global_enabled = True
    sent = []
    with patch.object(router, "abcd_poll", poll), \
         patch.object(router, "broadcast", side_effect=sent.append), \
         patch("daemon.emoji.router.notify_host", new_callable=AsyncMock), \
         patch("daemon.addon_bridge_client.send_emoji", return_value=True):
        app = FastAPI()
        app.include_router(router.participant_router)
        yield TestClient(app), sent
    participant_state.emoji_global_enabled = True


def _tick(c, pid, letter, on=True):
    return c.post("/api/participant/emoji/abcd", json={"letter": letter, "on": on}, headers={"X-Participant-ID": pid})


def test_ticking_broadcasts_anonymous_counts_and_unticking_takes_it_back(client, poll):
    c, sent = client
    assert _tick(c, "u1", "🇩").status_code == 204
    assert poll.counts()["🇩"] == 1
    msg = sent[-1]
    assert msg.type == "abcd_poll_updated" and msg.voters == 1 and msg.counts["🇩"] == 1
    assert "u1" not in msg.model_dump_json()
    assert _tick(c, "u1", "🇩", on=False).status_code == 204
    assert poll.counts()["🇩"] == 0


def test_a_plain_reaction_is_not_a_vote(client, poll):
    c, _ = client
    c.post("/api/participant/emoji/reaction", json={"emoji": "🇦"}, headers={"X-Participant-ID": "u1"})
    assert poll.counts()["🇦"] == 0


def test_only_letters_and_a_participant_id(client):
    c, _ = client
    assert _tick(c, "u1", "❤️").status_code == 400
    assert c.post("/api/participant/emoji/abcd", json={"letter": "🇦"}).status_code == 400


def test_no_vote_while_emojis_are_switched_off(client, poll):
    from daemon.participant.state import participant_state
    c, _ = client
    participant_state.emoji_global_enabled = False
    _tick(c, "u1", "🇦")
    assert poll.counts()["🇦"] == 0


# ── yes/no: ✅ 👍 = yes, ❌ = no, people not presses, last answer wins ──

from daemon.emoji.yes_no_poll import YesNoPoll  # noqa: E402


def test_yes_no_counts_people_and_last_answer_wins(clock):
    p = YesNoPoll(clock)
    p.vote("u1", "✅"); p.vote("u1", "✅"); p.vote("u1", "👍")  # one person, three presses
    p.vote("u2", "❌")
    p.vote("u3", "👍")
    assert p.counts() == (2, 1)
    p.vote("u3", "❌")  # changed their mind
    assert p.counts() == (1, 2)
    assert not p.vote("u4", "❤️") and p.counts() == (1, 2)


def test_yes_no_forgets_itself(clock):
    p = YesNoPoll(clock)
    assert p.resets_in_s() == 0
    p.vote("u1", "✅")
    clock.t += IDLE_RESET_S
    assert p.counts() == (0, 0) and p.resets_in_s() == 0


def test_reactions_and_ticks_push_quick_votes_to_the_mac(clock):
    import asyncio
    from daemon.emoji import router
    from daemon.participant.state import participant_state
    yn, ab = YesNoPoll(clock), AbcdPoll(clock)
    router.emoji_rate_limiter.reset()
    participant_state.emoji_global_enabled = True
    pushed = []

    async def go():
        with patch.object(router, "yes_no_poll", yn), patch.object(router, "abcd_poll", ab), \
             patch.object(router, "broadcast"), \
             patch("daemon.emoji.router.notify_host", new_callable=AsyncMock), \
             patch("daemon.addon_bridge_client.send_emoji", return_value=True), \
             patch("daemon.addon_bridge_client.send_quick_votes", side_effect=pushed.append):
            router._quick_votes_throttle._last_run = 0.0
            app = FastAPI()
            app.include_router(router.participant_router)
            from httpx import ASGITransport, AsyncClient
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
                for pid, e in [("u1", "✅"), ("u2", "👍"), ("u2", "👍"), ("u3", "❌"), ("u4", "❤️")]:
                    r = await c.post("/api/participant/emoji/reaction", json={"emoji": e}, headers={"X-Participant-ID": pid})
                    assert r.status_code == 204
                await c.post("/api/participant/emoji/abcd", json={"letter": "🇨"}, headers={"X-Participant-ID": "u1"})
                await asyncio.sleep(0.7)  # the trailing edge of the 0.5 s throttle
    asyncio.run(go())
    last = pushed[-1]
    assert last["type"] == "quick_votes" and (last["yes"], last["no"]) == (2, 1)
    assert last["abcd"] == {"A": 0, "B": 0, "C": 1, "D": 0} and last["abcd_voters"] == 1
    assert last["yes_no_resets_in_s"] == IDLE_RESET_S and last["abcd_resets_in_s"] == IDLE_RESET_S
