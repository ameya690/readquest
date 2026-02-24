"""Align what the child said (ASR words) to what the page says (expected words).

Weighted Levenshtein: insert/delete cost 1, substitution cost depends on how
alike two words *sound* (Double Metaphone), so "cap" for "cat" lines up as a
substitution of that word instead of drifting the alignment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from metaphone import doublemetaphone

from readquest.phonics.decodability import pronunciations

_NUMBERS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
    "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten",
}  # fmt: skip
_STRIP = re.compile(r"[^a-z0-9']+")


def normalize(word: str) -> str:
    w = _STRIP.sub("", word.lower()).strip("'")
    return _NUMBERS.get(w, w)


@cache
def _pron_set(word: str) -> frozenset[tuple[str, ...]]:
    return frozenset(tuple(p for p, _ in pron) for pron in pronunciations(word))


def same_word(expected: str, heard: str) -> bool:
    """Exact match or homophone (``to``/``two``, ``see``/``sea``)."""
    if expected == heard:
        return True
    a, b = _pron_set(expected), _pron_set(heard)
    return bool(a and b and a & b)


@cache
def _metaphone(word: str) -> tuple[str, str]:
    primary, secondary = doublemetaphone(word)
    return str(primary), str(secondary or "")


def sound_alike(a: str, b: str) -> bool:
    if not a or not b:
        return False
    pa, sa = _metaphone(a)
    pb, sb = _metaphone(b)
    codes_a = {c for c in (pa, sa) if c}
    codes_b = {c for c in (pb, sb) if c}
    if codes_a & codes_b:
        return True
    # Partial attempts ("ca-" for "cat") and shared onset+rime.
    return a.startswith(b) or b.startswith(a) or (len(a) > 2 and a[:2] == b[:2] and a[-1] == b[-1])


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def looks_like_attempt(target: str, attempt: str) -> bool:
    """Could ``attempt`` be a try at ``target``? ("ca", "cap", "kat" for "cat")."""
    if not target or not attempt or target == attempt:
        return False
    if sound_alike(target, attempt):
        return True
    return target[0] == attempt[0] and _edit_distance(target, attempt) <= max(1, len(target) // 2)


def substitution_cost(expected: str, heard: str) -> float:
    if same_word(expected, heard):
        return 0.0
    if sound_alike(expected, heard):
        return 0.6
    return 1.0


class Op(StrEnum):
    MATCH = "match"
    SUB = "sub"
    DEL = "del"  # expected word not read (omission)
    INS = "ins"  # extra word read (insertion)


@dataclass(frozen=True, slots=True)
class AlignOp:
    op: Op
    exp_idx: int | None
    hyp_idx: int | None


def align(expected: list[str], heard: list[str]) -> list[AlignOp]:
    """Return the minimum-cost edit script, in reading order.

    Inputs must already be normalized. O(n*m), n and m are sentence-sized.
    """
    n, m = len(expected), len(heard)
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    back: list[list[Op | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            here = cost[i][j]
            if here == inf:
                continue
            if i < n and j < m:
                c = here + substitution_cost(expected[i], heard[j])
                if c < cost[i + 1][j + 1]:
                    cost[i + 1][j + 1] = c
                    back[i + 1][j + 1] = Op.MATCH if c == here else Op.SUB
            if j < m and here + 1 < cost[i][j + 1]:
                cost[i][j + 1] = here + 1
                back[i][j + 1] = Op.INS
            if i < n and here + 1 < cost[i + 1][j]:
                cost[i + 1][j] = here + 1
                back[i + 1][j] = Op.DEL

    ops: list[AlignOp] = []
    i, j = n, m
    while i > 0 or j > 0:
        op = back[i][j]
        if op in (Op.MATCH, Op.SUB):
            i, j = i - 1, j - 1
            ops.append(AlignOp(op, i, j))
        elif op is Op.INS:
            j -= 1
            ops.append(AlignOp(Op.INS, None, j))
        elif op is Op.DEL:
            i -= 1
            ops.append(AlignOp(Op.DEL, i, None))
        else:  # pragma: no cover - unreachable for a filled table
            raise AssertionError("broken backtrace")
    ops.reverse()
    return ops
