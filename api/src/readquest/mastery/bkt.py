"""Bayesian Knowledge Tracing (Corbett & Anderson, 1995) per GPC.

Each grapheme-phoneme correspondence has a probability ``p_known`` that the
child has mastered it. Every time the child reads a word containing that GPC
we observe correct/incorrect and update:

    posterior = P(known | obs)
    p_known'  = posterior + (1 - posterior) * p_learn

Parameters are fixed and documented rather than fit per child: with a handful
of observations per GPC, fitted parameters would be noise.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BKTParams:
    p_init: float = 0.20  # prior that a fresh GPC is already known
    p_learn: float = 0.15  # chance of learning on each opportunity
    p_guess: float = 0.20  # reads it right without knowing (context, guessing)
    p_slip: float = 0.10  # knows it but misreads anyway


DEFAULT_PARAMS = BKTParams()
MASTERY_THRESHOLD = 0.85
MIN_ATTEMPTS = 8


def update(p_known: float, correct: bool, params: BKTParams = DEFAULT_PARAMS) -> float:
    if correct:
        num = p_known * (1 - params.p_slip)
        den = num + (1 - p_known) * params.p_guess
    else:
        num = p_known * params.p_slip
        den = num + (1 - p_known) * (1 - params.p_guess)
    posterior = num / den if den > 0 else p_known
    return posterior + (1 - posterior) * params.p_learn


@dataclass(slots=True)
class GpcState:
    p_known: float = DEFAULT_PARAMS.p_init
    attempts: int = 0
    correct: int = 0

    def observe(self, correct: bool, params: BKTParams = DEFAULT_PARAMS) -> None:
        self.p_known = update(self.p_known, correct, params)
        self.attempts += 1
        self.correct += int(correct)

    @property
    def mastered(self) -> bool:
        return self.p_known >= MASTERY_THRESHOLD and self.attempts >= MIN_ATTEMPTS


def level_mastered(level_gpc_keys: Iterable[str], states: Mapping[str, GpcState]) -> bool:
    """A level is mastered when every GPC it introduces is mastered."""
    keys = list(level_gpc_keys)
    return bool(keys) and all(k in states and states[k].mastered for k in keys)


def weakest(states: Mapping[str, GpcState], candidates: Iterable[str], k: int) -> list[str]:
    """The ``k`` least-known GPCs among ``candidates`` (unseen ones count as p_init)."""
    scored = sorted(
        candidates,
        key=lambda key: (states[key].p_known if key in states else DEFAULT_PARAMS.p_init, key),
    )
    return scored[:k]
