"""Decide whether a word is decodable at a given phonics level.

A word is *decodable* at level N when its spelling can be segmented, left to
right, into graphemes whose sounds line up with one of the word's CMUdict
pronunciations, using only GPCs introduced at levels <= N.

Two pragmatic extensions keep multi-syllable words honest without listing
every spelling in the curriculum:

* **Vowel reduction** - an unstressed vowel (AH0 / IH0 / schwa) may be spelled
  by any single vowel letter the child already knows (``rabbit``, ``lemon``).
* **Medial doubling** - a doubled consonant inside a word (``rabbit``,
  ``puppet``) reads as the single consonant. Final doubles (``puff``, ``bell``)
  still require the explicit level-7 GPCs.

The segmentation also tells us *which* GPCs a word exercises, which is what
mastery tracking and story targeting key off.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache

import cmudict

from readquest.phonics.curriculum import GPC, Curriculum

_VOWEL_LETTERS = frozenset("aeiou")
_REDUCED = frozenset({"AH", "IH", "ER"})
_TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

Phones = tuple[tuple[str, int | None], ...]
Seg = list[str] | None
_Go = Callable[[int, int, frozenset[int]], Seg]


@cache
def _cmu() -> dict[str, list[list[str]]]:
    return cmudict.dict()


def pronunciations(word: str) -> list[list[tuple[str, int | None]]]:
    """CMUdict pronunciations as (phone, stress) pairs; stress is None for consonants."""
    out: list[list[tuple[str, int | None]]] = []
    for pron in _cmu().get(word.lower(), []):
        phones: list[tuple[str, int | None]] = []
        for p in pron:
            if p[-1].isdigit():
                phones.append((p[:-1], int(p[-1])))
            else:
                phones.append((p, None))
        out.append(phones)
    return out


def syllable_count(word: str) -> int:
    prons = pronunciations(word)
    if prons:
        return max(1, sum(1 for _, s in prons[0] if s is not None))
    # Fallback heuristic for words CMUdict doesn't know (names, made-up words).
    groups = re.findall(r"[aeiouy]+", word.lower())
    n = len(groups) - (1 if word.lower().endswith("e") and len(groups) > 1 else 0)
    return max(1, n)


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text)


@dataclass(frozen=True, slots=True)
class WordAnalysis:
    word: str
    decodable: bool
    sight_word: bool
    allowed_extra: bool
    gpcs: tuple[str, ...]
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.decodable or self.sight_word or self.allowed_extra


class Decoder:
    """Decodability checker bound to a curriculum level."""

    def __init__(
        self, curriculum: Curriculum, level: int, extra_allowed: Iterable[str] = ()
    ) -> None:
        self.curriculum = curriculum
        self.level = level
        self._gpcs = curriculum.gpcs_up_to(level)
        self._sight = curriculum.sight_words_up_to(level)
        self._extra = frozenset(w.lower() for w in extra_allowed)
        self._by_first: dict[str, list[GPC]] = {}
        for g in self._gpcs:
            self._by_first.setdefault(g.grapheme[0], []).append(g)
        for lst in self._by_first.values():
            # Longest grapheme first so "tch" is tried before "t".
            lst.sort(key=lambda g: -len(g.grapheme.replace("_", "")))
        self._single_letter: dict[str, list[GPC]] = {}
        for g in self._gpcs:
            if len(g.grapheme) == 1:
                self._single_letter.setdefault(g.grapheme, []).append(g)

    def analyze(self, word: str) -> WordAnalysis:
        lw = word.lower()
        sight = lw in self._sight
        extra = lw in self._extra
        letters = lw.replace("'", "")
        prons = pronunciations(lw)
        if not prons:
            return WordAnalysis(word, False, sight, extra, (), "not in pronouncing dictionary")
        for pron in prons:
            seg = self._segment(letters, tuple(pron))
            if seg is not None:
                return WordAnalysis(word, True, sight, extra, tuple(dict.fromkeys(seg)))
        return WordAnalysis(word, False, sight, extra, (), f"needs GPCs beyond level {self.level}")

    # -- segmentation ------------------------------------------------------

    def _segment(self, letters: str, phones: Phones) -> Seg:
        memo: dict[tuple[int, int, frozenset[int]], Seg] = {}

        def go(i: int, j: int, silent: frozenset[int]) -> Seg:
            if i in silent:
                return go(i + 1, j, silent - {i})
            if i == len(letters):
                return [] if j == len(phones) and not silent else None
            state = (i, j, silent)
            if state in memo:
                return memo[state]
            result: Seg = None
            for g in self._by_first.get(letters[i], []):
                result = self._try_gpc(g, letters, phones, i, j, silent, go)
                if result is not None:
                    break
            if result is None:
                result = self._try_reduction(letters, phones, i, j, silent, go)
            if result is None:
                result = self._try_medial_double(letters, phones, i, j, silent, go)
            memo[state] = result
            return result

        return go(0, 0, frozenset())

    @staticmethod
    def _phones_match(phones: Phones, j: int, want: tuple[str, ...]) -> bool:
        if j + len(want) > len(phones):
            return False
        return all(phones[j + k][0] == want[k] for k in range(len(want)))

    def _try_gpc(
        self, g: GPC, letters: str, phones: Phones, i: int, j: int, silent: frozenset[int], go: _Go
    ) -> Seg:
        if g.is_split_digraph:
            vowel = g.grapheme[0]
            if letters[i] != vowel or not self._phones_match(phones, j, g.phonemes):
                return None
            # vowel + 1-2 consonants + silent 'e'
            for gap in (1, 2):
                k = i + 1 + gap
                if (
                    k < len(letters)
                    and letters[k] == "e"
                    and all(c not in _VOWEL_LETTERS for c in letters[i + 1 : k])
                ):
                    rest = go(i + 1, j + len(g.phonemes), silent | {k})
                    if rest is not None:
                        return [g.key, *rest]
            return None
        if not letters.startswith(g.grapheme, i):
            return None
        if not self._phones_match(phones, j, g.phonemes):
            return None
        rest = go(i + len(g.grapheme), j + len(g.phonemes), silent)
        return None if rest is None else [g.key, *rest]

    def _try_reduction(
        self, letters: str, phones: Phones, i: int, j: int, silent: frozenset[int], go: _Go
    ) -> Seg:
        c = letters[i]
        if c not in _VOWEL_LETTERS or j >= len(phones):
            return None
        phone, stress = phones[j]
        if stress != 0 or phone not in _REDUCED:
            return None
        known = self._single_letter.get(c)
        if not known:
            return None
        rest = go(i + 1, j + 1, silent)
        return None if rest is None else [known[0].key, *rest]

    def _try_medial_double(
        self, letters: str, phones: Phones, i: int, j: int, silent: frozenset[int], go: _Go
    ) -> Seg:
        if i + 2 >= len(letters) or letters[i] != letters[i + 1] or letters[i] in _VOWEL_LETTERS:
            return None
        for g in self._single_letter.get(letters[i], []):
            if self._phones_match(phones, j, g.phonemes):
                rest = go(i + 2, j + len(g.phonemes), silent)
                if rest is not None:
                    return [g.key, *rest]
        return None
