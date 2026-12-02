"""Tests for the AI-share slider activity (daemon/aishare)."""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from daemon.aishare.router import host_router, participant_router
from daemon.aishare.state import QUESTIONS, QUESTIONS_BY_ID, AiShareState
from daemon.participant.state import ParticipantState


@pytest.fixture
def state():
    s = AiShareState()
    with patch("daemon.aishare.router.aishare_state", s):
        yield s


@pytest.fixture
def pstate():
    ps = ParticipantState()
    ps.participant_names.update({"u1": "Ana", "u2": "Bob"})
    with patch("daemon.aishare.router.participant_state", ps):
        yield ps


@pytest.fixture
def sent(state, pstate):
    """Collects every message broadcast to participants / notified to the host."""
    out = {"broadcast": [], "host": []}
    with patch("daemon.aishare.router.broadcast", side_effect=out["broadcast"].append), \
         patch("daemon.aishare.router.notify_host", new=AsyncMock(side_effect=out["host"].append)):
        yield out


@pytest.fixture
def client(sent):
    app = FastAPI()
    app.include_router(host_router)
    app.include_router(participant_router)
    return TestClient(app)


def _answer(client, pid, value, question="ai_generated", other=None, hearts=None, others=None):
    body = {"question": question, "value": value}
    if other is not None:
        body["other"] = other
    if others is not None:
        body["others"] = others
    if hearts is not None:
        body["hearts"] = hearts
    return client.post("/api/participant/aishare/value", json=body, headers={"X-Participant-ID": pid})


def _last(msgs, type_):
    return [m for m in msgs if m.type == type_][-1]


def _result(msg, qid):
    return next(r for r in msg.results if r.id == qid)


def test_start_routes_everyone_to_the_activity(client, pstate, sent):
    assert client.post("/api/cur/host/aishare/start").status_code == 204
    assert pstate.current_activity == "aishare"
    types = [m.type for m in sent["broadcast"]]
    assert types[:2] == ["activity_updated", "aishare_opened"]


def test_questions_are_shipped_in_order(client, sent):
    client.post("/api/cur/host/aishare/start")
    pax = _last(sent["broadcast"], "aishare_updated")
    assert [q.id for q in pax.questions] == ["harness_work", "personal_sub", "agents_md", "mcp", "tools", "skill", "plugins", "custom_agent", "code_review", "nontech_pr", "ai_generated", "review", "devex_pain", "knowledge_base"]
    assert pax.questions[0].kind == "multi" and pax.questions[0].options[pax.questions[0].other_option] == "Other"
    assert pax.questions[0].options[pax.questions[0].group.parent] == "GitHub Copilot"
    harness = pax.questions[0]
    # Shown in `order`, stored by index: every option exactly once, the Copilot ones under their heading.
    assert sorted(harness.order) == list(range(len(harness.options)))
    assert [harness.options[i] for i in harness.order[:3]] == ["Claude Code or Codex", "GitHub Copilot", "GitHub Copilot CLI"]
    assert all(harness.options[i].startswith("GitHub Copilot ") for i in harness.group.options)
    assert {"Cursor", "OpenCode", "Pi", "Orca"} <= set(harness.options)
    assert all(any(l.text in o for o in harness.options) for l in harness.option_links)
    assert pax.questions[2].options == ["Yes", "No / I don't know"]
    assert [l.text for l in pax.questions[1].links] == ["Claude", "Codex"]
    assert pax.questions[-1].options == ["Yes", "No / I don't know"]
    assert next(q for q in pax.questions if q.id == "skill").options == ["Yes", "No"]
    assert next(q for q in pax.questions if q.id == "custom_agent").options == ["Yes", "No / I don't know"]
    assert [q.kind for q in pax.questions[-4:]] == ["slider", "slider", "ranking", "choice"]


def test_answer_rejected_before_start(client):
    assert _answer(client, "u1", 40).status_code == 409


def test_answer_out_of_range_rejected(client):
    client.post("/api/cur/host/aishare/start")
    assert _answer(client, "u1", 101).status_code == 422
    assert _answer(client, "u1", -1).status_code == 422
    assert _answer(client, "u1", 2, question="mcp").status_code == 422
    assert _answer(client, "u1", 1, question="nope").status_code == 422


def test_answers_hidden_from_participants_until_revealed(client, sent):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 80)
    _answer(client, "u2", 20)
    _answer(client, "u1", 0, question="mcp")
    _answer(client, "u2", 1, question="mcp")

    pax = _last(sent["broadcast"], "aishare_updated")
    assert _result(pax, "ai_generated").count == 2 and _result(pax, "ai_generated").values is None
    assert _result(pax, "mcp").count == 2 and _result(pax, "mcp").counts is None
    host = _last(sent["host"], "aishare_host_update")
    assert _result(host, "ai_generated").values == [20, 80]
    assert _result(host, "mcp").counts == [1, 1]

    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    pax = _last(sent["broadcast"], "aishare_updated")
    assert _result(pax, "ai_generated").values == [20, 80]
    assert _result(pax, "mcp").counts == [1, 1]


def test_host_reveals_one_question_at_a_time(client, sent, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 80)
    _answer(client, "u1", 0, question="mcp")
    assert client.post("/api/cur/host/aishare/reveal/mcp").status_code == 204
    pax = _last(sent["broadcast"], "aishare_updated")
    assert pax.revealed is False and pax.revealed_questions == ["mcp"]
    assert _result(pax, "mcp").counts == [1, 0]
    assert _result(pax, "ai_generated").values is None  # the others stay hidden
    assert client.post("/api/cur/host/aishare/reveal/nope").status_code == 404

    restored = AiShareState()
    restored.restore(state.snapshot())
    assert restored.revealed_questions == {"mcp"}
    client.post("/api/cur/host/aishare/start")
    assert state.revealed_questions == set()


def test_everything_is_anonymous(client, sent):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 80)
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    for msg in (_last(sent["broadcast"], "aishare_updated"), _last(sent["host"], "aishare_host_update")):
        dumped = msg.model_dump_json()
        assert "Ana" not in dumped and "u1" not in dumped


def test_last_answer_wins(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 10)
    _answer(client, "u1", 60)
    assert state.answers == {"ai_generated": {"u1": 60}}


def test_clear_drops_answers_and_leaves_activity(client, state, pstate):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 50)
    client.post("/api/cur/host/aishare/clear")
    assert state.answers == {} and not state.active
    assert pstate.current_activity == "none"


def test_restart_drops_previous_round(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 50)
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    client.post("/api/cur/host/aishare/start")
    assert state.answers == {} and not state.revealed


def test_snapshot_round_trips():
    s = AiShareState()
    s.start()
    s.set_value("u1", "ai_generated", 70)
    s.set_value("u1", "skill", 1)
    s.revealed = True
    restored = AiShareState()
    restored.restore(s.snapshot())
    assert restored.snapshot() == s.snapshot()
    assert restored.answers_of("u1") == {"ai_generated": 70, "skill": 1}


def test_restore_reads_the_legacy_single_slider_shape():
    s = AiShareState()
    s.restore({"active": True, "revealed": False, "values": {"u1": 40, "u2": 150}})
    assert s.answers == {"ai_generated": {"u1": 40}}


def test_other_values_are_chips_everyone_sees_live_counts_only_once_revealed(client, state, sent):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 32, question="harness_work", others=["  Cursor ", "Windsurf"])
    _answer(client, "u2", 32, question="harness_work", others=["windsurf"])     # the same, case aside
    pax = _last(sent["broadcast"], "aishare_updated")
    assert [(v.text, v.count) for v in _result(pax, "harness_work").other_values] == [("Cursor", None), ("Windsurf", None)]
    assert _result(pax, "harness_work").others is None
    host = _last(sent["host"], "aishare_host_update")
    assert _result(host, "harness_work").others == ["Cursor", "Windsurf", "Windsurf"]
    assert [(v.text, v.count) for v in _result(host, "harness_work").other_values] == [("Cursor", 1), ("Windsurf", 2)]
    assert state.others_of("u2") == {"harness_work": ["Windsurf"]}              # took the first spelling
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    pax = _last(sent["broadcast"], "aishare_updated")
    assert [(v.text, v.count) for v in _result(pax, "harness_work").other_values] == [("Cursor", 1), ("Windsurf", 2)]
    assert _result(pax, "harness_work").others is None
    assert "u1" not in pax.model_dump_json() and "Ana" not in pax.model_dump_json()


def test_ticking_an_other_value_ticks_other(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 0b00001, question="harness_work", others=["Cursor", "cursor", "Zed"])
    assert state.answers_of("u1") == {"harness_work": 0b100001}
    assert state.others_of("u1") == {"harness_work": ["Cursor", "Zed"]}
    _answer(client, "u1", 0b100001, question="harness_work", others=[])          # unticked every chip
    assert state.answers_of("u1") == {"harness_work": 0b100001}
    assert state.others_of("u1") == {}


def test_other_text_dropped_when_another_option_is_picked(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 32, question="harness_work", other="Cursor")     # the legacy single value
    _answer(client, "u1", 32, question="harness_work")          # re-clicking Other keeps the values
    assert state.others_of("u1") == {"harness_work": ["Cursor"]}
    _answer(client, "u1", 1, question="harness_work")       # Other unticked
    assert state.others_of("u1") == {}


def test_too_long_or_too_many_other_values_are_refused(client):
    client.post("/api/cur/host/aishare/start")
    assert _answer(client, "u1", 32, question="harness_work", others=["x" * 61]).status_code == 422
    assert _answer(client, "u1", 32, question="harness_work", others=[str(i) for i in range(11)]).status_code == 422


def test_restore_turns_a_legacy_single_other_string_into_a_list():
    s = AiShareState()
    s.restore({"active": True, "answers": {"harness_work": {"u1": 0b10000, "u2": 0b10000}},
               "others": {"harness_work": {"u1": "Cursor", "u2": ["cursor", "Zed", 3]}}})
    assert s.others == {"harness_work": {"u1": ["Cursor"], "u2": ["Cursor", "Zed"]}}
    assert s.other_values("harness_work") == [{"text": "Cursor", "count": 2}, {"text": "Zed", "count": 1}]


def test_multi_counts_every_ticked_option_and_the_hearts(client, state, sent):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 0b00011, question="harness_work", hearts=0b00011)   # two favourites
    _answer(client, "u2", 0b00101, question="harness_work", hearts=0b00001)
    host = _last(sent["host"], "aishare_host_update")
    assert _result(host, "harness_work").counts == [2, 1, 1, 0, 0, 0, 2, 0, 0, 0, 0, 0]   # GitHub Copilot: ticked with CLI or VS Code
    assert _result(host, "harness_work").hearts == [2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    pax = _last(sent["broadcast"], "aishare_updated")
    assert _result(pax, "harness_work").hearts is None              # hidden until revealed
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    assert _result(_last(sent["broadcast"], "aishare_updated"), "harness_work").hearts == [2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]


def test_multi_accepts_options_whose_bit_is_above_100(client, state):
    """Email (bit 6 = 64) and Chat / Slack (bit 7 = 128): 192 was refused by a slider-sized cap."""
    client.post("/api/cur/host/aishare/start")
    assert _answer(client, "u1", 0b11000000, question="tools").status_code == 204
    assert state.answers_of("u1") == {"tools": 0b11000000}


def test_multi_hearts_only_on_ticked_options_and_untick_all_withdraws(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer(client, "u1", 0b00011, question="harness_work", hearts=0b00011)
    _answer(client, "u1", 0b00001, question="harness_work", hearts=0b00011)   # unticked a ❤️ one
    assert state.hearts_of("u1") == {"harness_work": 0b00001}
    _answer(client, "u1", 0b00001, question="harness_work", hearts=0b00010)   # ❤️ on an unticked one
    assert state.hearts_of("u1") == {}
    assert _answer(client, "u1", 1 << 12, question="harness_work").status_code == 422
    _answer(client, "u1", 0, question="harness_work")
    assert state.answers_of("u1") == {}


def test_multi_snapshot_round_trips_the_hearts():
    s = AiShareState()
    s.start()
    s.set_value("u1", "harness_work", 0b100001, others=["Cursor", "Zed"], hearts=0b100001)
    restored = AiShareState()
    restored.restore(s.snapshot())
    assert restored.snapshot() == s.snapshot()
    assert restored.hearts_of("u1") == {"harness_work": 0b100001}
    assert restored.others_of("u1") == {"harness_work": ["Cursor", "Zed"]}


def test_restore_turns_a_legacy_single_favourite_into_a_heart():
    s = AiShareState()
    s.restore({"active": True, "answers": {"harness_work": {"u1": 0b10001, "u2": 0b00001}},
               "favorites": {"harness_work": {"u1": 4, "u2": 3}}})   # u2's ❤️ was not ticked
    assert s.hearts == {"harness_work": {"u1": 0b100000}}


# ── Ranking: "What burns your ⏱️ time, 🧠 brain and 😡 emotions?" ──

def _vote(client, pid, item, vote):
    return client.post("/api/participant/aishare/vote", json={"question": "devex_pain", "item": item, "vote": vote},
                       headers={"X-Participant-ID": pid})


def _add(client, pid, text):
    return client.post("/api/participant/aishare/item", json={"question": "devex_pain", "text": text},
                       headers={"X-Participant-ID": pid})


def _ranking(msg):
    return [(i.text, i.score) for i in _result(msg, "devex_pain").items]


def test_ranking_starts_from_the_presets_with_no_votes(client, sent):
    client.post("/api/cur/host/aishare/start")
    items = _result(_last(sent["broadcast"], "aishare_updated"), "devex_pain").items
    assert items[0].text == "Code Review: waiting / performing" and len(items) == 10
    assert all(i.score is None for i in items)       # participants: no tallies before the reveal


def test_ranking_tallies_reach_participants_only_once_revealed(client, sent):
    client.post("/api/cur/host/aishare/start")
    assert _vote(client, "u1", 3, 1).status_code == 204       # Tech debt 🔥
    _vote(client, "u2", 3, 1)
    _vote(client, "u2", 2, 1)                                 # Bureaucracy 🔥
    ranking = [("Tech debt: legacy code, lack of tests", 2), ("Bureaucracy: slow processes, lack of permissions…", 1),
               ("Code Review: waiting / performing", 0)]
    assert _ranking(_last(sent["host"], "aishare_host_update"))[:3] == ranking   # the host sees it live
    pax = _last(sent["broadcast"], "aishare_updated")
    assert _result(pax, "devex_pain").count == 2               # how many voted, but not for what
    items = _result(pax, "devex_pain").items
    assert all(i.score is None for i in items)
    assert [i.id for i in items] == sorted(i.id for i in items)  # the order they were added, not the votes'
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    assert _ranking(_last(sent["broadcast"], "aishare_updated"))[:3] == ranking


def test_items_added_by_participants_are_marked_custom(client, sent):
    client.post("/api/cur/host/aishare/start")
    client.post("/api/participant/aishare/item", json={"question": "devex_pain", "text": "No coffee"},
                headers={"X-Participant-ID": "u1"})
    items = _result(_last(sent["broadcast"], "aishare_updated"), "devex_pain").items
    assert [i.text for i in items if i.custom] == ["No coffee"]


def test_vote_zero_takes_it_back(client, state):
    client.post("/api/cur/host/aishare/start")
    _vote(client, "u1", 3, 1)
    assert state.votes_of("u1") == {"devex_pain": {"3": 1}}
    _vote(client, "u1", 3, 0)
    assert state.votes_of("u1") == {}


def test_vote_rejected_before_start_or_on_unknown_item(client):
    assert _vote(client, "u1", 0, 1).status_code == 409
    client.post("/api/cur/host/aishare/start")
    assert _vote(client, "u1", 99, 1).status_code == 409
    assert _vote(client, "u1", 0, 2).status_code == 422
    assert _vote(client, "u1", 0, -1).status_code == 422       # upvote only: no ▼


def test_ranking_cannot_be_answered_with_a_value(client):
    client.post("/api/cur/host/aishare/start")
    assert _answer(client, "u1", 1, question="devex_pain").status_code == 422


def test_added_item_gets_its_author_upvote_and_duplicates_fold(client, state, sent):
    client.post("/api/cur/host/aishare/start")
    resp = _add(client, "u1", "  Too many   Jira fields ")
    assert resp.status_code == 200
    new_id = resp.json()["id"]
    assert new_id == 10
    assert _add(client, "u2", "too many jira fields").json()["id"] == new_id
    assert _add(client, "u2", "CONTEXT SWITCHING").json()["id"] == 5      # same as a preset
    assert _ranking(_last(sent["host"], "aishare_host_update"))[:2] == [("Too many Jira fields", 2), ("Context switching", 1)]
    pax = _last(sent["broadcast"], "aishare_updated")
    assert "u1" not in pax.model_dump_json() and "u1" not in _last(sent["host"], "aishare_host_update").model_dump_json()


def test_a_participant_adds_at_most_five_items(client):
    client.post("/api/cur/host/aishare/start")
    for i in range(5):
        assert _add(client, "u1", f"pain {i}").status_code == 200
    assert _add(client, "u1", "pain 5").status_code == 409
    assert _add(client, "u2", "pain 5").status_code == 200


def test_host_deletes_an_item_with_its_votes(client, state, sent):
    client.post("/api/cur/host/aishare/start")
    item = _add(client, "u1", "something rude").json()["id"]
    _vote(client, "u2", item, 1)
    assert client.delete(f"/api/cur/host/aishare/items/devex_pain/{item}").status_code == 204
    assert "something rude" not in _last(sent["broadcast"], "aishare_updated").model_dump_json()
    assert state.votes == {"devex_pain": {}}
    assert client.delete(f"/api/cur/host/aishare/items/devex_pain/{item}").status_code == 404


def test_ranking_snapshot_round_trips():
    s = AiShareState()
    s.start()
    s.add_item("u1", "devex_pain", "Too many Jira fields")
    s.vote("u2", "devex_pain", 0, 1)
    s.delete_item("devex_pain", 5)
    restored = AiShareState()
    restored.restore(s.snapshot())
    assert restored.snapshot() == s.snapshot()
    assert restored.votes_of("u1") == {"devex_pain": {"10": 1}}


def test_restore_drops_downvotes_from_before_upvote_only():
    s = AiShareState()
    s.start()
    snap = s.snapshot()
    snap["votes"] = {"devex_pain": {"u1": {"0": 1, "1": -1}, "u2": {"2": -1}}}
    s.restore(snap)
    assert s.votes == {"devex_pain": {"u1": {0: 1}}}


def test_restore_merges_no_and_i_dont_know_on_agents_md():
    s = AiShareState()
    s.restore({"active": True, "answers": {"agents_md": {"u1": 0, "u2": 1, "u3": 2}}})
    assert s.answers == {"agents_md": {"u1": 0, "u2": 1, "u3": 1}}


def test_restore_renames_reworded_presets_but_keeps_their_votes():
    s = AiShareState()
    s.restore({"active": True,
               "items": {"devex_pain": [{"id": 0, "text": "Other teams: waiting on them", "by": None},
                                        {"id": 1, "text": "Other teams: waiting on them", "by": "u9"}]},
               "votes": {"devex_pain": {"u1": {"0": 1}}}})
    assert [it["text"] for it in s.items["devex_pain"]] == ["Blocked: by other teams", "Other teams: waiting on them"]
    assert s.votes == {"devex_pain": {"u1": {0: 1}}}


def test_restore_of_an_older_active_snapshot_seeds_the_ranking():
    s = AiShareState()
    s.restore({"active": True, "answers": {"ai_generated": {"u1": 40}}})
    assert len(s.ranked("devex_pain")) == 10


def test_restore_merges_no_and_i_dont_know_answers():
    s = AiShareState()
    s.restore({"active": True, "answers": {"mcp": {"u1": 0, "u2": 1, "u3": 2},
                                           "plugins": {"u1": 2}, "code_review": {"u1": 2}}})
    assert s.answers == {"mcp": {"u1": 0, "u2": 1, "u3": 1}, "plugins": {"u1": 1}, "code_review": {"u1": 1}}


def test_restore_moves_other_past_the_inserted_option_exactly_once():
    s = AiShareState()
    s.restore({"active": True, "answers": {"harness_work": {"u1": 0b10001, "u2": 0b01000}},
               "hearts": {"harness_work": {"u1": 0b10000}}})
    # Other stays Other, IntelliJ stays IntelliJ (and ticks the GitHub Copilot heading, bit 6)
    assert s.answers["harness_work"] == {"u1": 0b100001, "u2": 0b1001000}
    assert s.hearts["harness_work"] == {"u1": 0b100000}
    again = AiShareState()
    again.restore(s.snapshot())                                            # the next restart must not shift it again
    assert again.answers == s.answers and again.hearts == s.hearts


def test_restore_follows_meeting_transcripts_up_the_tools_list_exactly_once():
    s = AiShareState()
    # Version-2 bits: 5 Logs, 6 Email, 7 Meeting transcripts, 8 Chat / Slack.
    s.restore({"active": True, "options_version": 2,
               "answers": {"tools": {"u1": 1 << 7 | 1 << 5, "u2": 1 << 6 | 1}}})
    opts = QUESTIONS_BY_ID["tools"]["options"]
    names = lambda m: {o for i, o in enumerate(opts) if m >> i & 1}
    assert names(s.answers["tools"]["u1"]) == {"Meeting transcripts", "Metrics, Logs, Database"}
    assert names(s.answers["tools"]["u2"]) == {"Email", opts[0]}
    again = AiShareState()
    again.restore(s.snapshot())                                            # the next restart must not move it again
    assert again.answers == s.answers


def test_restore_moves_metrics_logs_database_above_meeting_transcripts_exactly_once():
    s = AiShareState()
    # Version-4 bits: 4 Meeting transcripts, 5 Metrics, Logs, Database.
    s.restore({"active": True, "options_version": 4, "answers": {"tools": {"u1": 1 << 4, "u2": 1 << 5 | 1 << 7}}})
    opts = QUESTIONS_BY_ID["tools"]["options"]
    names = lambda m: {o for i, o in enumerate(opts) if m >> i & 1}
    assert opts.index("Metrics, Logs, Database") < opts.index("Meeting transcripts")
    assert names(s.answers["tools"]["u1"]) == {"Meeting transcripts"}
    assert names(s.answers["tools"]["u2"]) == {"Metrics, Logs, Database", "Chat / Slack"}
    again = AiShareState()
    again.restore(s.snapshot())
    assert again.answers == s.answers


def test_restore_merges_metrics_into_logs_database_exactly_once():
    s = AiShareState()
    # Version-3 bits: 4 Metrics, 5 Meeting transcripts, 6 Logs, Database, 7 Email, 8 Chat / Slack.
    s.restore({"active": True, "options_version": 3,
               "answers": {"tools": {"u1": 1 << 4, "u2": 1 << 6 | 1 << 8, "u3": 1 << 4 | 1 << 6 | 1 << 5, "u4": 1 << 7}},
               "hearts": {"tools": {"u3": 1 << 4}}})
    opts = QUESTIONS_BY_ID["tools"]["options"]
    names = lambda m: {o for i, o in enumerate(opts) if m >> i & 1}
    assert names(s.answers["tools"]["u1"]) == {"Metrics, Logs, Database"}
    assert names(s.answers["tools"]["u2"]) == {"Metrics, Logs, Database", "Chat / Slack"}
    assert names(s.answers["tools"]["u3"]) == {"Metrics, Logs, Database", "Meeting transcripts"}
    assert names(s.answers["tools"]["u4"]) == {"Email"}
    assert names(s.hearts["tools"]["u3"]) == {"Metrics, Logs, Database"}
    assert s.results()[[q["id"] for q in QUESTIONS].index("tools")]["counts"][opts.index("Metrics, Logs, Database")] == 3
    again = AiShareState()
    again.restore(s.snapshot())                                            # the next restart must not merge it again
    assert again.answers == s.answers and again.hearts == s.hearts


def test_ticking_a_copilot_option_ticks_the_github_copilot_heading():
    s = AiShareState()
    s.start()
    s.set_value("u1", "harness_work", 0b0000100)                 # VS Code only
    assert s.answers["harness_work"]["u1"] == 0b1000100
    s.set_value("u2", "harness_work", 0b1000000)                 # the heading alone: no Copilot detail
    assert s.answers["harness_work"]["u2"] == 0b1000000
    s.set_value("u3", "harness_work", 0b0000001)                 # Claude Code only: no heading
    assert s.answers["harness_work"]["u3"] == 0b0000001


def test_restore_ticks_the_heading_for_answers_given_before_it_existed():
    s = AiShareState()
    s.restore({"active": True, "options_version": 3, "answers": {"harness_work": {"u1": 0b000110, "u2": 0b100000}}})
    assert s.answers["harness_work"] == {"u1": 0b1000110, "u2": 0b100000}


def _answer_range(client, pid, value, spread, question="review"):
    body = {"question": question, "value": value}
    if spread is not None:
        body["spread"] = spread
    return client.post("/api/participant/aishare/value", json=body, headers={"X-Participant-ID": pid})


def test_a_slider_answer_may_be_a_range_centred_on_the_value(client, state, sent):
    client.post("/api/cur/host/aishare/start")
    assert _answer_range(client, "u1", 30, 10).status_code == 204
    assert _answer_range(client, "u2", 95, 20).status_code == 204  # clipped at 100
    assert _answer_range(client, "u3", 50, None).status_code == 204
    host = _last(sent["host"], "aishare_host_update")
    assert _result(host, "review").values == [30, 50, 95]
    assert _result(host, "review").spans == [[20, 40], [50, 50], [75, 100]]
    assert state.spreads_of("u1") == {"review": 10}


def test_moving_the_value_keeps_the_range_and_zero_drops_it(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer_range(client, "u1", 30, 10)
    _answer_range(client, "u1", 60, None)
    assert state.spans("review") == [[50, 70]]
    _answer_range(client, "u1", 60, 0)
    assert state.spans("review") == [[60, 60]]
    assert state.spreads_of("u1") == {}


def test_spans_hidden_from_participants_until_revealed(client, sent):
    client.post("/api/cur/host/aishare/start")
    _answer_range(client, "u1", 30, 10)
    assert _result(_last(sent["broadcast"], "aishare_updated"), "review").spans is None
    client.post("/api/cur/host/aishare/reveal", json={"revealed": True})
    assert _result(_last(sent["broadcast"], "aishare_updated"), "review").spans == [[20, 40]]


def test_spread_out_of_range_rejected(client):
    client.post("/api/cur/host/aishare/start")
    assert _answer_range(client, "u1", 30, 51).status_code == 422
    assert _answer_range(client, "u1", 30, -1).status_code == 422


def test_spread_ignored_on_a_choice(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer_range(client, "u1", 0, 10, question="mcp")
    assert state.spreads == {}


def test_spreads_snapshot_round_trips_and_clear_drops_them(client, state):
    client.post("/api/cur/host/aishare/start")
    _answer_range(client, "u1", 30, 10)
    again = AiShareState()
    again.restore(state.snapshot())
    assert again.spans("review") == [[20, 40]]
    client.post("/api/cur/host/aishare/clear")
    assert state.spreads == {}


def test_restore_drops_a_spread_without_its_answer():
    s = AiShareState()
    s.restore({"active": True, "answers": {"review": {"u1": 30}}, "spreads": {"review": {"u1": 10, "ghost": 5}}})
    assert s.spreads == {"review": {"u1": 10}}


def test_every_ranking_tip_names_a_preset_item():
    q = QUESTIONS_BY_ID["devex_pain"]
    assert set(q["tips"]) <= set(q["options"])
    assert "Permissions: lack of access" not in q["options"]


def test_restore_folds_permissions_into_bureaucracy_keeping_one_fire_each():
    s = AiShareState()
    s.restore({"active": True,
               "items": {"devex_pain": [{"id": 2, "text": "Bureaucracy", "by": None},
                                        {"id": 6, "text": "Permissions: lack of access", "by": None},
                                        {"id": 9, "text": "Permissions: lack of access", "by": "u9"}]},
               "votes": {"devex_pain": {"u1": {"6": 1}, "u2": {"2": 1, "6": 1}, "u3": {"9": 1}}}})
    assert [(it["id"], it["text"]) for it in s.items["devex_pain"]] == [
        (2, "Bureaucracy: slow processes, lack of permissions…"), (9, "Permissions: lack of access")]
    assert s.votes["devex_pain"] == {"u1": {2: 1}, "u2": {2: 1}, "u3": {9: 1}}
