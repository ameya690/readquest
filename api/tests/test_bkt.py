from readquest.mastery.bkt import (
    MASTERY_THRESHOLD,
    MIN_ATTEMPTS,
    GpcState,
    level_mastered,
    update,
    weakest,
)


def test_correct_raises_and_error_lowers() -> None:
    assert update(0.5, True) > 0.5
    assert update(0.5, False) < 0.5


def test_mastery_needs_both_probability_and_attempts() -> None:
    st = GpcState()
    for _ in range(4):
        st.observe(True)
    assert st.p_known >= MASTERY_THRESHOLD  # converges fast...
    assert not st.mastered  # ...but too few attempts
    for _ in range(MIN_ATTEMPTS - 4):
        st.observe(True)
    assert st.mastered


def test_one_slip_does_not_erase_mastery() -> None:
    st = GpcState()
    for _ in range(10):
        st.observe(True)
    st.observe(False)
    assert st.p_known > 0.5


def test_level_mastered_requires_every_gpc() -> None:
    good = GpcState(p_known=0.95, attempts=10, correct=10)
    assert level_mastered(["a", "b"], {"a": good, "b": good})
    assert not level_mastered(["a", "b"], {"a": good})
    assert not level_mastered([], {})


def test_weakest_orders_unseen_as_prior() -> None:
    states = {"a": GpcState(p_known=0.9), "b": GpcState(p_known=0.1)}
    assert weakest(states, ["a", "b", "c"], 2) == ["b", "c"]
