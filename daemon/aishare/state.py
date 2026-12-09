"""AI-share feature state — a short anonymous survey about AI in your code.

A fixed list of questions (QUESTIONS): sliders 0..100 (e.g. "how much of your
code does AI generate?"), single-choice answers (stored as the
option index), multi choices (stored as a bitmask of the ticked options,
plus a bitmask of the ❤️ favourites among them, plus the values typed under
"Other": shared, anonymous chips anyone may tick) and a ranking (a list of items,
seeded from its options, that participants grow and 🔥 (upvote), re-ordered by
score live for everyone). Participants answer them one after another; the host sees every
answer live; participants see everyone's answers only after the host flips
`revealed` on. Everything leaving the daemon is anonymous — no names, no UUIDs.
Module-level singleton, persisted via the 3-second session-state snapshot loop
(see daemon/__main__.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

MIN_VALUE = 0
MAX_VALUE = 100
MAX_OTHER_LEN = 60
MAX_OTHERS_PER_PARTICIPANT = 10
MAX_ITEM_LEN = 60
MAX_ITEMS_PER_PARTICIPANT = 5
MAX_ITEMS = 60
MAX_SPREAD = 50  # a slider answer given as a range: value ± spread, clipped to 0..100

YES_NO = ["Yes", "No"]
YES_NO_IDK = ["Yes", "No / I don't know"]

QUESTIONS: list[dict] = [
    {"id": "harness_work", "kind": "multi", "text": "What agent harness do you use **at work**?",
     "options": ["Claude Code or Codex", "GitHub Copilot CLI", "GitHub Copilot Chat in VS Code",
                 "GitHub Copilot Chat in IntelliJ, PyCharm, PhpStorm, WebStorm… (JetBrains IDEs)", "Microsoft M365 Copilot", "Other", "GitHub Copilot",
                 "GitHub Copilot Agents in VS Code / Copilot Desktop app", "Cursor", "OpenCode", "Pi", "Orca"],
     # New options are appended, so older answers keep their bits; "order" is how they are shown.
     # "GitHub Copilot" is ticked as the heading itself: the options under it show, inside its box,
     # once it is ticked (Victor, 2026-11-11; inside the box, and the agents option, 2026-11-18).
     # Cursor, OpenCode, Pi and Orca were what people typed under "Other" at Jfokus (2026-11-18).
     "order": [0, 6, 1, 7, 2, 3, 8, 9, 10, 11, 4, 5],
     "other_option": 5,
     "group": {"label": "GitHub Copilot", "options": [1, 7, 2, 3], "parent": 6},
     "option_links": [
         {"text": "Agents in VS Code", "url": "https://code.visualstudio.com/docs/agents/run/agents-window"},
         {"text": "Copilot Desktop app",
          "url": "https://github.blog/changelog/2026-05-14-github-copilot-app-is-now-available-in-technical-preview/"}]},
    {"id": "personal_sub", "kind": "choice", "text": "Do you have a work or personal Claude or Codex subscription ((gives you ~50x what you pay))?",
     "links": [{"text": "Claude", "url": "https://claude.com/pricing"},
               {"text": "Codex", "url": "https://developers.openai.com/codex/pricing"}],
     "options": YES_NO},
    {"id": "agents_md", "kind": "choice", "text": "Is there an AGENTS.md (or CLAUDE.md) in the root of 🫵your **work** project?",
     "links": [{"text": "AGENTS.md", "url": "https://agents.md"}],
     "options": YES_NO_IDK},
    {"id": "mcp", "kind": "choice", "text": "Ever used an MCP?", "options": YES_NO_IDK},
    # No hint, so no ❤️: options read "Key: detail", the key in bold (like the ranking's items).
    # Allure TestOps: traces requirements to test cases, as regulators ask in safety-critical domains (eHealth, aviation).
    {"id": "tools", "kind": "multi", "text": "What tools are available to your agent **at work**?",
     "options": ["Issue tracker: Jira, Linear, GitHub Issues, Azure DevOps, Allure TestOps", "Build: GitHub, GitLab, Bitbucket",
                 "Confluence / Wiki", "Browser: via Playwright…", "Metrics, Logs, Database", "Meeting transcripts", "Email",
                 "Chat / Slack"],
     "option_links": [{"text": "Allure TestOps", "url": "https://qameta.io/allure-testops/"}]},
    {"id": "skill", "kind": "choice", "text": "Created/updated a skill?", "options": YES_NO},
    {"id": "plugins", "kind": "choice", "text": "Have you installed agent plugins from a team/company marketplace on an internal git?",
     "links": [{"text": "agent plugins", "url": "https://agent-plugins.org"}],
     "options": YES_NO_IDK},
    {"id": "custom_agent", "kind": "choice", "text": "Created/used a custom agent (for example in .claude/agents/*.md)?",
     # An example of one: the Uncle Bob reviewer of the PetClinic demo.
     "links": [{"text": ".claude/agents/*.md",
                "url": "https://github.com/victorrentea/petclinic/blob/main/.claude/agents/reviewer-uncle-bob.md"}],
     "options": YES_NO_IDK},
    {"id": "code_review", "kind": "choice", "text": "Do you have a code-review skill or custom agent?", "options": YES_NO_IDK},
    {"id": "nontech_pr", "kind": "choice", "text": "Ever received a PR from a non-developer (e.g. PO, business, CEO)?", "options": YES_NO},
    {"id": "ai_generated", "kind": "slider", "text": "How much% of the code you🫵 push is AI-generated?",
     "low": "0% – ✍️ All by hand", "high": "100% – All by AI 🤖", "future": 90,
     "future_link": {"text": "½ of devs worldwide\nby end of 2026",
                     "url": "https://www.youtube.com/watch?v=wc8FBhQtdsA&t=2405s"}},
    {"id": "review", "kind": "slider", "text": "How much of that code do you review **at work**? (percentage of lines read)",
     "low": "0% – None 🙈/💪", "high": "100% – Every line 🔍", "reversed": True},
    {"id": "devex_pain", "kind": "ranking", "text": "DevEx: What burns your ⏱️ time, 🧠 brain or 😡 emotions?",
     # "Key: detail" — the key is shown in bold; items participants add follow the same rule.
     "options": ["Code Review: waiting / performing", "Meetings: too many / too long",
                 "Bureaucracy: slow processes, lack of permissions…",
                 "Tech debt: legacy code, lack of tests", "Requirements: unclear / ever-changing", "Context switching",
                 "CI: slow pipeline / flaky tests", "Blocked: by other teams",
                 "Documentation: missing or obsolete", "Tokens: not enough"],
     # Shown, in small type, inside an item's box once the participant 🔥s it (Victor, 2026-12-01).
     # Keyed by the item's text: an item without a tip (or one a participant added) shows none.
     "tips": {  # one 💡 line per idea (Victor, 2026-12-02); [text](https://…) is a link
         "Code Review: waiting / performing": ["deterministic guardrails", "adversarial review, and much more we'll discuss"],
         "Meetings: too many / too long": [
             "before: email recipient-personalized 🤖-generated teaser bullets",
             "during: keep it short (<45 min), vibe-code a prototype or an animated diagram together",
             "after: push the 🤖-generated summary on git"],
         "Bureaucracy: slow processes, lack of permissions…": ["🤖 drafts emails against the corporate friction"],
         "Tech debt: legacy code, lack of tests": [
             "🤖-generated tests", "have 🤖 test the new/old systems side-by-side", "give 🤖 one migrated module / flow as the example to follow",
             "syntax-based refactoring tools like [OpenRewrite](https://docs.openrewrite.org)"],
         "Requirements: unclear / ever-changing": ["/grill-me with PO ± DEV", "comment on a .md in a draft PR", "vibe-prototype together"],
         "Context switching": ["keep focus on critical sessions", "carefully dose your brain stamina",
                               "separate deep-thinking from quick multi-tasking timeframes",
                               "[pomodoro technique](https://en.wikipedia.org/wiki/Pomodoro_Technique)",
                               "send 🤖 on click-intensive quests to collect data and draft replies"],
         "CI: slow pipeline / flaky tests": [
             "give 🤖 a feedback loop (push, watch CI) and let it iterate to fix CVEs, Sonar, flaky tests, "
             "and speed up the build and tests"],
         "Blocked: by other teams": ["open them PRs", "stub them…"],
         "Documentation: missing or obsolete": ["🤖 generates docs by example or from the previous one",
                                                "🤖 generates Word docs with track changes"],
         "Tokens: not enough": ["build a business case", "search \"Token ROI\" in the slides"],
     }},
    # Rarely a yes in practice: asked last, so it does not slow the warm-up.
    {"id": "knowledge_base", "kind": "choice",
     "text": "Does your team's agent use a (Markdown) knowledge base of your project, built from its code (e.g. LLM Wiki, Obsidian, GBrain, context engine)?",
     "links": [{"text": "LLM Wiki", "url": "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"},
               {"text": "GBrain", "url": "https://github.com/garrytan/gbrain"},
               {"text": "context engine", "url": "https://getunblocked.com"}],
     "options": YES_NO_IDK},
]
QUESTIONS_BY_ID = {q["id"]: q for q in QUESTIONS}

# Options merged after answers were given: old option index → new one, applied on restore.
# "No" and "I don't know" became one option: agents_md on 2026-10-26, the others on 2026-11-03.
MERGED_OPTIONS = {qid: [0, 1, 1] for qid in ("agents_md", "mcp", "plugins", "code_review")}

# A multi's option inserted after answers were given: its index, shifted into older snapshots.
# Unlike a merge, re-applying this would corrupt the answers, so snapshots carry OPTIONS_VERSION.
# 2 (2026-11-03): "Microsoft M365 Copilot" went in before "Other", which moved from bit 4 to 5.
INSERTED_OPTIONS = {"harness_work": 4}
# A multi's options re-ordered or merged after answers were given: old bit → new bit, applied to
# a snapshot taken before that version, oldest step first. Two old bits sharing a new one merge.
# 3 (2026-11-10): "Meeting transcripts" moved up from after "Email" to right after "Metrics".
# 4 (2026-11-19): "Metrics" merged into "Logs, Database", now "Metrics, Logs, Database":
#                 same security stance — read access to production (Victor).
# 5 (2026-11-19): "Metrics, Logs, Database" moved up above "Meeting transcripts".
MOVED_OPTIONS = {3: {"tools": [0, 1, 2, 3, 4, 6, 7, 5, 8]},
                 4: {"tools": [0, 1, 2, 3, 5, 4, 5, 6, 7]},
                 5: {"tools": [0, 1, 2, 3, 5, 4, 6, 7]}}
OPTIONS_VERSION = 5

# Seeded ranking items reworded after votes were cast: old text → new, applied on restore
# so a running survey keeps its 🔥. Items participants added (by != None) are never renamed.
RENAMED_ITEMS = {"devex_pain": {
    "Code review: waiting": "Code Review: waiting / performing",
    "Code review: waiting or giving": "Code Review: waiting / performing",
    "Meetings: long / too many": "Meetings: too many / too long",
    "Other teams: waiting on them": "Blocked: by other teams",
    "Process, bureaucracy": "Bureaucracy: slow processes, lack of permissions…",
    "Bureaucracy: processes": "Bureaucracy: slow processes, lack of permissions…",
    "Bureaucracy": "Bureaucracy: slow processes, lack of permissions…",
    "Requirements: unclear / volatile": "Requirements: unclear / ever-changing",
    "Build: slow / local setup": "Build: slow / cumbersome",
}}

# Seeded ranking items folded into another (applied on restore, after RENAMED_ITEMS): its 🔥 move
# to the item it joined — one per participant — and it disappears.
# 2026-12-02: "Permissions" went into "Bureaucracy: slow processes, lack of permissions…" (Victor).
MERGED_ITEMS = {"devex_pain": {"Permissions: lack of access": "Bureaucracy: slow processes, lack of permissions…"}}


def valid_value(qid: str, value: int) -> bool:
    q = QUESTIONS_BY_ID.get(qid)
    if q is None or q["kind"] == "ranking":  # a ranking is voted on item by item, never answered with a value
        return False
    if q["kind"] == "choice":
        return 0 <= value < len(q["options"])
    if q["kind"] == "multi":
        return 0 <= value < 1 << len(q["options"])  # 0 = nothing ticked
    return MIN_VALUE <= value <= MAX_VALUE


def with_group_parent(q: dict, value: int) -> int:
    """A multi's answer with its group heading ticked whenever one of the options under it is."""
    group = q.get("group") or {}
    if q["kind"] != "multi" or group.get("parent") is None:
        return value
    if any(value >> i & 1 for i in group["options"]):
        value |= 1 << group["parent"]
    return value


def insert_bit(mask: int, at: int) -> int:
    """`mask` with a 0 inserted at bit `at`: the options from there on move up by one."""
    low = mask & ((1 << at) - 1)
    return (mask ^ low) << 1 | low


def move_bits(mask: int, to: list[int]) -> int:
    """`mask` with bit i moved to bit to[i]; bits moved onto the same one merge."""
    out = 0
    for i in range(len(to)):
        if mask >> i & 1:
            out |= 1 << to[i]
    return out


def moved_since(version: int, qid: str, mask: int) -> int:
    """`mask`, stored under options `version`, in today's option numbering."""
    for at in sorted(MOVED_OPTIONS):
        if version < at and qid in MOVED_OPTIONS[at]:
            mask = move_bits(mask, MOVED_OPTIONS[at][qid])
    return mask


def clean_other(text: object) -> str:
    """One value typed under "Other": whitespace folded, cut to MAX_OTHER_LEN."""
    return " ".join(str(text or "").split())[:MAX_OTHER_LEN]


def picked(q: dict, value: int, option: int | None) -> bool:
    """Is `option` part of answer `value` — the chosen index, or a ticked bit of a multi?"""
    if option is None:
        return False
    return bool(value >> option & 1) if q["kind"] == "multi" else value == option


@dataclass
class AiShareState:
    active: bool = False
    revealed: bool = False
    revealed_questions: set[str] = field(default_factory=set)
    # the questions whose answers the host showed one by one; there is no hiding one again
    answers: dict[str, dict[str, int]] = field(default_factory=dict)
    # answers[question_id][participant_uuid] = slider 0..100 | choice option index
    others: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    # others[question_id][participant_uuid] = the values they ticked under the "other" option —
    # typed by them or by someone else (the distinct values are chips everyone can tick)
    hearts: dict[str, dict[str, int]] = field(default_factory=dict)
    # hearts[question_id][participant_uuid] = bitmask of a multi's ❤️ options, always among the ticked ones
    items: dict[str, list[dict]] = field(default_factory=dict)
    # items[question_id] = a ranking's items [{"id", "text", "by"}]: its options (by=None) + what participants added
    votes: dict[str, dict[str, dict[int, int]]] = field(default_factory=dict)
    # votes[question_id][participant_uuid][item_id] = 1 (🔥)
    spreads: dict[str, dict[str, int]] = field(default_factory=dict)
    # spreads[question_id][participant_uuid] = 1..MAX_SPREAD: a slider answered as a range, value ± spread

    def _seed_items(self) -> None:
        """A ranking starts from its options; the host may delete them like any added item."""
        for q in QUESTIONS:
            if q["kind"] == "ranking" and q["id"] not in self.items:
                self.items[q["id"]] = [{"id": i, "text": t, "by": None} for i, t in enumerate(q["options"])]

    def start(self) -> None:
        """Open a fresh round: questions enabled, previous answers dropped."""
        self.reset()
        self.active = True
        self._seed_items()

    def _canonical_others(self, qid: str, texts: list[str]) -> list[str]:
        """De-duplicate case-insensitively; a value someone already typed keeps its first spelling."""
        known = {t.lower(): t for ts in (self.others.get(qid) or {}).values() for t in ts}
        out: dict[str, str] = {}
        for raw in texts:
            t = clean_other(raw)
            if t and t.lower() not in out:
                out[t.lower()] = known.get(t.lower(), t)
        return list(out.values())[:MAX_OTHERS_PER_PARTICIPANT]

    def set_value(self, pid: str, qid: str, value: int, other: str | None = None,
                  hearts: int = 0, others: list[str] | None = None, spread: int | None = None) -> bool:
        """Record a participant's answer. Returns False when not accepted.
        `others` (the values ticked under the question's "other" option; `other` is the
        legacy single value) replaces the previous ones; None keeps them. They are kept only
        alongside the "other" option — on a multi, ticking any of them ticks it. On a multi,
        `hearts` is the bitmask of ❤️ options (only ticked ones are kept) and value 0 withdraws the answer.
        On a slider, `spread` > 0 makes the answer the range value ± spread, 0 a single value again; None keeps it."""
        if not self.active or not valid_value(qid, value):
            return False
        q = QUESTIONS_BY_ID[qid]
        if q["kind"] == "slider" and spread is not None:
            if 0 < spread <= MAX_SPREAD:
                self.spreads.setdefault(qid, {})[pid] = spread
            else:
                self.spreads.get(qid, {}).pop(pid, None)
        if others is None and other is not None:
            others = [other]
        texts = None if others is None else self._canonical_others(qid, others)
        if q["kind"] == "multi" and texts and q.get("other_option") is not None:
            value |= 1 << q["other_option"]
        value = with_group_parent(q, value)
        if q["kind"] == "multi" and value == 0:
            for per in (self.answers, self.others, self.hearts):
                per.get(qid, {}).pop(pid, None)
            return True
        self.answers.setdefault(qid, {})[pid] = value
        has_other = picked(q, value, q.get("other_option"))
        if texts and has_other:
            self.others.setdefault(qid, {})[pid] = texts
        elif texts is not None or not has_other:
            self.others.get(qid, {}).pop(pid, None)
        if q["kind"] == "multi":
            if hearts & value:
                self.hearts.setdefault(qid, {})[pid] = hearts & value
            else:
                self.hearts.get(qid, {}).pop(pid, None)
        return True

    def reset(self) -> None:
        self.active = False
        self.revealed = False
        self.revealed_questions.clear()
        self.answers.clear()
        self.others.clear()
        self.hearts.clear()
        self.items.clear()
        self.votes.clear()
        self.spreads.clear()

    def reveal_question(self, qid: str) -> bool:
        """Host: show this one question's answers to everyone. False when there is no such question."""
        if qid not in QUESTIONS_BY_ID:
            return False
        self.revealed_questions.add(qid)
        return True

    def is_revealed(self, qid: str) -> bool:
        return self.revealed or qid in self.revealed_questions

    def _ranking_items(self, qid: str) -> list[dict] | None:
        q = QUESTIONS_BY_ID.get(qid)
        if not self.active or q is None or q["kind"] != "ranking":
            return None
        return self.items.setdefault(qid, [])

    def vote(self, pid: str, qid: str, item_id: int, vote: int) -> bool:
        """🔥 (1) or take it back (0). False when there is no such item."""
        items = self._ranking_items(qid)
        if items is None or vote not in (0, 1) or not any(it["id"] == item_id for it in items):
            return False
        mine = self.votes.setdefault(qid, {}).setdefault(pid, {})
        if vote:
            mine[item_id] = vote
        else:
            mine.pop(item_id, None)
            if not mine:
                self.votes[qid].pop(pid, None)
        return True

    def add_item(self, pid: str, qid: str, text: str) -> int | None:
        """A participant adds an item and gives it their 🔥. The same text (case aside)
        just gets their 🔥. Returns the item id, or None when not accepted."""
        items = self._ranking_items(qid)
        text = " ".join((text or "").split())[:MAX_ITEM_LEN]
        if items is None or not text:
            return None
        same = next((it for it in items if it["text"].lower() == text.lower()), None)
        if same is None:
            if len(items) >= MAX_ITEMS or sum(it["by"] == pid for it in items) >= MAX_ITEMS_PER_PARTICIPANT:
                return None
            same = {"id": max((it["id"] for it in items), default=-1) + 1, "text": text, "by": pid}
            items.append(same)
        self.vote(pid, qid, same["id"], 1)
        return same["id"]

    def delete_item(self, qid: str, item_id: int) -> bool:
        """Host moderation: the item and every vote on it are gone."""
        items = self._ranking_items(qid)
        if items is None or not any(it["id"] == item_id for it in items):
            return False
        self.items[qid] = [it for it in items if it["id"] != item_id]
        for pid, mine in list(self.votes.get(qid, {}).items()):
            mine.pop(item_id, None)
            if not mine:
                del self.votes[qid][pid]
        return True

    def ranked(self, qid: str) -> list[dict]:
        """A ranking's items, best first: most 🔥, then the oldest."""
        score: dict[int, int] = {}
        for mine in (self.votes.get(qid) or {}).values():
            for item_id in mine:
                score[item_id] = score.get(item_id, 0) + 1
        out = [{"id": it["id"], "text": it["text"], "score": score.get(it["id"], 0), "custom": it["by"] is not None}
               for it in self.items.get(qid) or []]
        out.sort(key=lambda r: (-r["score"], r["id"]))
        return out

    def votes_of(self, pid: str) -> dict[str, dict[str, int]]:
        return {qid: {str(i): v for i, v in per[pid].items()} for qid, per in self.votes.items() if per.get(pid)}

    def answers_of(self, pid: str) -> dict[str, int]:
        return {qid: per[pid] for qid, per in self.answers.items() if pid in per}

    def others_of(self, pid: str) -> dict[str, list[str]]:
        return {qid: list(per[pid]) for qid, per in self.others.items() if pid in per}

    def other_values(self, qid: str) -> list[dict]:
        """The distinct values typed under "Other" (case aside), each with how many ticked it,
        alphabetically — anonymous: never who."""
        tally: dict[str, dict] = {}
        for ts in (self.others.get(qid) or {}).values():
            for t in ts:
                seen = tally.setdefault(t.lower(), {"text": t, "count": 0})
                seen["count"] += 1
        return sorted(tally.values(), key=lambda v: v["text"].lower())

    def spreads_of(self, pid: str) -> dict[str, int]:
        return {qid: per[pid] for qid, per in self.spreads.items() if pid in per}

    def spans(self, qid: str) -> list[list[int]]:
        """Every slider answer as [low, high], sorted: a range clipped to 0..100, a single value as [v, v]."""
        spreads = self.spreads.get(qid) or {}
        return sorted([max(MIN_VALUE, v - spreads.get(pid, 0)), min(MAX_VALUE, v + spreads.get(pid, 0))]
                      for pid, v in (self.answers.get(qid) or {}).items())

    def hearts_of(self, pid: str) -> dict[str, int]:
        return {qid: per[pid] for qid, per in self.hearts.items() if pid in per}

    def results(self) -> list[dict]:
        """Anonymous per-question results, in QUESTIONS order:
        sliders get every value (sorted), choices a count per option,
        multis a count per ticked option and a ❤️ count per option."""
        out = []
        for q in QUESTIONS:
            values = sorted((self.answers.get(q["id"]) or {}).values())
            item: dict = {"id": q["id"], "count": len(values)}
            if q["kind"] == "ranking":
                item["count"] = len(self.votes.get(q["id"]) or {})
                item["items"] = self.ranked(q["id"])
            elif q["kind"] == "slider":
                item["values"] = values
                item["spans"] = self.spans(q["id"])
            else:
                n = len(q["options"])
                if q["kind"] == "multi":
                    item["counts"] = [sum(v >> i & 1 for v in values) for i in range(n)]
                    hearts = (self.hearts.get(q["id"]) or {}).values()
                    item["hearts"] = [sum(h >> i & 1 for h in hearts) for i in range(n)]
                else:
                    item["counts"] = [values.count(i) for i in range(n)]
                if "other_option" in q:
                    item["others"] = sorted((t for ts in (self.others.get(q["id"]) or {}).values() for t in ts),
                                            key=str.lower)
                    item["other_values"] = self.other_values(q["id"])
            out.append(item)
        return out

    def snapshot(self) -> dict:
        return {"active": self.active, "revealed": self.revealed, "options_version": OPTIONS_VERSION,
                "revealed_questions": sorted(self.revealed_questions),
                "answers": {qid: dict(per) for qid, per in self.answers.items()},
                "others": {qid: {pid: list(ts) for pid, ts in per.items()} for qid, per in self.others.items()},
                "hearts": {qid: dict(per) for qid, per in self.hearts.items()},
                "items": {qid: [dict(it) for it in its] for qid, its in self.items.items()},
                "votes": {qid: {pid: {str(i): v for i, v in mine.items()} for pid, mine in per.items()}
                          for qid, per in self.votes.items()},
                "spreads": {qid: dict(per) for qid, per in self.spreads.items()}}

    def restore(self, data: dict | None) -> None:
        if not isinstance(data, dict):
            return
        self.active = bool(data.get("active", False))
        self.revealed = bool(data.get("revealed", False))
        raw_rq = data.get("revealed_questions")
        self.revealed_questions = {str(q) for q in raw_rq if str(q) in QUESTIONS_BY_ID} if isinstance(raw_rq, list) else set()
        version = data.get("options_version", 1)
        inserted = INSERTED_OPTIONS if version < 2 else {}
        raw = data.get("answers")
        if not raw and isinstance(data.get("values"), dict):
            # Legacy single-question shape: values[uuid] = 0..100 for "ai_generated".
            raw = {"ai_generated": data["values"]}
        if not isinstance(raw, dict):
            raw = {}
        self.answers = {}
        for qid, per in raw.items():
            if not isinstance(per, dict):
                continue
            merged = MERGED_OPTIONS.get(str(qid))
            kept = {str(pid): merged[int(v)] if merged and 0 <= int(v) < len(merged) else int(v)
                    for pid, v in per.items() if isinstance(v, (int, float))}
            if str(qid) in inserted:
                kept = {pid: insert_bit(v, inserted[str(qid)]) for pid, v in kept.items()}
            kept = {pid: moved_since(version, str(qid), v) for pid, v in kept.items()}
            kept = {pid: v for pid, v in kept.items() if valid_value(str(qid), v)}
            if str(qid) in QUESTIONS_BY_ID:  # answers given before the group heading became an option
                kept = {pid: with_group_parent(QUESTIONS_BY_ID[str(qid)], v) for pid, v in kept.items()}
            if kept:
                self.answers[str(qid)] = kept
        raw_others = data.get("others")
        self.others = {}
        for qid, per in (raw_others.items() if isinstance(raw_others, dict) else []):
            for pid, ts in (per.items() if isinstance(per, dict) else []):
                # Legacy shape (before 2026-10-29): one string per participant.
                texts = self._canonical_others(str(qid), [ts] if isinstance(ts, str) else
                                               [t for t in ts if isinstance(t, str)] if isinstance(ts, list) else [])
                if texts:
                    self.others.setdefault(str(qid), {})[str(pid)] = texts
        raw_hearts = data.get("hearts")
        if not isinstance(raw_hearts, dict) and isinstance(data.get("favorites"), dict):
            # Legacy shape: a single ❤️ per participant, stored as its option index.
            raw_hearts = {qid: {pid: 1 << i for pid, i in per.items() if isinstance(i, int) and 0 <= i < 32}
                          for qid, per in data["favorites"].items() if isinstance(per, dict)}
        self.hearts = {}
        for qid, per in (raw_hearts.items() if isinstance(raw_hearts, dict) else []):
            if not isinstance(per, dict):
                continue
            ticked = self.answers.get(str(qid), {})
            if str(qid) in inserted:
                per = {pid: insert_bit(h, inserted[str(qid)]) for pid, h in per.items() if isinstance(h, int)}
            per = {pid: moved_since(version, str(qid), h) for pid, h in per.items() if isinstance(h, int)}
            kept = {str(pid): h & ticked[str(pid)] for pid, h in per.items()
                    if isinstance(h, int) and h & ticked.get(str(pid), 0)}
            if kept:
                self.hearts[str(qid)] = kept
        raw_items = data.get("items")
        self.items = {}
        for qid, its in (raw_items.items() if isinstance(raw_items, dict) else []):
            if isinstance(its, list):
                renamed = RENAMED_ITEMS.get(str(qid), {})
                self.items[str(qid)] = [
                    {"id": int(it["id"]),
                     "text": (str(it["text"]) if it.get("by") else renamed.get(str(it["text"]), str(it["text"])))[:MAX_ITEM_LEN],
                     "by": str(it["by"]) if it.get("by") else None}
                    for it in its if isinstance(it, dict) and isinstance(it.get("id"), int) and it.get("text")]
        if self.active:
            self._seed_items()  # a snapshot from before rankings existed
        raw_spreads = data.get("spreads")
        self.spreads = {}
        for qid, per in (raw_spreads.items() if isinstance(raw_spreads, dict) else []):
            answered = self.answers.get(str(qid), {})
            kept = {str(pid): int(d) for pid, d in (per.items() if isinstance(per, dict) else [])
                    if isinstance(d, int) and 0 < d <= MAX_SPREAD and str(pid) in answered}
            if kept:
                self.spreads[str(qid)] = kept
        raw_votes = data.get("votes")
        self.votes = {}
        for qid, per in (raw_votes.items() if isinstance(raw_votes, dict) else []):
            ids = {it["id"] for it in self.items.get(str(qid), [])}
            for pid, mine in (per.items() if isinstance(per, dict) else []):
                kept = {int(i): v for i, v in (mine.items() if isinstance(mine, dict) else [])
                        if str(i).isdigit() and int(i) in ids and v == 1}  # a ▼ from before upvote-only is dropped
                if kept:
                    self.votes.setdefault(str(qid), {})[str(pid)] = kept
        self._merge_items()

    def _merge_items(self) -> None:
        for qid, merges in MERGED_ITEMS.items():
            items = self.items.get(qid) or []
            for old, new in merges.items():
                source = next((it for it in items if it["by"] is None and it["text"] == old), None)
                if source is None:
                    continue
                target = next((it for it in items if it["by"] is None and it["text"] == new), None)
                if target is None:  # the item it joins was deleted: it takes its place
                    source["text"] = new
                    continue
                for mine in (self.votes.get(qid) or {}).values():
                    if mine.pop(source["id"], None):
                        mine[target["id"]] = 1
                self.items[qid] = items = [it for it in items if it is not source]


aishare_state = AiShareState()
