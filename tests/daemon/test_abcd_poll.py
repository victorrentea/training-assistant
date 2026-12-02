"""The reactions bar's A/B/C/D vote: one vote per participant, anonymous counts,
forgotten 5 minutes after the last vote."""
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


def test_counts_one_vote_per_participant_and_a_second_tap_moves_it(poll):
    poll.vote("u1", "🇦")
    poll.vote("u2", "🇦")
    poll.vote("u3", "🇧")
    poll.vote("u1", "🇩")
    assert poll.counts() == {"🇦": 1, "🇧": 1, "🇨": 0, "🇩": 1}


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


def _react(c, pid, emoji):
    return c.post("/api/participant/emoji/reaction", json={"emoji": emoji}, headers={"X-Participant-ID": pid})


def test_a_letter_reaction_votes_and_broadcasts_anonymous_counts(client, poll):
    c, sent = client
    assert _react(c, "u1", "🇩").status_code == 204
    assert poll.counts()["🇩"] == 1
    msg = sent[-1]
    assert msg.type == "abcd_poll_updated" and msg.voters == 1 and msg.counts["🇩"] == 1
    assert "u1" not in msg.model_dump_json()


def test_no_vote_while_emojis_are_switched_off(client, poll):
    from daemon.participant.state import participant_state
    c, _ = client
    participant_state.emoji_global_enabled = False
    _react(c, "u1", "🇦")
    assert poll.counts()["🇦"] == 0
