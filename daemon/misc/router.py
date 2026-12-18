"""Daemon misc router — participant + host endpoints for paste, notes, summary, slides cache."""
import asyncio
import base64
import logging
import time
import urllib.request
from collections import defaultdict
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, HttpUrl

from daemon import files_md as _files_md
from daemon.email_notify import PARTICIPANT_INBOX_ID
from daemon.email_notify import notify as email_notify
from daemon.misc.content_files import (
    get_active_session_folder,
    read_notes_content,
    read_notes_updated_at,
    read_prompts,
    read_summary_payload,
)
from daemon.misc.feedback_form import (
    FEEDBACK_FORM_FILE,
    clear_feedback_form,
    save_feedback_form,
)
from daemon.misc.state import misc_state
from daemon.participant.state import participant_state
from daemon.session import state as session_shared_state
from daemon.slides.models import Deck
from daemon.summary.highlight import REJECTED, HighlightAnchor, apply_highlight_to_file
from daemon.summary.loop import AI_SUMMARY_FILE, get_ai_summary_mtime
from daemon.ws_messages import (
    FeedbackFormUpdatedMsg,
    PasteReceivedMsg,
    SlidesClearedMsg,
    SummaryScrollMsg,
    SummaryScrollPosition,
    SummaryUpdatedMsg,
    TalkNotesReport,
    WikiDay,
    WikiDayMsg,
    WikiNoteMsg,
    WikiNotePosition,
    WikiReveal,
    WikiTakeaways,
    WikiTakeawaysMsg,
    WikiTakeawayToggle,
    WikiTrainerStars,
)
from daemon.ws_publish import broadcast, notify_host

logger = logging.getLogger(__name__)


# ── Pydantic models ──
class PasteRequest(BaseModel):
    text: str

class BugReportDiagnostics(BaseModel):
    """Context the participant page knows about itself, attached to every report.

    Purely descriptive — the daemon never trusts these for any decision, it only
    sanitises them into the mail body (see ``_clean_diagnostic``).
    """
    view: str = ""          # participant tab they were on
    user_agent: str = ""    # navigator.userAgent
    screen: str = ""        # e.g. "1512x982"
    url: str = ""


class BugReportRequest(BaseModel):
    text: str
    diagnostics: BugReportDiagnostics = BugReportDiagnostics()
    #: Optional JPEG screen capture, base64 without the ``data:`` prefix. Mailed
    #: to Victor as an attachment — never stored, never shown to anyone else.
    screenshot: Optional[str] = None

class NotesResponse(BaseModel):
    notes_content: Optional[str] = None

class SummaryPoint(BaseModel):
    text: str
    source: str

class SummaryResponse(BaseModel):
    points: list[SummaryPoint] = []
    raw_markdown: Optional[str] = None
    updated_at: Optional[str] = None

class HighlightRequest(BaseModel):
    """A host-selected passage to wrap in <mark>, as a race-safe text-quote anchor."""
    exact: str
    prefix: str = ""
    suffix: str = ""
    start: Optional[int] = None
    end: Optional[int] = None
    base_rev: Optional[str] = None

class HighlightResponse(BaseModel):
    status: str  # applied | relocated | rejected
    updated_at: Optional[str] = None
    reason: str = ""

class AgendaResponse(BaseModel):
    data: str  # base64-encoded .docx content
    filename: str

class DecksResponse(BaseModel):
    decks: dict[str, Deck] = {}

class PasteEntry(BaseModel):
    id: str
    text: str

class PastsResponse(BaseModel):
    pastes: dict[str, list[PasteEntry]] = {}

class UploadSeenRequest(BaseModel):
    uuid: str
    file_id: str


# ── Participant router (proxied via Railway) ──

participant_router = APIRouter(prefix="/api/participant", tags=["misc"])


@participant_router.post("/paste", status_code=204)
async def paste_text(request: Request, body: PasteRequest):
    """Participant pastes text to be seen by host."""
    pid = request.headers.get("x-participant-id")
    if not pid:
        return JSONResponse({"error": "Missing X-Participant-ID"}, status_code=400)

    text = body.text
    if not text or len(text) > 102400:  # 100KB limit
        return JSONResponse({"error": "Invalid text"}, status_code=400)

    entry = misc_state.add_paste(pid, text)
    if entry is None:
        return JSONResponse({"error": "Paste limit reached (max 10)"}, status_code=409)

    # Send only to host (not broadcast to all participants)
    await notify_host(PasteReceivedMsg(uuid=pid, **entry))

    # And to Victor Mac: a persistent bottom-left pill with a Copy button, so the
    # text lands in the trainer's clipboard without switching to the host panel.
    # Best-effort — the host panel already has it. Never a UUID on this wire.
    from daemon import addon_bridge_client

    sender = (participant_state.participant_names.get(pid) or "").strip() or "Someone"
    if not addon_bridge_client.send_paste_received(sender, text):
        logger.info("Paste pill drop: addons bridge disconnected pid=%s", pid)

    return Response(status_code=204)


#: Named in every bug-report mail so Victor can tell at a glance which of his
#: projects a report belongs to — several of them mail him from the same inbox.
PROJECT_REPO_URL = "https://github.com/victorrentea/training-assistant"

MAX_BUG_REPORT_CHARS = 5000
#: Anti-flood: a bored participant must not be able to bury Victor's inbox
#: mid-workshop. Per-participant, reset when the session folder changes.
MAX_BUG_REPORTS_PER_PARTICIPANT = 5
MIN_SECONDS_BETWEEN_BUG_REPORTS = 20.0
#: The report reaches the daemon inside one Railway→daemon WebSocket frame, and
#: the websockets client caps incoming frames at 1 MiB — keep well clear of it.
#: The page downscales/recompresses its capture to fit under this.
MAX_BUG_SCREENSHOT_B64_CHARS = 700_000
_JPEG_MAGIC = b"\xff\xd8\xff"

def _clean_diagnostic(value: str, limit: int) -> str:
    """Keep printable characters only, then truncate. Diagnostics are attacker-controlled."""
    return "".join(ch for ch in (value or "") if ch.isprintable())[:limit].strip()


def _decode_bug_screenshot(b64: str | None) -> tuple[bool, str | None]:
    """Validate an optional screenshot. Returns (ok, normalised base64 or None).

    Only a real JPEG is accepted, so the attachment cannot smuggle another file
    type into Victor's inbox under a ``.jpg`` name.
    """
    if not b64:
        return True, None
    if len(b64) > MAX_BUG_SCREENSHOT_B64_CHARS:
        return False, None
    try:
        raw = base64.b64decode(b64, validate=True)
    except ValueError:
        return False, None
    if not raw.startswith(_JPEG_MAGIC):
        return False, None
    return True, b64


def _bug_report_rate_limit(pid: str, now: float) -> str | None:
    """Return an error message when this participant may not send another report."""
    sent = misc_state.bug_reports_sent.get(pid, [])
    if len(sent) >= MAX_BUG_REPORTS_PER_PARTICIPANT:
        return f"Report limit reached (max {MAX_BUG_REPORTS_PER_PARTICIPANT} per session)"
    if sent and now - sent[-1] < MIN_SECONDS_BETWEEN_BUG_REPORTS:
        return "Sending too fast — wait a few seconds and try again"
    return None


@participant_router.post("/misc/bug-report", status_code=204)
async def participant_bug_report(request: Request, body: BugReportRequest):
    """Participant reports a bug / requests a feature — emailed straight to Victor.

    SECURITY NOTES
    - The recipient is env-only (NOTIFY_EMAIL); nothing in this request can steer
      where the mail goes.
    - The reporter's name is resolved SERVER-SIDE from the participant id, never
      taken from the body, so a report cannot be signed as somebody else.
    - The mail is plain text and every user-derived fragment that reaches the
      subject goes through header sanitisation, so neither HTML nor extra SMTP
      headers can be injected.
    """
    pid = request.headers.get("x-participant-id")
    if not pid:
        return JSONResponse({"error": "Missing X-Participant-ID"}, status_code=400)

    text = (body.text or "").strip()
    if not text or len(text) > MAX_BUG_REPORT_CHARS:
        return JSONResponse({"error": "Invalid report text"}, status_code=400)

    screenshot_ok, screenshot = _decode_bug_screenshot(body.screenshot)
    if not screenshot_ok:
        return JSONResponse({"error": "Invalid or too large screenshot"}, status_code=400)

    now = time.monotonic()
    limit_error = _bug_report_rate_limit(pid, now)
    if limit_error:
        return JSONResponse({"error": limit_error}, status_code=429)

    session_name = _get_session_name_for_feedback() or "unknown"
    reporter = participant_state.participant_names.get(pid, pid)
    d = body.diagnostics
    # The daemon stamps its own build, rather than asking the page for one: the
    # participant page never defines window.APP_VERSION (only the host pages load
    # version.js), so a client-reported version was reliably empty — and would be
    # attacker-controlled anyway.
    from daemon import host_server
    email_body = "\n".join([
        f"Project:     {PROJECT_REPO_URL}",
        f"Reporter:    {_clean_diagnostic(reporter, 64)}",
        f"Session:     {session_name}",
        f"Tab:         {_clean_diagnostic(d.view, 32)}",
        f"Daemon code: {_clean_diagnostic(host_server.code_timestamp or 'unknown', 40)}",
        f"Browser:     {_clean_diagnostic(d.user_agent, 256)}",
        f"Screen:      {_clean_diagnostic(d.screen, 32)}",
        f"URL:         {_clean_diagnostic(d.url, 256)}",
        f"Screenshot:  {'attached' if screenshot else 'none'}",
        "",
        "── Report ──────────────────────────────────────────",
        text,
    ])
    # Log before sending: if the mail transport is down the report still survives
    # in the daemon log instead of evaporating.
    logger.info("Bug report from participant %s (%s):\n%s", pid, reporter, text)
    sent = email_notify(
        f"🐞 Bug report from {_clean_diagnostic(reporter, 64)} ({session_name})",
        email_body,
        from_inbox=PARTICIPANT_INBOX_ID,
        attachments=[{
            "filename": "screenshot.jpg",
            "content_type": "image/jpeg",
            "content": screenshot,
        }] if screenshot else None,
    )
    if not sent:
        return JSONResponse(
            {"error": "Could not send the email — please tell Victor directly"},
            status_code=503,
        )
    misc_state.bug_reports_sent.setdefault(pid, []).append(now)
    return Response(status_code=204)


def _get_session_name_for_feedback() -> str | None:
    """Return the active session name."""
    from daemon.session import state as session_shared_state
    return session_shared_state.get_active_session_name()


@participant_router.get("/notes", response_model=NotesResponse)
async def get_notes():
    """Get session notes content."""
    return NotesResponse(notes_content=read_notes_content())


@participant_router.get("/summary", response_model=SummaryResponse)
async def get_summary():
    """Get summary points and raw markdown."""
    summary = read_summary_payload()
    return SummaryResponse(
        points=summary["points"],
        raw_markdown=summary["raw_markdown"],
        updated_at=summary["updated_at"],
    )


class FilesMdResponse(BaseModel):
    raw_markdown: str
    updated_at: str | None


@participant_router.get("/files-md", response_model=FilesMdResponse)
async def get_files_md():
    """Return the per-session opened-files.md content with HTML comments stripped."""
    from datetime import datetime, timezone

    from daemon.misc.content_files import get_active_session_folder

    folder = get_active_session_folder()
    if folder is None:
        return FilesMdResponse(raw_markdown=_files_md.EMPTY_STATE, updated_at=None)
    _files_md.migrate_session_if_needed(folder)
    # Trigger a load so any historical noise entries get pruned + auto-saved.
    _files_md._load_doc(folder)
    target = folder / _files_md.session_filename()
    if not target.exists():
        return FilesMdResponse(raw_markdown=_files_md.EMPTY_STATE, updated_at=None)
    raw = target.read_text(encoding="utf-8")
    sanitized = _files_md.sanitize_for_wire(raw)
    iso = datetime.fromtimestamp(target.stat().st_mtime_ns / 1e9, tz=timezone.utc).isoformat()
    return FilesMdResponse(raw_markdown=sanitized, updated_at=iso)


class PromptsResponse(BaseModel):
    prompts: list[str]
    updated_at: str | None


@participant_router.get("/prompts", response_model=PromptsResponse)
async def get_prompts():
    """Return the agent prompts intercepted this session, oldest first.

    They are read back out of the same session notes file the macOS addon
    appends them to (each stamped 🤖), so the room sees exactly what was sent to
    the agent — no second store to keep in sync with the notes.
    """
    return PromptsResponse(prompts=read_prompts(), updated_at=read_notes_updated_at())


@participant_router.get("/slides/decks", response_model=DecksResponse)
async def get_slides_decks():
    """Get slides cache status for all known decks; called on initial page load (decks_updated WS carries full data and replaces polling)."""
    from daemon.slides.router import _slides_updated_with_titles
    return DecksResponse.model_validate({"decks": _slides_updated_with_titles()})


@participant_router.get("/agenda", response_model=AgendaResponse)
async def get_agenda():
    """Serve the agenda .docx as base64-encoded JSON (survives WS proxy)."""
    path = misc_state.agenda_docx_path
    if not path or not path.exists():
        return JSONResponse({"error": "No agenda available"}, status_code=404)
    try:
        raw = path.read_bytes()
        encoded = base64.b64encode(raw).decode("ascii")
        return AgendaResponse(data=encoded, filename=path.name)
    except OSError:
        return JSONResponse({"error": "Failed to read agenda file"}, status_code=500)


# ── Host router (called directly on daemon localhost) ──

host_router = APIRouter(prefix="/api/{session_id}/host", tags=["misc"])


class SlidesClearedResponse(BaseModel):
    ok: bool = True


@host_router.post("/slides/clear", response_model=SlidesClearedResponse)
async def clear_shown_slides():
    """Host wipes the shown slides so the audience starts clean.

    Resets the current slide and the slide history; connected phones drop every
    slide on screen, and one joining afterwards waits for the next slide.
    """
    misc_state.clear_shown_slides()
    broadcast(SlidesClearedMsg())
    from daemon.slides import seen_slides
    seen_slides.service().clear()  # broadcasts the emptied "Seen slides" deck
    from daemon import log
    log.info("slides", "🧹 Shown slides cleared by host")
    return SlidesClearedResponse()


class SlideSeenRequest(BaseModel):
    path: str
    slide_id: int
    slide: int = 0
    deck: str = ""


@host_router.post("/slides/seen", response_model=SlidesClearedResponse)
async def report_slide_seen(request: Request, body: SlideSeenRequest):
    """Report a slide as shown, as Victor Mac's `slide_seen` does — to replay or try
    the "Seen slides" deck by hand. Loopback only."""
    from daemon.proxy_handler import RAILWAY_PROXY_MARKER
    from daemon.slides import seen_slides

    if request.headers.get(RAILWAY_PROXY_MARKER):
        return JSONResponse({"error": "Not available through the proxy"}, status_code=403)
    seen_slides.submit({"phase": "qualified", **body.model_dump()})
    return SlidesClearedResponse()


@host_router.delete("/slides/seen", response_model=SlidesClearedResponse)
async def clear_seen_slides(request: Request):
    """Empty the session's "Seen slides" deck only, leaving the rest of the shown-slides
    state alone. Loopback only."""
    from daemon.proxy_handler import RAILWAY_PROXY_MARKER
    from daemon.slides import seen_slides

    if request.headers.get(RAILWAY_PROXY_MARKER):
        return JSONResponse({"error": "Not available through the proxy"}, status_code=403)
    seen_slides.service().clear()
    return SlidesClearedResponse()


@host_router.get("/pastes", response_model=PastsResponse)
async def get_pastes():
    """Return all pending paste entries grouped by participant uuid."""
    return PastsResponse.model_validate({"pastes": misc_state.paste_texts})


@host_router.get("/notes", response_model=NotesResponse)
async def get_host_notes():
    """Return current session notes content."""
    return NotesResponse(notes_content=read_notes_content())


@host_router.get("/summary", response_model=SummaryResponse)
async def get_host_summary():
    """Return summary points, raw markdown, and updated_at timestamp."""
    summary = read_summary_payload()
    return SummaryResponse(
        points=summary["points"],
        raw_markdown=summary["raw_markdown"],
        updated_at=summary["updated_at"],
    )


# Serializes concurrent highlight applies within the daemon; cross-process races
# (an AI editing ai-summary.md) are handled by the resolver's re-read + relocate.
_highlight_lock = asyncio.Lock()


@host_router.post("/summary/highlight", response_model=HighlightResponse)
async def highlight_summary(body: HighlightRequest):
    """Wrap a host-selected passage of ai-summary.md in <mark>, deterministically.

    Race-safe against a concurrent AI editing the same file: the anchor is
    resolved against the current file at write time, or the request is rejected
    (409) if the passage moved/changed — so content is never scrambled.
    """
    folder = get_active_session_folder()
    if folder is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    anchor = HighlightAnchor(
        exact=body.exact, prefix=body.prefix, suffix=body.suffix,
        start=body.start, end=body.end, base_rev=body.base_rev,
    )
    async with _highlight_lock:
        result = await asyncio.to_thread(
            apply_highlight_to_file, folder / AI_SUMMARY_FILE, anchor
        )
    if result.status == REJECTED:
        return JSONResponse(
            status_code=409, content={"status": REJECTED, "reason": result.reason},
        )
    updated_at = get_ai_summary_mtime(folder)
    broadcast(SummaryUpdatedMsg(updated_at=updated_at))  # participants refresh the summary
    return HighlightResponse(status=result.status, updated_at=updated_at, reason=result.reason)


# Local-only alias for the highlight above, reachable at a simple URL with NO
# {session_id} in the path. A highlight is a host-machine-only action and the
# daemon already serves a single active session, so it needs no session scoping —
# the handler resolves the target file from the active session on its own. The
# host summary page (served from Railway) calls this directly on 127.0.0.1, never
# via the Railway gateway.
local_router = APIRouter(tags=["misc"])


@local_router.post("/summary/highlight", response_model=HighlightResponse)
async def highlight_summary_local(body: HighlightRequest):
    return await highlight_summary(body)


# The host's summary page reports where it is reading; participants who follow
# scroll there. Host-machine only, like the highlight: sent a few times a
# second while the host scrolls, so it stays silent in the log.
@local_router.post("/summary/scroll", response_model=SummaryScrollPosition)
async def summary_scroll_local(body: SummaryScrollPosition):
    misc_state.summary_scroll = body.model_dump()
    broadcast(SummaryScrollMsg(**misc_state.summary_scroll))
    return body


# The host's wiki reports which note it has open (or None once it closes it);
# participants who follow open the same note. Host-machine only, like the summary
# position: the wiki's note-pane.ts calls it on 127.0.0.1, from the participant
# page's Wiki tab and from the wiki opened in a tab of its own alike.
@local_router.post("/wiki/note", response_model=WikiNotePosition)
async def wiki_note_local(body: WikiNotePosition):
    misc_state.wiki_note = body.slug
    broadcast(WikiNoteMsg(slug=body.slug))
    return body


# The trainer stars a wiki note as a key takeaway (or un-stars it): its dot gets a
# filled star and a golden glow on every participant's graph. Host-machine only,
# like the open note above: the star is clickable only in a wiki on his machine
# (ON_HOST_MACHINE), and only his browser reaches 127.0.0.1. Unlike the open note,
# the stars are saved in the session folder, so they outlive a daemon restart and a
# wiki rebuild. The whole set goes out each time, so a missed message heals itself.
@local_router.post("/wiki/takeaway", response_model=WikiTakeaways)
async def wiki_takeaway_local(body: WikiTakeawayToggle):
    from daemon import log
    from daemon.wiki.takeaways import set_takeaway

    slugs = await asyncio.to_thread(set_takeaway, body.slug, body.starred)
    if slugs is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    log.info("wiki", f"{'★ starred' if body.starred else '☆ un-starred'} takeaway: {body.slug}")
    broadcast(WikiTakeawaysMsg(slugs=slugs))
    return WikiTakeaways(slugs=slugs)


# The trainer ticks which workshop days the wiki graph shows ([]: every day): every
# participant's graph keeps only those days' notes, so a two-day wiki stays readable
# while he talks about one of them. His tick in the same pill, grey_past, has the notes
# of the earlier days shine grey instead of gold, for everyone. Host-machine only, like the takeaways; kept in the
# session snapshot, so it outlives the daemon restart a push to main brings.
@local_router.post("/wiki/day", response_model=WikiDay)
async def wiki_day_local(body: WikiDay):
    from daemon import log

    misc_state.wiki_days = body.days
    misc_state.wiki_grey_past = body.grey_past
    log.info(
        "wiki",
        f"📅 graph shows {'days ' + ', '.join(map(str, body.days)) if body.days else 'every day'}"
        f"{', earlier days grey' if body.grey_past else ', every star gold'}",
    )
    broadcast(WikiDayMsg(days=body.days, grey_past=body.grey_past))
    return body


# The trainer's graph: every participant's stars, even while they are hidden from the
# room, and how many clicked Done (🏁). Host-machine only, like the days: polled every
# second or two by the trainer's wiki, embedded or in a tab of its own.
def _trainer_stars() -> WikiTrainerStars:
    from daemon.wiki import stars as wiki_stars

    return WikiTrainerStars(
        counts=wiki_stars.star_counts(),
        starrers=wiki_stars.starrer_count(),
        revealed=wiki_stars.revealed(),
        done_count=wiki_stars.done_count(),
    )


@local_router.get("/wiki/stars", response_model=WikiTrainerStars)
async def wiki_trainer_stars_local():
    return _trainer_stars()


# The trainer shows everyone's stars to everyone, or hides them again (each participant
# then sees only their own, and the 🏁 count starts over): daemon/wiki/stars.py.
@local_router.post("/wiki/reveal", response_model=WikiTrainerStars)
async def wiki_reveal_local(body: WikiReveal):
    from daemon import log
    from daemon.participant.router import wiki_stars_broadcast
    from daemon.wiki import stars as wiki_stars

    if await asyncio.to_thread(wiki_stars.set_revealed, body.revealed) is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    log.info("wiki", "👀 stars shown to everyone" if body.revealed else "🙈 stars hidden: each sees only their own")
    broadcast(wiki_stars_broadcast())
    return _trainer_stars()


# The trainer's Clear by "🏁 N done" (Victor, 2026-12-18): nobody is done any more, the
# stars stay as they are and stay hidden or shown. The broadcast says nobody is done, so
# every participant's Done button goes back to "Done".
@local_router.post("/wiki/done/clear", response_model=WikiTrainerStars)
async def wiki_done_clear_local():
    from daemon import log
    from daemon.participant.router import wiki_stars_broadcast
    from daemon.wiki import stars as wiki_stars

    cleared = await asyncio.to_thread(wiki_stars.clear_done)
    if cleared is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    log.info("wiki", f"🏁 done cleared ({cleared} were done)")
    broadcast(wiki_stars_broadcast())
    return _trainer_stars()


class TalkNotesReportResponse(BaseModel):
    tracked: bool  # the file is the active session's notes (anything else is ignored)
    need_text: bool  # the daemon has no text yet: send the whole file next time


# The trainer's VS Code reports the notes file it has open (cursor, selection,
# folds, text on change); talk phones mirror it. Host-machine only, like the
# summary position: sent on every cursor move, so it stays silent in the log.
@local_router.post("/notes/live", response_model=TalkNotesReportResponse)
async def talk_notes_report_local(body: TalkNotesReport):
    from daemon.misc.talk_notes import apply_report
    return TalkNotesReportResponse(**apply_report(body))


class FeedbackFormRequest(BaseModel):
    title: str
    #: HttpUrl, not str: this endpoint is the single chokepoint through which a
    #: link reaches every participant screen, so the daemon validates the shape
    #: itself rather than trusting its caller (a stray POST of arbitrary text
    #: would otherwise be persisted and broadcast to the whole room).
    #:
    #: Deliberately NOT a host allowlist — do not "harden" this into one. Tying a
    #: generic daemon endpoint to freeonlinesurveys.com would break the day Victor
    #: switches survey tools. Vendor identity and reachability are the calling
    #: skill's job (it checks the host and fetches the link before POSTing here).
    url: HttpUrl


class FeedbackFormResponse(BaseModel):
    title: str
    url: str  # plain string on the wire — participant JS assigns it to nav.href
    created_at: str


class FeedbackFormRetractedResponse(BaseModel):
    #: False when nothing was published — the retraction still succeeded, it
    #: simply had nothing to undo.
    retracted: bool
    #: The link that was taken off the participants' screens. This endpoint
    #: targets "whatever is active" and invites blind retries, so a retry issued
    #: after a session switch destroys the *new* room's legitimate form — the
    #: caller (and the log) must be told which URL actually went.
    url: str | None = None


@local_router.post("/feedback-form", response_model=FeedbackFormResponse)
async def publish_feedback_form(body: FeedbackFormRequest):
    """Publish the end-of-session participant feedback form link.

    Host-machine-local, like /summary/highlight: called by the feedback-form
    skill on 127.0.0.1 once the FOS survey is cloned, retitled and published.
    """
    folder = get_active_session_folder()
    if folder is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    title = body.title.strip()
    # str(): body.url is a pydantic Url object, and everything downstream (the
    # JSON on disk, the WS payload, the response) must carry a plain string.
    url = str(body.url)
    from daemon import log

    created_at = await asyncio.to_thread(save_feedback_form, folder, title, url)
    session_shared_state.set_feedback_url(url)
    log.info("feedback-form", f"↑ Published: {title} → {url}")
    broadcast(FeedbackFormUpdatedMsg(feedback_url=url))  # participants reveal the nav item
    return FeedbackFormResponse(title=title, url=url, created_at=created_at)


# The undo for a wrong publish. Publishing deliberately has no host allowlist
# (vendor identity is the calling skill's job), so a misbehaving caller can land
# any well-formed link on every participant screen; without this route the only
# recovery is to delete the marker file, restart the daemon and ask the whole
# room to reload. The broadcast goes out even when nothing was published — a
# participant showing a link the daemon no longer knows about is exactly the
# state a blind retry is meant to repair.
@local_router.delete("/feedback-form", response_model=FeedbackFormRetractedResponse)
async def retract_feedback_form():
    """Retract the published feedback form link. Idempotent: retracting nothing is not an error."""
    folder = get_active_session_folder()
    if folder is None:
        return JSONResponse(status_code=404, content={"detail": "no active session"})
    from daemon import log

    # Memory and browsers first, disk second. Deleting a file can fail (EPERM, a
    # read-only volume, EISDIR) and this is a recovery endpoint: a disk problem
    # must not block the half of the repair that would still have worked — the
    # link coming off everyone's screen.
    retracted_url = session_shared_state.get_feedback_url()
    session_shared_state.set_feedback_url(None)
    broadcast(FeedbackFormUpdatedMsg(feedback_url=None))  # participants hide the nav item
    try:
        removed = await asyncio.to_thread(clear_feedback_form, folder)
    except OSError as e:
        # The room is clean but the marker survived, so the next restart would
        # resurrect the link — that must be loud, not a 200.
        log.error("feedback-form", f"Retracted {retracted_url} from the room, but {FEEDBACK_FORM_FILE} survived: {e}")
        return JSONResponse(
            status_code=500,
            content={"detail": f"cleared from participants, but {FEEDBACK_FORM_FILE} could not be deleted: {e}"},
        )
    # Always name what went: shared state is the honest record of what the room
    # was actually showing, even when the marker itself was unreadable.
    went = retracted_url or ("an unreadable marker file" if removed else "nothing — none was published")
    log.info("feedback-form", f"↑ Retracted: {went}")
    return FeedbackFormRetractedResponse(retracted=removed, url=retracted_url)


@host_router.post("/uploads/seen", status_code=204)
async def mark_uploaded_file_seen(body: UploadSeenRequest):
    """Mark an uploaded-file indicator as seen by host in daemon session state."""
    target_uuid = (body.uuid or "").strip()
    file_id = str(body.file_id or "").strip()
    if not target_uuid or not file_id:
        return JSONResponse({"error": "uuid and file_id are required"}, status_code=400)
    if not misc_state.mark_uploaded_file_seen(target_uuid, file_id):
        return JSONResponse({"error": "Upload indicator not found"}, status_code=404)
    return Response(status_code=204)


def _fetch_pdf_bytes_from_railway(session_id: str, slug: str) -> bytes:
    """Fetch a cached PDF from Railway. The download endpoint is public (no auth needed)."""
    from daemon.slides.router import _railway_base_url, _ssl_context
    url = f"{_railway_base_url()}/{session_id}/api/slides/download/{slug}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=60.0, context=_ssl_context()) as resp:
        return resp.read()


@host_router.get("/slides-compilation")
async def get_slides_compilation(session_id: str):
    """Compile all viewed slide pages into one PDF and return as a download.

    Long-running: may trigger Railway to download PDFs from Google Drive first.
    Progress is logged to the daemon log.
    """
    from daemon import log
    from daemon.slides.router import download_on_railway

    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        log.error("slides-compile", "pypdf not installed — add to [daemon] extras in pyproject.toml")
        return JSONResponse({"error": "pypdf not available"}, status_code=500)

    # 1. Group slides_viewed by slug, preserving encounter order
    pages_by_slug: dict[str, set[int]] = defaultdict(set)
    slug_order: list[str] = []
    for sv in misc_state.slides_viewed:
        slug = sv.get("slug", "")
        if not slug:
            continue
        if slug not in pages_by_slug:
            slug_order.append(slug)
        page = sv.get("page", 0)
        if page > 0:
            pages_by_slug[slug].add(page)

    if not slug_order:
        return Response(status_code=204)

    # 2. Resolve slugs to catalog entries
    needed: list[dict] = []  # each: {slug, drive_export_url, pages}
    for slug in slug_order:
        catalog_entry = misc_state.slides_catalog.get(slug)
        if not catalog_entry:
            log.error("slides-compile", f"No catalog entry for slug={slug!r} — skipping")
            continue
        pages = pages_by_slug[slug]
        if pages:
            needed.append({"slug": slug, "drive_export_url": catalog_entry.get("drive_export_url", ""), "pages": pages})

    if not needed:
        return Response(status_code=204)

    # 4. Parallel prefetch of PDFs not yet cached on Railway
    total = len(needed)
    uncached = [
        d for d in needed
        if misc_state.slides_updated.get(d["slug"], {}).get("status") != "cached"
    ]
    done_count = total - len(uncached)
    log.info("slides-compile", f"Starting: {total} decks, {len(uncached)} need GDrive download")

    if uncached:
        counter_lock = asyncio.Lock()

        async def _prefetch(deck: dict) -> None:
            nonlocal done_count
            try:
                await asyncio.to_thread(download_on_railway, deck["slug"], deck["drive_export_url"])
            except Exception as exc:
                log.error("slides-compile", f"GDrive download failed for {deck['slug']!r}: {exc}")
            async with counter_lock:
                done_count += 1
                pct = int(done_count * 100 / total)
                log.info("slides-compile", f"Prefetch {done_count}/{total} ({pct}%)")

        await asyncio.gather(*[_prefetch(d) for d in uncached])

    # 5. Fetch PDFs from Railway and extract viewed pages
    writer = PdfWriter()
    total_pages = 0

    for deck in needed:
        slug = deck["slug"]
        pages = sorted(deck["pages"])
        try:
            pdf_bytes = await asyncio.to_thread(_fetch_pdf_bytes_from_railway, session_id, slug)
        except Exception as exc:
            log.error("slides-compile", f"Failed to fetch PDF for {deck['slug']!r}: {exc}")
            continue
        reader = PdfReader(BytesIO(pdf_bytes))
        n = len(reader.pages)
        for p in pages:
            if 1 <= p <= n:
                writer.add_page(reader.pages[p - 1])
                total_pages += 1

    log.info("slides-compile", f"Done — {total_pages} pages compiled from {len(needed)} decks")

    import re

    from daemon.session import state as session_shared_state
    raw_name = session_shared_state.get_active_session_name() or ""
    safe_name = re.sub(r"[^\w\s\-]", "", raw_name).strip().replace(" ", "-")
    filename = f"slides-compilation-{safe_name}.pdf" if safe_name else "slides-compilation.pdf"

    buf = BytesIO()
    writer.write(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
