"""Pydantic models for WebSocket messages sent to participants and the host browser.

Source of truth: docs/participant-ws.yaml and docs/host-ws.yaml (AsyncAPI specs).
The contract test in tests/daemon/test_ws_contract.py validates these registries
against those YAML files — keep them in sync.

Usage:
    from daemon.ws_messages import PARTICIPANT_MESSAGES, HOST_MESSAGES
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, NonNegativeInt, field_validator

from daemon.slides.models import CurrentSlide, Deck

# ── Slides ────────────────────────────────────────────────────────────────────

class SlidesCurrentMsg(BaseModel):
    type: Literal["current_slide_updated"] = "current_slide_updated"
    current_slide: CurrentSlide


class SlidesClearedMsg(BaseModel):
    """Host wiped the shown slides: no current slide, no slide history."""
    type: Literal["slides_cleared"] = "slides_cleared"


class DecksUpdatedMsg(BaseModel):
    type: Literal["decks_updated"] = "decks_updated"
    decks: dict[str, Deck] = {}


# ── Activity ──────────────────────────────────────────────────────────────────

class ActivityUpdatedMsg(BaseModel):
    type: Literal["activity_updated"] = "activity_updated"
    current_activity: str


# ── Identity / Participants ───────────────────────────────────────────────────

class ActiveParticipantsCountUpdatedMsg(BaseModel):
    """Participant-only: total known non-host participant count."""
    type: Literal["active_participants_count_updated"] = "active_participants_count_updated"
    count: int


class SlidesSeenUpdatedMsg(BaseModel):
    """Participant-only: the session's "Seen slides" deck changed (daemon/slides/seen_slides.py).
    The PDF is at /api/slides/download/{slug}; `updated_at` is its version (cache key)."""
    type: Literal["slides_seen_updated"] = "slides_seen_updated"
    slug: str
    count: int
    updated_at: str | None = None


class ParticipantListUpdatedMsg(BaseModel):
    """Host-only: full participant list."""
    type: Literal["participant_list_updated"] = "participant_list_updated"
    participants: list[dict[str, Any]]  # [{uuid, name, score, location, engagement, last_active_at, last_view}]


class ParticipantNamesUpdatedMsg(BaseModel):
    """Participant-facing: the roster's display NAMES only.

    SECURITY: this payload MUST carry display names only — never UUIDs or any
    stable per-user id. A participant's identity is their X-Participant-ID UUID;
    leaking it would let one participant impersonate another. The in-session
    duplicate indicator is deliberately UUID-free — each client counts how many
    times its own name appears in this list (>=2 => duplicate).
    """
    type: Literal["participant_names_updated"] = "participant_names_updated"
    names: list[str]


# ── Quiz ──────────────────────────────────────────────────────────────────────

class QuizQueueUpdatedMsg(BaseModel):
    type: Literal["quiz_queue_updated"] = "quiz_queue_updated"


class QuizOpenedMsg(BaseModel):
    type: Literal["quiz_opened"] = "quiz_opened"
    quiz: dict[str, Any]  # {id, question, options[], multi}


class QuizEndedMsg(BaseModel):
    type: Literal["quiz_ended"] = "quiz_ended"


class QuizCorrectRevealedMsg(BaseModel):
    type: Literal["quiz_correct_revealed"] = "quiz_correct_revealed"
    correct_indices: list[int]


class QuizClearedMsg(BaseModel):
    type: Literal["quiz_cleared"] = "quiz_cleared"


# ── Poll ──────────────────────────────────────────────────────────────────────

class PollOpenedMsg(BaseModel):
    """Bare signal — fires once on Start. Participant resets per-session
    vote tracking. WS order guarantees PollUpdatedMsg arrives next with
    the actual snapshot."""
    type: Literal["poll_opened"] = "poll_opened"


class PollUpdatedMsg(BaseModel):
    """Participant-facing snapshot. Fires on Start, host edits, Stop, and
    participant votes when public=true. `counts` present when the poll is
    public OR has been ended (read-only results); absent → participant
    hides per-option bars. `ended=True` flips the participant UI to a
    read-only results view that lingers until Clear."""
    type: Literal["poll_updated"] = "poll_updated"
    poll: dict[str, Any]              # {question, options, multi, public}
    counts: list[int] | None = None
    ended: bool = False


class PollHostUpdateMsg(BaseModel):
    """Host-only snapshot (sent via notify_host). Always carries full
    counts regardless of public flag. `poll` is None when the draft was
    cleared; `started` reflects whether the poll is currently live;
    `ended` is True once the poll has been stopped but not yet cleared
    (host UI locks edits and keeps showing the results)."""
    type: Literal["poll_host_update"] = "poll_host_update"
    poll: dict[str, Any] | None = None
    started: bool = False
    ended: bool = False
    counts: list[int] = []
    voted_count: int = 0
    participant_counts: list[int] = []   # real-participant counts only (per option)
    host_extras: list[int] = []          # host-added extras (per option); total = participant + extras


# ── AI share (anonymous survey: how much AI is in your code) ─────────────────

class AiShareLink(BaseModel):
    text: str   # the words of the question text that become the link
    url: str


class AiShareOptionGroup(BaseModel):
    label: str          # a sub-heading over consecutive options; each one is shown without this prefix
    options: list[int]  # the indexes of the options under it, in the order shown
    parent: int | None = None  # the option ticked as the heading itself: its sub-options show once it is ticked,
                               # ticking any of them ticks it, unticking it unticks them


class AiShareQuestion(BaseModel):
    id: str
    kind: Literal["slider", "choice", "multi", "ranking"]
    text: str
    options: list[str] | None = None   # choice: the answers, stored as their index; multi: tick any, stored as a bitmask;
                                       # ranking: the items it starts from
    host_options: list[str] | None = None    # choice: the host's results merge some answers into these bars
    host_option_of: list[int] | None = None  # choice: options[i] is counted under host_options[host_option_of[i]]
    other_option: int | None = None          # choice: picking this option opens a free-text box
    other_presets: list[str] | None = None   # "Other" chips offered before anyone typed them (ticked like typed ones)
    group: AiShareOptionGroup | None = None  # multi: some options gathered under a sub-heading (participants only)
    order: list[int] | None = None           # multi: the option indexes in the order shown (new options are appended,
                                             # so stored answers keep their bits); None: as listed
    option_links: list[AiShareLink] | None = None  # turns each `text` inside an option into a link
    hint: str | None = None            # multi: on the right, over the ❤️ column, once anything is ticked;
                                       # a multi without one has no ❤️ and shows its options as "**Key**: detail"
    low: str | None = None             # slider: label at 0%
    high: str | None = None            # slider: label at 100%
    reversed: bool | None = None       # slider: drawn mirrored, 100% at the left edge and 0% at the right (answers stay 0..100)
    future: int | None = None          # slider: from here on the curve is painted green
    future_link: AiShareLink | None = None  # slider: a link under the green slice's % label (the prophecy behind it)
    links: list[AiShareLink] | None = None  # turns each `text` inside the question text into a link
    tips: dict[str, list[str]] | None = None  # ranking: item text → ideas to try, one 💡 line each ([text](https://…) = a link), shown inside the item once 🔥'd


class AiShareRankedItem(BaseModel):
    """One item of a ranking, with its anonymous 🔥 tally."""
    id: int
    text: str
    score: int | None = 0   # how many 🔥 it got; None for participants until revealed
    custom: bool = False    # added by a participant, not one of the presets


class AiShareOtherValue(BaseModel):
    """One distinct value typed under a question's "Other" option — a chip anyone may tick."""
    text: str
    count: int | None = None   # how many ticked it; None for participants until revealed


class AiShareResult(BaseModel):
    """Anonymous results of one question — no names, no UUIDs."""
    id: str
    count: int = 0
    values: list[int] | None = None    # slider: every answer 0..100, sorted
    spans: list[list[int]] | None = None  # slider: every answer as [low, high], sorted; [v, v] for a single value
    counts: list[int] | None = None    # choice/multi: answers per option
    hearts: list[int] | None = None    # multi: ❤️ favourites per option
    others: list[str] | None = None    # choice/multi, host only: every value ticked under the "other" option, once per participant
    other_values: list[AiShareOtherValue] | None = None  # choice/multi: the distinct "other" values (case aside), A→Z;
                                                         # participants get them live (to tick), counts only once revealed
    items: list[AiShareRankedItem] | None = None  # ranking: every item, best score first; participants get no scores until revealed


class AiShareOpenedMsg(BaseModel):
    """Bare signal — fires once on Start. Participants jump to the Activity
    view; AiShareUpdatedMsg follows with the snapshot."""
    type: Literal["aishare_opened"] = "aishare_opened"


class AiShareUpdatedMsg(BaseModel):
    """Participant-facing snapshot. Each result carries only `count` until the
    host reveals the answers; then `values`/`counts` too. A ranking's `items`
    are always there: watching them re-order live is the point."""
    type: Literal["aishare_updated"] = "aishare_updated"
    active: bool
    revealed: bool
    revealed_questions: list[str] = []  # questions the host revealed one by one (all are, once `revealed`)
    questions: list[AiShareQuestion] = []
    results: list[AiShareResult] = []


class AiShareHostUpdateMsg(BaseModel):
    """Host-only snapshot (sent via notify_host). Always carries every answer."""
    type: Literal["aishare_host_update"] = "aishare_host_update"
    active: bool
    revealed: bool
    questions: list[AiShareQuestion] = []
    results: list[AiShareResult] = []


class QuizEndCountdownStartedMsg(BaseModel):
    type: Literal["quiz_end_countdown_started"] = "quiz_end_countdown_started"
    seconds: int
    started_at: str


# ── Scores ────────────────────────────────────────────────────────────────────

class ScoresUpdatedMsg(BaseModel):
    """Score map broadcast.

    SECURITY: the participant-facing frame MUST be keyed by opaque per-session
    score tokens (daemon.scores.snapshot_tokenized()), never UUIDs — each
    participant learns only its OWN token via GET /state (my_score_token) and
    reads its score from scores[my_score_token]. The host frame (notify_host)
    keeps UUID keys since the host is trusted. Both are dict[str, int]; the key
    space differs by channel.
    """
    type: Literal["scores_updated"] = "scores_updated"
    scores: dict[str, int]  # participant: token → score | host: uuid → score


# ── Word Cloud ────────────────────────────────────────────────────────────────

class WordcloudUpdatedMsg(BaseModel):
    """Same structure for both participants and host."""
    type: Literal["wordcloud_updated"] = "wordcloud_updated"
    words: dict[str, int]   # word → count
    word_order: list[str]
    topic: str


# ── Q&A ───────────────────────────────────────────────────────────────────────

class QaUpdatedMsg(BaseModel):
    """Q&A list broadcast — same message TYPE, different payloads per channel.

    SECURITY: the participant-facing `questions` items MUST be UUID-free
    (qa_state.build_question_list_public(): id, text, upvote_count, answered,
    timestamp). The host frame (notify_host) carries the richer host shape with
    author names + UUIDs since the host is trusted. "Is this mine / have I
    upvoted" is resolved server-side per connection via GET /state.
    """
    type: Literal["qa_updated"] = "qa_updated"
    questions: list[dict[str, Any]]


# ── Code Review ───────────────────────────────────────────────────────────────

class CodereviewOpenedMsg(BaseModel):
    type: Literal["codereview_opened"] = "codereview_opened"
    snippet: str
    language: str | None = None


class CodereviewSelectionClosedMsg(BaseModel):
    type: Literal["codereview_selection_closed"] = "codereview_selection_closed"


class CodereviewLineConfirmedMsg(BaseModel):
    type: Literal["codereview_line_confirmed"] = "codereview_line_confirmed"
    line: int


class CodereviewClearedMsg(BaseModel):
    type: Literal["codereview_cleared"] = "codereview_cleared"


class CodereviewSelectionsUpdatedMsg(BaseModel):
    """Host-only: aggregate line selection counts."""
    type: Literal["codereview_selections_updated"] = "codereview_selections_updated"
    line_counts: dict[str, int]  # line → count


# ── Debate ────────────────────────────────────────────────────────────────────

class DebateUpdatedMsg(BaseModel):
    """UUID-free debate state snapshot broadcast to participants.

    SECURITY: delivered identically to every participant, so it carries NO UUIDs.
    Built from DebateState.public_snapshot():
      • side_counts replaces the uuid→side `sides` map (aggregate only);
      • arguments carry upvote_count instead of author_uuid + upvoter lists;
      • champions is side→bool (whether the side is claimed), not side→uuid;
      • the auto_assigned uuid list is omitted.
    Per-viewer facts (my_side, my_is_champion, is_own, has_upvoted) are delivered
    privately via GET /state, never over this frame.
    """
    type: Literal["debate_updated"] = "debate_updated"
    statement: str | None = None
    phase: str | None = None
    side_counts: dict[str, int] = {}
    arguments: list[dict[str, Any]] = []
    champions: dict[str, bool] = {}
    first_side: str | None = None
    round_index: int | None = None
    round_timer_seconds: int | None = None
    round_timer_started_at: str | None = None


class DebateTimerMsg(BaseModel):
    type: Literal["debate_timer"] = "debate_timer"
    round_index: int
    seconds: int
    started_at: str | None = None


class DebateRoundEndedMsg(BaseModel):
    type: Literal["debate_round_ended"] = "debate_round_ended"


# ── Leaderboard ───────────────────────────────────────────────────────────────

class LeaderboardRevealedMsg(BaseModel):
    """Same structure for both participants and host: positions [{rank, name, score}]."""
    type: Literal["leaderboard_revealed"] = "leaderboard_revealed"
    positions: list[dict[str, Any]]


# ── Host-only: Quiz vote tally ────────────────────────────────────────────────

class VoteUpdateMsg(BaseModel):
    type: Literal["vote_update"] = "vote_update"
    voted_count: int


# ── Host-only: Emoji ──────────────────────────────────────────────────────────

class EmojiReactionMsg(BaseModel):
    type: Literal["emoji_reaction"] = "emoji_reaction"
    emoji: str


class EmojiCountersUpdatedMsg(BaseModel):
    """Cumulative emoji reaction counts broadcast to all talk-mode participants."""
    type: Literal["emoji_counters_updated"] = "emoji_counters_updated"
    counters: dict[str, int]


class AbcdPollUpdatedMsg(BaseModel):
    """The reactions bar's A/B/C/D vote: ticks per letter, anonymous. Sent after every tick
    (throttled); the vote forgets itself `resets_in_s` after the last one."""
    type: Literal["abcd_poll_updated"] = "abcd_poll_updated"
    counts: dict[str, int]   # letter emoji (🇦 🇧 🇨 🇩) → how many ticked it, every letter present
    voters: int              # how many ticked at least one letter (several allowed each)
    resets_in_s: int         # seconds until the counts go back to zero, unless someone votes again


# ── Attention (bell + host notifications) ─────────────────────────────────────

class AttentionEnabledMsg(BaseModel):
    """Participant-facing: the host flipped the attention master switch.

    SECURITY: carries a single boolean only — no UUIDs or per-user identifiers.
    Drives live show/hide of the bell button and the notification-permission
    affordance on every connected participant, without a page reload.
    """
    type: Literal["attention_enabled"] = "attention_enabled"
    enabled: bool


class HostNotificationMsg(BaseModel):
    """Participant-facing: the host broadcast a text notification to everyone.

    SECURITY: carries free text + a timestamp only — no UUIDs or per-user
    identifiers. Rendered as a native OS Notification (permission granted) or an
    in-page toast fallback (permission absent), always with a sound.
    """
    type: Literal["host_notification"] = "host_notification"
    text: str
    at: str


class BellRungMsg(BaseModel):
    """Host-only: a participant rang the attention bell (dual-render, mirrors
    the emoji_reaction host message). Carries the resolved display name and an
    ``anonymous`` flag so the host UI can mark auto-assigned (un-named) ringers.
    """
    type: Literal["bell_rung"] = "bell_rung"
    caller: str
    anonymous: bool = False


# ── Secret FX link ────────────────────────────────────────────────────────────

class FxFiredMsg(BaseModel):
    """Host-only: a granted participant pressed the FX button.

    Carries `caller`, the presser's **resolved display name** — never the raw
    UUID as a name, and never a fallback that reveals one. `uuid` rides
    alongside it on purpose: this is a host frame, where UUIDs are expected
    (see test_broadcast_uuid_strip.py::test_host_frames_still_carry_uuid), and
    the roster needs a key to bump the right row's counter.
    """
    type: Literal["fx_fired"] = "fx_fired"
    tile_n: int
    label: str
    at: float
    caller: str = "Someone"
    anonymous: bool = False
    uuid: str | None = None
    count: int = 0


class FxChangedMsg(BaseModel):
    """Participant-facing: something about FX moved — re-read your own /info.

    Deliberately empty. It is broadcast to the whole room, so it cannot name
    who was granted or revoked without breaking the no-UUID-to-participants
    invariant; each page asks about itself over its own authenticated call.
    """
    type: Literal["fx_changed"] = "fx_changed"


class FxCoolingMsg(BaseModel):
    """Participant-facing: the shared lever just fired, so everyone waits.

    One cooldown for the room (see `cooldown_remaining`), which means a press
    by one grantee has to grey out every other grantee's button — otherwise
    they discover the cooldown only by pressing into it. UUID-free: it says how
    long, not who.
    """
    type: Literal["fx_cooling"] = "fx_cooling"
    ready_in_seconds: int


# ── Host-only: Addon bridge status ────────────────────────────────────────────

class OverlayConnectedMsg(BaseModel):
    type: Literal["overlay_connected"] = "overlay_connected"
    overlay_connected: bool


# ── Host-only: Paste & Upload ─────────────────────────────────────────────────

class PasteReceivedMsg(BaseModel):
    type: Literal["paste_received"] = "paste_received"
    uuid: str
    id: str
    text: str


class FileUploadedMsg(BaseModel):
    type: Literal["file_uploaded"] = "file_uploaded"
    uuid: str
    id: str
    filename: str
    size: int
    disk_path: str


# ── Notes & Summary ───────────────────────────────────────────────────────────

class NotesUpdatedMsg(BaseModel):
    type: Literal["notes_updated"] = "notes_updated"
    updated_at: str | None = None  # ISO timestamp of notes file mtime


class NotesAppendedMsg(BaseModel):
    """Participant-only: a fresh snippet was appended to the session notes.

    Drives a copy-friendly toaster so participants can grab the shared text/URL
    without typing. Carries only the newly-appended delta (not the whole file),
    and only for lines the macOS addon stamped with a source marker (🤖 prompt /
    📋 sent by hand) — lines typed into the notes file by hand stay private.
    """
    type: Literal["notes_appended"] = "notes_appended"
    text: str  # the newly-appended snippet (bullet stripped, trimmed, source marker kept)
    at: str  # ISO timestamp when the daemon observed the append


class SummaryUpdatedMsg(BaseModel):
    type: Literal["summary_updated"] = "summary_updated"
    updated_at: str | None = None  # ISO timestamp of ai-summary.md mtime


class SummaryScrollPosition(BaseModel):
    """Where the host is reading in the summary, in terms every client can resolve.

    Not pixels: participants differ in width, zoom and which bullets they have
    expanded, so the position names the bullet at the top of the host's view.
    """
    block_key: str = Field(min_length=1, max_length=64)  # data-key of the top-level summary block
    path: list[NonNegativeInt] = Field(default=[], max_length=12)  # bullet indices from that block down to the anchor
    within: float = Field(default=0.0, ge=0.0, le=1.0)   # fraction of the anchor already scrolled past the top
    summary_updated_at: str | None = Field(default=None, max_length=64)  # summary version the host had rendered


class SummaryScrollMsg(SummaryScrollPosition):
    type: Literal["summary_scroll"] = "summary_scroll"


# A Quartz simple slug ("Concepts/Clean-Code", or "/" for the site root): a path
# inside the wiki site, never a URL. A follower fetches the note at this path
# relative to its own wiki page, so no scheme, query, fragment, backslash or
# control character (the pattern), and no "//host" or ".." step (the validator:
# the schema regex engine has no look-ahead).
WIKI_SLUG_PATTERN = r"^[^\x00-\x1f\x7f:\\?#]+$"


class WikiNotePosition(BaseModel):
    """Which wiki note the host has open in the graph's popover; None when none is."""
    slug: str | None = Field(default=None, min_length=1, max_length=300, pattern=WIKI_SLUG_PATTERN)

    @field_validator("slug")
    @classmethod
    def _stays_inside_the_site(cls, slug: str | None) -> str | None:
        if slug is not None and (slug.startswith("//") or ".." in slug):
            raise ValueError("a wiki slug is a path inside the site")
        return slug


class WikiNoteMsg(WikiNotePosition):
    type: Literal["wiki_note"] = "wiki_note"


class WikiTakeawayToggle(BaseModel):
    """The trainer stars (or un-stars) a wiki note as a key takeaway of the session."""
    slug: str = Field(min_length=1, max_length=300, pattern=WIKI_SLUG_PATTERN)
    starred: bool

    @field_validator("slug")
    @classmethod
    def _stays_inside_the_site(cls, slug: str) -> str:
        if slug.startswith("//") or ".." in slug:
            raise ValueError("a wiki slug is a path inside the site")
        return slug


class WikiTakeaways(BaseModel):
    """Every wiki note the trainer starred as a key takeaway, sorted."""
    slugs: list[str] = Field(default_factory=list, max_length=1000)


class WikiTakeawaysMsg(WikiTakeaways):
    type: Literal["wiki_takeaways"] = "wiki_takeaways"


class WikiDay(BaseModel):
    """The workshop days whose notes the wiki graph shows to everyone; empty: every day."""
    days: list[Annotated[int, Field(ge=1, le=31)]] = Field(default_factory=list, max_length=31)
    # While two days or more show, the notes taught only on an earlier day shine grey, so
    # today's stars stand out in gold; off: every star gold. The trainer's tick, for everyone.
    grey_past: bool = True

    @field_validator("days")
    @classmethod
    def _sorted_once(cls, days: list[int]) -> list[int]:
        return sorted(set(days))


class WikiDayMsg(WikiDay):
    type: Literal["wiki_day"] = "wiki_day"


class WikiStarToggle(BaseModel):
    """A participant stars (or un-stars) a wiki note as interesting, for the whole group."""
    slug: str = Field(min_length=1, max_length=300, pattern=WIKI_SLUG_PATTERN)
    starred: bool

    @field_validator("slug")
    @classmethod
    def _stays_inside_the_site(cls, slug: str) -> str:
        if slug.startswith("//") or ".." in slug:
            raise ValueError("a wiki slug is a path inside the site")
        return slug


class WikiStarCounts(BaseModel):
    """How many participants starred each wiki note (notes nobody starred are left out).

    Counts only, never who. Until the trainer reveals them, a participant gets only
    their own stars here (each as 1), and the broadcast none (daemon/wiki/stars.py)."""
    counts: dict[str, int] = Field(default_factory=dict)
    # How many participants starred at least one note (a badge under the graph).
    starrers: int = 0
    # Whether everyone sees everyone's stars; False: each sees only their own.
    revealed: bool = False


class WikiStars(WikiStarCounts):
    """The counts, plus the notes the asking participant starred themselves."""
    mine: list[str] = Field(default_factory=list)
    # Whether the asking participant clicked Done this round.
    done: bool = False


class WikiStarsMsg(WikiStarCounts):
    type: Literal["wiki_stars"] = "wiki_stars"
    # Whether anyone clicked Done this round. False: nobody is, so every participant's
    # Done button goes back to "Done" - after the trainer's Clear, or a new round.
    anyone_done: bool = False


class WikiTrainerStars(WikiStarCounts):
    """What the trainer's graph shows: every star even while hidden, and the 🏁 count."""
    done_count: int = 0


class WikiReveal(BaseModel):
    """The trainer shows everyone's stars to everyone (True), or hides them again."""
    revealed: bool


class WikiDoneToggle(BaseModel):
    """A participant is done looking through the wiki (True), or takes it back."""
    done: bool


# ── Talk notes (the trainer's notes file, shown live on the talk phones) ─────────

TALK_NOTES_MAX_CHARS = 200_000
TALK_NOTES_MAX_LINES = 20_000


class TalkNotesSelection(BaseModel):
    """A non-empty text selection in the notes, 0-based, end exclusive."""
    start_line: NonNegativeInt = Field(le=TALK_NOTES_MAX_LINES)
    start_char: NonNegativeInt = Field(le=TALK_NOTES_MAX_CHARS)
    end_line: NonNegativeInt = Field(le=TALK_NOTES_MAX_LINES)
    end_char: NonNegativeInt = Field(le=TALK_NOTES_MAX_CHARS)


class TalkNotesCursor(BaseModel):
    """Where the trainer is in the notes: cursor line, selection, folded headers."""
    line: NonNegativeInt = Field(default=0, le=TALK_NOTES_MAX_LINES)  # 0-based cursor line
    selection: TalkNotesSelection | None = None
    # 0-based header lines of the regions the trainer has collapsed in VS Code
    collapsed: list[NonNegativeInt] = Field(default=[], max_length=TALK_NOTES_MAX_LINES)


class TalkNotesReport(TalkNotesCursor):
    """What the trainer's VS Code reports about the notes file it has open."""
    path: str = Field(min_length=1, max_length=4096)  # absolute path of the file
    # The whole file, only when it changed since the last report (or when the
    # daemon asked for it with need_text); None otherwise.
    text: str | None = Field(default=None, max_length=TALK_NOTES_MAX_CHARS)
    # The VS Code window is focused with this file active: the trainer is
    # presenting from the notes now, not from the slides.
    focused: bool = False


class TalkNotesMsg(TalkNotesCursor):
    """Talk phones: the trainer moved in the notes, folded something, or edited them."""
    type: Literal["talk_notes"] = "talk_notes"
    revision: NonNegativeInt = 0  # bumps on every text change
    # The new text when this message carries an edit; None for a cursor-only move
    text: str | None = Field(default=None, max_length=TALK_NOTES_MAX_CHARS)


class PresenterViewMsg(BaseModel):
    """Talk phones: the trainer switched between presenting slides and notes."""
    type: Literal["presenter_view"] = "presenter_view"
    view: Literal["slides", "notes"]


class AgendaUpdatedMsg(BaseModel):
    type: Literal["agenda_updated"] = "agenda_updated"
    has_agenda: bool = False  # whether an agenda .docx is available in the session folder


class WikiUpdatedMsg(BaseModel):
    """Participant-only: the session wiki was (re)published, or withdrawn with None."""
    type: Literal["wiki_updated"] = "wiki_updated"
    updated_at: str | None = None  # ISO timestamp of the last successful publish


class FeedbackFormUpdatedMsg(BaseModel):
    """Participant-only: the end-of-session feedback form link changed.

    Sent when the form is published, and again with None when it is retracted.
    """
    type: Literal["feedback_form_updated"] = "feedback_form_updated"
    feedback_url: str | None = None  # published FOS survey URL, None when cleared


# ── Files ─────────────────────────────────────────────────────────────────────

class PromptsCountUpdatedMsg(BaseModel):
    """Participant-only: total number of agent prompts intercepted this session.

    Sourced from the 🤖-stamped lines of the session notes, so it moves the
    moment the trainer confirms a captured prompt on the bottom-left pill.
    """
    type: Literal["prompts_count_updated"] = "prompts_count_updated"
    count: int


class FilesCountUpdatedMsg(BaseModel):
    """Participant-only: total number of files opened this session."""
    type: Literal["files_count_updated"] = "files_count_updated"
    count: int


# ── Host-only: Talk presentation ──────────────────────────────────────────────

class TalkPdfReadyMsg(BaseModel):
    type: Literal["talk_pdf_ready"] = "talk_pdf_ready"
    slug: str


class TalkPdfFailedMsg(BaseModel):
    type: Literal["talk_pdf_failed"] = "talk_pdf_failed"


# ── Addons inbound ───────────────────────────────────────────────────────────

class GitFileOpenedMsg(BaseModel):
    """Inbound message from macOS addon when user opens a file in IntelliJ."""
    type: Literal["git_file_opened"]
    url: str
    branch: str
    file: str
    file_url: str | None = None


class GitFileCheckMsg(BaseModel):
    """Inbound from the macOS addon: would this file be listed? (before its pill)"""
    type: Literal["git_file_check"]
    id: str
    url: str
    file: str


class GitFileCheckResultMsg(BaseModel):
    """Outbound to the macOS addon: the answer to `git_file_check`."""
    type: Literal["git_file_check_result"] = "git_file_check_result"
    id: str
    listed: bool


# ── Cross-cutting ────────────────────────────────────────────────────────────

class ReloadMsg(BaseModel):
    type: Literal["reload"] = "reload"


# ── Registries ────────────────────────────────────────────────────────────────

PARTICIPANT_MESSAGES: dict[str, type[BaseModel]] = {
    # Slides
    "current_slide_updated": SlidesCurrentMsg,
    "slides_cleared": SlidesClearedMsg,
    "decks_updated": DecksUpdatedMsg,
    # Activity
    "activity_updated": ActivityUpdatedMsg,
    # Identity
    "active_participants_count_updated": ActiveParticipantsCountUpdatedMsg,
    "participant_names_updated": ParticipantNamesUpdatedMsg,
    "slides_seen_updated": SlidesSeenUpdatedMsg,
    # Quiz
    "quiz_opened": QuizOpenedMsg,
    "quiz_ended": QuizEndedMsg,
    "quiz_correct_revealed": QuizCorrectRevealedMsg,
    "quiz_cleared": QuizClearedMsg,
    "quiz_end_countdown_started": QuizEndCountdownStartedMsg,
    # Poll
    "poll_opened": PollOpenedMsg,
    "poll_updated": PollUpdatedMsg,
    # AI share
    "aishare_opened": AiShareOpenedMsg,
    "aishare_updated": AiShareUpdatedMsg,
    # Scores
    "scores_updated": ScoresUpdatedMsg,
    # Word Cloud
    "wordcloud_updated": WordcloudUpdatedMsg,
    # Q&A
    "qa_updated": QaUpdatedMsg,
    # Code Review
    "codereview_opened": CodereviewOpenedMsg,
    "codereview_selection_closed": CodereviewSelectionClosedMsg,
    "codereview_line_confirmed": CodereviewLineConfirmedMsg,
    "codereview_cleared": CodereviewClearedMsg,
    # Debate
    "debate_updated": DebateUpdatedMsg,
    "debate_timer": DebateTimerMsg,
    "debate_round_ended": DebateRoundEndedMsg,
    # Leaderboard
    "leaderboard_revealed": LeaderboardRevealedMsg,
    # Notes & Summary
    "notes_updated": NotesUpdatedMsg,
    "notes_appended": NotesAppendedMsg,
    "summary_updated": SummaryUpdatedMsg,
    "summary_scroll": SummaryScrollMsg,
    "agenda_updated": AgendaUpdatedMsg,
    "feedback_form_updated": FeedbackFormUpdatedMsg,
    "wiki_updated": WikiUpdatedMsg,
    "wiki_note": WikiNoteMsg,
    "wiki_takeaways": WikiTakeawaysMsg,
    "wiki_day": WikiDayMsg,
    "wiki_stars": WikiStarsMsg,
    "talk_notes": TalkNotesMsg,
    "presenter_view": PresenterViewMsg,
    # Files
    "files_count_updated": FilesCountUpdatedMsg,
    # Prompts
    "prompts_count_updated": PromptsCountUpdatedMsg,
    # Emoji
    "emoji_counters_updated": EmojiCountersUpdatedMsg,
    "abcd_poll_updated": AbcdPollUpdatedMsg,
    # Attention (bell + host notifications)
    "attention_enabled": AttentionEnabledMsg,
    "host_notification": HostNotificationMsg,
    # FX button (host-granted)
    "fx_changed": FxChangedMsg,
    "fx_cooling": FxCoolingMsg,
    # Cross-cutting
    "reload": ReloadMsg,
}

HOST_MESSAGES: dict[str, type[BaseModel]] = {
    # Slides
    "decks_updated": DecksUpdatedMsg,
    # Quiz
    "quiz_queue_updated": QuizQueueUpdatedMsg,
    "vote_update": VoteUpdateMsg,
    # Poll
    "poll_host_update": PollHostUpdateMsg,
    # AI share
    "aishare_host_update": AiShareHostUpdateMsg,
    # Word Cloud
    "wordcloud_updated": WordcloudUpdatedMsg,
    # Q&A
    "qa_updated": QaUpdatedMsg,
    # Code Review
    "codereview_selections_updated": CodereviewSelectionsUpdatedMsg,
    # Emoji
    "emoji_reaction": EmojiReactionMsg,
    # Attention (bell dual-render)
    "bell_rung": BellRungMsg,
    # Paste & Upload
    "paste_received": PasteReceivedMsg,
    "file_uploaded": FileUploadedMsg,
    # Participants
    "participant_list_updated": ParticipantListUpdatedMsg,
    # Notes & Summary
    "notes_updated": NotesUpdatedMsg,
    "summary_updated": SummaryUpdatedMsg,
    # Talk presentation
    "talk_pdf_ready": TalkPdfReadyMsg,
    "talk_pdf_failed": TalkPdfFailedMsg,
    # FX button (host-granted)
    "fx_fired": FxFiredMsg,
    # Cross-cutting
    "reload": ReloadMsg,
}

# Feature-classification metadata used by docs generators.
# Keep these maps in sync with PARTICIPANT_MESSAGES / HOST_MESSAGES.
PARTICIPANT_MESSAGE_FEATURES: dict[str, str] = {
    # Slides
    "current_slide_updated": "slides",
    "slides_cleared": "slides",
    "decks_updated": "slides",
    # Activity
    "activity_updated": "activity",
    # Identity
    "active_participants_count_updated": "identity",
    "participant_names_updated": "identity",
    "slides_seen_updated": "slides",
    # Quiz
    "quiz_opened": "quiz",
    "quiz_ended": "quiz",
    "quiz_correct_revealed": "quiz",
    "quiz_cleared": "quiz",
    "quiz_end_countdown_started": "quiz",
    # Poll
    "poll_opened": "poll",
    "poll_updated": "poll",
    # AI share
    "aishare_opened": "aishare",
    "aishare_updated": "aishare",
    # Scores & Leaderboard
    "scores_updated": "scores_leaderboard",
    "leaderboard_revealed": "scores_leaderboard",
    # Word Cloud
    "wordcloud_updated": "wordcloud",
    # Q&A
    "qa_updated": "qa",
    # Code Review
    "codereview_opened": "codereview",
    "codereview_selection_closed": "codereview",
    "codereview_line_confirmed": "codereview",
    "codereview_cleared": "codereview",
    # Debate
    "debate_updated": "debate",
    "debate_timer": "debate",
    "debate_round_ended": "debate",
    # Notes & Summary
    "notes_updated": "notes_summary",
    "notes_appended": "notes_summary",
    "summary_updated": "notes_summary",
    "summary_scroll": "notes_summary",
    "agenda_updated": "notes_summary",
    "feedback_form_updated": "notes_summary",
    "wiki_updated": "notes_summary",
    "wiki_note": "notes_summary",
    "wiki_takeaways": "notes_summary",
    "wiki_day": "notes_summary",
    "wiki_stars": "notes_summary",
    "talk_notes": "notes_summary",
    "presenter_view": "notes_summary",
    # Files
    "files_count_updated": "files",
    # Prompts
    "prompts_count_updated": "prompts",
    # Emoji
    "emoji_counters_updated": "emoji",
    "abcd_poll_updated": "emoji",
    # Attention (bell + host notifications)
    "attention_enabled": "attention",
    "host_notification": "attention",
    # FX button (host-granted)
    "fx_changed": "fx",
    "fx_cooling": "fx",
    # Cross-cutting
    "reload": "reload",
}

HOST_MESSAGE_FEATURES: dict[str, str] = {
    # Slides
    "decks_updated": "slides",
    # Quiz
    "quiz_queue_updated": "quiz",
    "vote_update": "quiz",
    # Poll
    "poll_host_update": "poll",
    # AI share
    "aishare_host_update": "aishare",
    # Word Cloud
    "wordcloud_updated": "wordcloud",
    # Q&A
    "qa_updated": "qa",
    # Code Review
    "codereview_selections_updated": "codereview",
    # Emoji
    "emoji_reaction": "emoji",
    # Attention (bell dual-render)
    "bell_rung": "attention",
    # Paste & Upload
    "paste_received": "paste_upload",
    "file_uploaded": "paste_upload",
    # Identity
    "participant_list_updated": "identity",
    # Notes & Summary
    "notes_updated": "notes_summary",
    "summary_updated": "notes_summary",
    # Talk presentation
    "talk_pdf_ready": "slides",
    "talk_pdf_failed": "slides",
    # FX button (host-granted)
    "fx_fired": "fx",
    # Cross-cutting
    "reload": "reload",
}
