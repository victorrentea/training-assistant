"""The reactions bar's quick yes/no: ✅ and 👍 count as yes, ❌ as no.

Victor asks something out loud and the room answers with reactions; the trainer's Mac
shows how many *people* said yes and how many said no (victor-mac `QuickVotesBar`), not
how many times the buttons were pressed (Victor, 2026-12-11). One answer per participant,
the last one wins: ✅ then ❌ moves that person from yes to no. Like the A/B/C/D vote
(abcd_poll.py) it is anonymous, in memory only, and forgets itself IDLE_RESET_S after the
last answer, so the next question starts from zero.
"""
from __future__ import annotations

import time
from collections.abc import Callable

from daemon.emoji.abcd_poll import IDLE_RESET_S

YES: frozenset[str] = frozenset({"✅", "👍"})
NO: frozenset[str] = frozenset({"❌"})


class YesNoPoll:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self.answers: dict[str, bool] = {}  # participant uuid → True (yes) / False (no)
        self.last_vote_at: float | None = None

    def _expire(self) -> None:
        if self.last_vote_at is not None and self._clock() - self.last_vote_at >= IDLE_RESET_S:
            self.answers.clear()
            self.last_vote_at = None

    def vote(self, pid: str, emoji: str) -> bool:
        """Record `emoji` as `pid`'s answer. False (nothing recorded) when it is neither yes nor no."""
        if emoji in YES:
            answer = True
        elif emoji in NO:
            answer = False
        else:
            return False
        self._expire()
        self.answers[pid] = answer
        self.last_vote_at = self._clock()
        return True

    def counts(self) -> tuple[int, int]:
        """(yes, no) — people, not presses."""
        self._expire()
        yes = sum(1 for a in self.answers.values() if a)
        return yes, len(self.answers) - yes

    def resets_in_s(self) -> int:
        """Seconds until the answers are forgotten; 0 when there are none."""
        self._expire()
        if self.last_vote_at is None:
            return 0
        return max(0, round(IDLE_RESET_S - (self._clock() - self.last_vote_at)))


yes_no_poll = YesNoPoll()
