import pytest

from skydive_wake_ko.config import SENSITIVITY
from skydive_wake_ko.match import best_score, jamo, phrase_problem, similarity, usable_alias

NORMAL = SENSITIVITY["보통"]
WAKE = "코비야 일하자"


@pytest.mark.parametrize("heard", ["코비야 일하자", "코비야일하자.", "코비아 일 하자", "고비야, 일하자", "호비야 일하자",
                                   "자 코비야 일하자"])
def test_hears_similar_sounds(heard):
    assert best_score([WAKE], heard) >= NORMAL


@pytest.mark.parametrize("heard", ["", "일하자", "코비야", "우리 이제 일하자", "코끼리야 일하자", "이제 일하러 가자",
                                   "짜장면 두 그릇하고 탕수육 하나 주세요", "...", "hello"])
def test_ignores_other_speech(heard):
    assert best_score([WAKE], heard) < NORMAL


def test_long_speech_containing_phrase_is_ignored():
    assert similarity(WAKE, "어제 텔레비전에서 누가 코비야 일하자 하고 말하는 장면이 나왔는데 재미있었어") == 1
    assert best_score([WAKE], "어제 텔레비전에서 누가 코비야 일하자 하고 말하는 장면이 나왔는데 재미있었어") == 0


def test_alias_must_not_be_a_fragment():
    assert usable_alias(WAKE, "코비아 일하자.")
    assert not usable_alias(WAKE, "일하자")
    assert not usable_alias(WAKE, "짜장면 주세요")


def test_phrase_rules():
    assert phrase_problem("") and phrase_problem("야") and phrase_problem("hello")
    assert phrase_problem(WAKE) is None and phrase_problem("헤이 스카이") is None


def test_jamo():
    assert jamo("일 하자!") == ["ㅣ", "ㄹ", "ㅎ", "ㅏ", "ㅈ", "ㅏ"]
