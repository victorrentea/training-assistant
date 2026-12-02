"""The reactions bar's quick A/B/C/D vote (the 🇦 🇧 🇨 🇩 in the 👍 stack).

The trainer asks a question out loud, participants tick letters, and everyone
sees next to each letter the share of voters who picked it ("50% of 20👥").
Several letters per participant; a second tap unticks one (Victor, 2026-12-02), so
the shares may add up to more than 100%. Anonymous: only the counts leave the daemon. No start/stop button — the vote simply forgets itself
after IDLE_RESET_S without a new vote, so the next question starts from zero
(Victor, 2026-12-02). In memory only: a daemon restart ends it too.
"""
from __future__ import annotations

import time
from collections.abc import Callable

LETTERS: tuple[str, ...] = ("🇦", "🇧", "🇨", "🇩")
IDLE_RESET_S = 300


class AbcdPoll:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self.votes: dict[str, set[str]] = {}  # participant uuid → the letters they ticked
        self.last_vote_at: float | None = None

    def _expire(self) -> None:
        if self.last_vote_at is not None and self._clock() - self.last_vote_at >= IDLE_RESET_S:
            self.votes.clear()
            self.last_vote_at = None

    def vote(self, pid: str, letter: str, on: bool = True) -> bool:
        """Tick (on) or untick `letter` for `pid`. False when `letter` is not one of LETTERS."""
        if letter not in LETTERS:
            return False
        self._expire()
        mine = self.votes.setdefault(pid, set())
        if on:
            mine.add(letter)
        else:
            mine.discard(letter)
        if not mine:
            del self.votes[pid]
        self.last_vote_at = self._clock()
        return True

    def counts(self) -> dict[str, int]:
        self._expire()
        out = dict.fromkeys(LETTERS, 0)
        for letters in self.votes.values():
            for letter in letters:
                out[letter] += 1
        return out

    def voters(self) -> int:
        """How many ticked at least one letter."""
        self._expire()
        return len(self.votes)

    def mine(self, pid: str) -> list[str]:
        self._expire()
        return [letter for letter in LETTERS if letter in self.votes.get(pid, ())]

    def resets_in_s(self) -> int:
        """Seconds until the vote forgets itself; 0 when there is none."""
        self._expire()
        if self.last_vote_at is None:
            return 0
        return max(0, round(IDLE_RESET_S - (self._clock() - self.last_vote_at)))


abcd_poll = AbcdPoll()
