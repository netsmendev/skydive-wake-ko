"""한글 발음 비교.

음성인식은 이름 같은 낯선 말을 비슷한 소리로 적는다(예: "코비야" -> "코비아", "고비야").
그래서 글자가 아니라 자모(소리) 단위로, 띄어쓰기를 무시하고 얼마나 비슷한지 0~1로 잰다.
"""

from __future__ import annotations

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ["", "ㄱ", "ㄲ", "ㄳ", "ㄴ", "ㄵ", "ㄶ", "ㄷ", "ㄹ", "ㄺ", "ㄻ", "ㄼ", "ㄽ", "ㄾ",
        "ㄿ", "ㅀ", "ㅁ", "ㅂ", "ㅄ", "ㅅ", "ㅆ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ"]

# 서로 잘못 들리기 쉬운 소리끼리는 벌점을 줄인다.
_SIMILAR = [
    ("ㄱㄲㅋㅎ", 0.35), ("ㄷㄸㅌ", 0.35), ("ㅂㅃㅍ", 0.35), ("ㅈㅉㅊ", 0.35), ("ㅅㅆ", 0.2),
    ("ㅐㅔㅒㅖ", 0.15), ("ㅙㅚㅞ", 0.1), ("ㅏㅑ", 0.3), ("ㅓㅕ", 0.3), ("ㅗㅛ", 0.3),
    ("ㅜㅠㅡ", 0.3), ("ㅣㅢㅟ", 0.3), ("ㄴㅁㅇ", 0.6), ("ㅗㅓ", 0.6),
]
_COST: dict[tuple[str, str], float] = {}
for _group, _c in _SIMILAR:
    for _a in _group:
        for _b in _group:
            _COST[_a, _b] = min(_c, _COST.get((_a, _b), 1.0))

_EXTRA = 0.8  # 호출어 중간에 다른 소리가 끼었을 때의 벌점


def jamo(text: str) -> list[str]:
    """소리 나는 자모만 남긴다. 첫소리 ㅇ, 띄어쓰기, 문장부호는 뺀다."""
    out: list[str] = []
    for ch in text:
        n = ord(ch) - 0xAC00
        if 0 <= n < 11172:
            cho, jung, jong = CHO[n // 588], JUNG[n % 588 // 28], JONG[n % 28]
            if cho != "ㅇ":
                out.append(cho)
            out.append(jung)
            if jong:
                out.append(jong)
        elif ch.isalnum():
            out.append(ch.lower())
    return out


def syllables(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def _cost(a: str, b: str) -> float:
    return 0.0 if a == b else _COST.get((a, b), 1.0)


def similarity(phrase: str, heard: str) -> float:
    """heard 안에서 phrase와 가장 비슷한 부분을 찾아 0~1로 돌려준다."""
    p, h = jamo(phrase), jamo(heard)
    if not p or not h:
        return 0.0
    prev = [0.0] * (len(h) + 1)
    for i, a in enumerate(p, 1):
        cur = [float(i)] + [0.0] * len(h)
        for j, b in enumerate(h, 1):
            cur[j] = min(prev[j - 1] + _cost(a, b), prev[j] + 1.0, cur[j - 1] + _EXTRA)
        prev = cur
    return max(0.0, 1.0 - min(prev) / len(p))


def best_score(phrases: list[str], heard: str, max_extra: float = 2.0) -> float:
    """등록된 표현 중 가장 높은 점수. 호출어보다 훨씬 긴 말(TV, 긴 대화)은 0점."""
    n = len(jamo(heard))
    best = 0.0
    for phrase in phrases:
        size = len(jamo(phrase))
        if size and n <= size * (1 + max_extra):
            best = max(best, similarity(phrase, heard))
    return best


def phrase_problem(phrase: str) -> str | None:
    """호출어로 쓰기 어려우면 이유를 돌려준다."""
    count = syllables(phrase)
    if count == 0:
        return "호출어를 입력해 주세요."
    if count < 3:
        return "너무 짧습니다. 세 글자 이상으로 정해 주세요."
    if not any(0xAC00 <= ord(c) <= 0xD7A3 for c in phrase):
        return "한글로 적어 주세요. 영어는 소리 나는 대로 적으면 됩니다. (예: 헤이 스카이)"
    return None


def phrase_hint(phrase: str) -> str:
    count = syllables(phrase)
    if count < 5:
        return "쓸 수 있지만 짧아서 잘못 켜질 수 있습니다. 5글자 이상을 권합니다."
    return "좋습니다. 평소에 쓰지 않는 말일수록 잘못 켜지지 않습니다."


def usable_alias(phrase: str, heard: str) -> bool:
    """목소리 등록 때 들린 말을 호출어로 함께 써도 안전한지 본다.

    "코비야 일하자"가 "일하자"로만 들렸을 때 그대로 등록하면 아무 때나 켜지므로 막는다.
    """
    p, h = len(jamo(phrase)), len(jamo(heard))
    return bool(h) and 0.8 * p <= h <= 1.4 * p and similarity(phrase, heard) >= 0.6


class Memory:
    """방금 들은 짧은 말을 잠깐 기억해, "코비야 (쉬고) 일하자"처럼 나눠 말해도 이어 붙인다."""

    WAIT = 4.0          # 앞말이 끝나고 뒷말이 끝날 때까지 기다리는 시간(초)
    LONGEST = 8         # 이보다 긴 앞말은 대화로 보고 잇지 않는다(글자 수)

    def __init__(self) -> None:
        self._text, self._time = "", 0.0

    def join(self, text: str, now: float) -> list[str]:
        """들린 말 그대로와, 앞말을 붙인 것. 앞의 것부터 확인하면 된다."""
        out = [text]
        if self._text and now - self._time <= self.WAIT:
            out.append(f"{self._text} {text}")
        self._text, self._time = (text, now) if syllables(text) <= self.LONGEST else ("", 0.0)
        return out

    def clear(self) -> None:
        self._text = ""
