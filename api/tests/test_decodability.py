import pytest

from readquest.phonics.curriculum import load_curriculum
from readquest.phonics.decodability import Decoder, syllable_count

CUR = load_curriculum()


@pytest.mark.parametrize(
    ("level", "word", "decodable"),
    [
        (1, "map", True),
        (1, "pin", False),  # i and n arrive at level 2
        (2, "pin", True),
        (3, "dogs", True),
        (6, "puff", False),  # final ff needs level 7
        (7, "puff", True),
        (5, "rabbit", True),  # medial double + reduced vowel
        (7, "ship", False),
        (8, "ship", True),
        (10, "cake", False),
        (11, "cake", True),
        (11, "table", False),  # -le arrives at 19
        (19, "table", True),
        (14, "dirty", True),
        (1, "xylophone", False),
    ],
)
def test_decodable_by_level(level: int, word: str, decodable: bool) -> None:
    assert Decoder(CUR, level).analyze(word).decodable is decodable


def test_reports_gpcs_used() -> None:
    a = Decoder(CUR, 11).analyze("cake")
    assert a.gpcs == ("c:K", "a_e:EY", "k:K")


def test_sight_words_and_extras_are_ok_but_not_decodable() -> None:
    d = Decoder(CUR, 1, extra_allowed=["Zoe"])
    the = d.analyze("the")
    assert the.sight_word and the.ok and not the.decodable
    assert d.analyze("Zoe").ok
    assert not d.analyze("dinosaur").ok


def test_unknown_word_is_not_decodable() -> None:
    a = Decoder(CUR, 20).analyze("blorptastic")
    assert not a.ok and "dictionary" in a.reason


def test_every_curriculum_example_is_decodable_at_its_level() -> None:
    for lvl in CUR.levels:
        d = Decoder(CUR, lvl.ordinal)
        for g in lvl.gpcs:
            assert d.analyze(g.example).decodable, (lvl.ordinal, g.key, g.example)


def test_syllables() -> None:
    assert syllable_count("cat") == 1
    assert syllable_count("rabbit") == 2
    assert syllable_count("zorbified") >= 2  # heuristic fallback
