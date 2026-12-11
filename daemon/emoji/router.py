"""Daemon emoji reaction router — participant endpoint."""
import logging
import os
import time

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from daemon import log as daemon_log
from daemon.emoji.abcd_poll import abcd_poll
from daemon.emoji.catalog import ALLOWED_EMOJI
from daemon.emoji.rate_limit import SlidingWindowRateLimiter, TokenBucket
from daemon.emoji.yes_no_poll import yes_no_poll
from daemon.participant.state import participant_state
from daemon.ws_messages import AbcdPollUpdatedMsg, EmojiCountersUpdatedMsg, EmojiReactionMsg
from daemon.ws_publish import broadcast, notify_host
from railway.shared.throttle import AsyncThrottle

logger = logging.getLogger(__name__)


# ── Pydantic models ──

class EmojiReactionRequest(BaseModel):
    emoji: str

class OkResponse(BaseModel):
    ok: bool = True

class AbcdVoteRequest(BaseModel):
    letter: str = Field(description="🇦, 🇧, 🇨 or 🇩")
    on: bool = Field(default=True, description="true ticks the letter, false unticks it")

class EmojiGlobalStateResponse(BaseModel):
    emoji_global_enabled: bool


# Allow a burst of up to 25 reactions, but no more than 25 per rolling minute
# from a single participant — keyed by participant id (the host is exempt).
EMOJI_RATE_LIMIT = 25
EMOJI_RATE_WINDOW_S = 60.0
emoji_rate_limiter = SlidingWindowRateLimiter(EMOJI_RATE_LIMIT, EMOJI_RATE_WINDOW_S)


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except ValueError:
        return default
    return value if value > 0 else default


# Global cap on the reactions that reach the projected screen, across ALL
# participants. The per-participant limit above is keyed by X-Participant-ID,
# which the caller chooses: anyone holding a leaked session link can rotate it
# and flood the trainer's screen. One shared token bucket bounds the total.
EMOJI_GLOBAL_BURST = _env_float("EMOJI_GLOBAL_BURST", 20.0)
EMOJI_GLOBAL_RATE_PER_S = _env_float("EMOJI_GLOBAL_RATE_PER_S", 8.0)
emoji_global_bucket = TokenBucket(EMOJI_GLOBAL_BURST, EMOJI_GLOBAL_RATE_PER_S)

# Drops over the global cap are logged at most once per interval, with a count.
_GLOBAL_DROP_LOG_INTERVAL_S = 30.0
_global_drops = 0
_global_drop_logged_at = float("-inf")


def _note_global_drop() -> None:
    global _global_drops, _global_drop_logged_at
    _global_drops += 1
    now = time.monotonic()
    if now - _global_drop_logged_at >= _GLOBAL_DROP_LOG_INTERVAL_S:
        daemon_log.info(
            "emoji  ",
            f"🛑 global cap (burst {EMOJI_GLOBAL_BURST:g}, {EMOJI_GLOBAL_RATE_PER_S:g}/s): "
            f"dropped {_global_drops} reaction(s) since the last report",
        )
        _global_drops = 0
        _global_drop_logged_at = now


participant_router = APIRouter(prefix="/api/participant/emoji", tags=["emoji"])


async def _broadcast_emoji_counters_now() -> None:
    counters = dict(participant_state.emoji_counters)
    broadcast(EmojiCountersUpdatedMsg(counters=counters))
    # Persist to session-state.json
    participant_state.persist()


_emoji_throttle = AsyncThrottle(0.5, _broadcast_emoji_counters_now)


def abcd_poll_msg() -> AbcdPollUpdatedMsg:
    counts = abcd_poll.counts()
    return AbcdPollUpdatedMsg(counts=counts, voters=abcd_poll.voters(), resets_in_s=abcd_poll.resets_in_s())


async def _broadcast_abcd_poll_now() -> None:
    broadcast(abcd_poll_msg())


_abcd_throttle = AsyncThrottle(0.5, _broadcast_abcd_poll_now)


def quick_votes_msg() -> dict:
    """The tallies the trainer's Mac shows at the bottom of the screen (victor-mac QuickVotesBar)."""
    yes, no = yes_no_poll.counts()
    counts = abcd_poll.counts()
    return {
        "type": "quick_votes",
        "yes": yes,
        "no": no,
        "yes_no_resets_in_s": yes_no_poll.resets_in_s(),
        "abcd": {"A": counts["🇦"], "B": counts["🇧"], "C": counts["🇨"], "D": counts["🇩"]},
        "abcd_voters": abcd_poll.voters(),
        "abcd_resets_in_s": abcd_poll.resets_in_s(),
    }


async def _send_quick_votes_now() -> None:
    from daemon import addon_bridge_client
    addon_bridge_client.send_quick_votes(quick_votes_msg())


_quick_votes_throttle = AsyncThrottle(0.5, _send_quick_votes_now)


@participant_router.post("/reaction", status_code=204)
async def emoji_reaction(request: Request, body: EmojiReactionRequest):
    """Participant sends an emoji reaction."""
    pid = request.headers.get("x-participant-id")
    if not pid:
        return JSONResponse({"error": "Missing X-Participant-ID"}, status_code=400)

    emoji = body.emoji.strip()
    if emoji not in ALLOWED_EMOJI:
        # Reject anything not offered by the UI — the catalog is the whitelist.
        return JSONResponse({"error": "Emoji not allowed"}, status_code=400)

    # Master switch off: silently drop before any forwarding (host screen +
    # desktop overlay) or counting. 204 is indistinguishable from success, so
    # the participant's local float animation still plays and they stay unaware.
    if not participant_state.emoji_global_enabled:
        return Response(status_code=204)

    # Throttle bursts: cap each participant at 25 reactions/minute. Only the
    # ONE legitimate host id is exempt — matching on the exact "__host__" id, not
    # a "__" prefix, so a crafted "__x" X-Participant-ID can't bypass the limit —
    # and only on the host's own local calls: through Railway the id is whatever
    # the caller typed, so a proxied "__host__" is limited like anyone else.
    from daemon.proxy_handler import RAILWAY_PROXY_MARKER
    host_exempt = pid == "__host__" and not request.headers.get(RAILWAY_PROXY_MARKER)
    if not host_exempt and not emoji_rate_limiter.allow(pid):
        return JSONResponse({"error": "Too many reactions"}, status_code=429)

    # ✅/👍 = yes, ❌ = no: one answer per person, counted even when the global cap
    # below drops the floating emoji — the tally is the point, the animation is not.
    if yes_no_poll.vote(pid, emoji):
        _quick_votes_throttle.schedule()

    # Over the global cap: same silent 204, and nothing else happens — no overlay,
    # no host notify, no talk counter, no per-reaction log line. Checked after the
    # per-participant limit, so one participant mashing the button past their own
    # cap gets 429s that do not drain the room's shared budget.
    if not emoji_global_bucket.allow():
        _note_global_drop()
        return Response(status_code=204)

    # Forward to desktop overlay via addons bridge WS — fire and forget. A stable
    # per-participant colour rides along so the overlay can halo each sender's
    # emojis distinctly (tells apart 5 people from 1 person spamming).
    from daemon import addon_bridge_client
    from daemon.emoji.glow import color_for_participant
    glow = color_for_participant(pid)
    sent = addon_bridge_client.send_emoji(emoji, glow)
    participant_name = participant_state.participant_names.get(
        pid, "Host" if pid == "__host__" else pid
    )
    if not sent:
        logger.warning("Overlay emoji drop: bridge disconnected pid=%s emoji=%r", pid, emoji)
        daemon_log.info("addons   ", f"✗ reaction from {participant_name!r}: {emoji!r} (bridge unavailable)")
    else:
        daemon_log.info("addons   ", f"→ {participant_name!r} reacted {emoji!r}")

    # Forward to host browser (local WS)
    await notify_host(EmojiReactionMsg(emoji=emoji))

    # In talk mode: update cumulative counter and broadcast to all participants
    if participant_state.mode == "talk":
        participant_state.emoji_counters[emoji] = participant_state.emoji_counters.get(emoji, 0) + 1
        _emoji_throttle.schedule()

    return Response(status_code=204)


# ── Host router (called directly on daemon localhost) ──

host_router = APIRouter(prefix="/api/{session_id}/host/emoji", tags=["emoji"])


@host_router.post("/global-toggle", response_model=EmojiGlobalStateResponse)
async def toggle_emoji_global():
    """Host flips the session-wide emoji master switch and persists it."""
    participant_state.emoji_global_enabled = not participant_state.emoji_global_enabled
    enabled = participant_state.emoji_global_enabled

    participant_state.persist()

    daemon_log.info("emoji  ", f"❤️ reactions {'enabled' if enabled else 'disabled'} (master switch)")
    return EmojiGlobalStateResponse(emoji_global_enabled=enabled)


@participant_router.post("/abcd", status_code=204)
async def abcd_vote(request: Request, body: AbcdVoteRequest):
    """Tick or untick a letter of the reactions bar's A/B/C/D vote (several allowed).
    Ticking also sends the letter as a reaction, separately: this only counts."""
    pid = request.headers.get("x-participant-id")
    if not pid:
        return JSONResponse({"error": "Missing X-Participant-ID"}, status_code=400)
    if not participant_state.emoji_global_enabled:
        return Response(status_code=204)  # emojis switched off: no vote either, silently
    if not abcd_poll.vote(pid, body.letter.strip(), body.on):
        return JSONResponse({"error": "Not a letter of the vote"}, status_code=400)
    _abcd_throttle.schedule()
    _quick_votes_throttle.schedule()
    return Response(status_code=204)
