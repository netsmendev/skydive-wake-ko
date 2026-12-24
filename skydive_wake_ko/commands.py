"""음성 명령: "이름 + 명령"을 듣고 단축키, 마우스, 프로그램 열기를 고른다."""

from __future__ import annotations

from dataclasses import dataclass

from .match import best_score, similarity, syllables

KINDS = {"keys": "단축키 누르기", "mouse": "마우스", "open": "열기 (프로그램, 파일, 주소)", "lock": "화면 잠그기"}
MOUSE = {"click": "클릭", "double": "두 번 클릭", "right": "오른쪽 클릭",
         "up": "위로 스크롤", "down": "아래로 스크롤"}
MEDIA = {"volume_up": "소리 크게", "volume_down": "소리 작게", "volume_mute": "소리 끄기/켜기",
         "play_pause": "재생/멈춤", "next_track": "다음 곡", "prev_track": "이전 곡"}
MARGIN = 0.04       # 1등과 2등이 이만큼도 차이 나지 않으면 실행하지 않는다
TOO_CLOSE = 0.80    # 등록할 때 이보다 비슷한 말은 받지 않는다


@dataclass
class Command:
    say: str
    kind: str
    value: str = ""

    def describe(self) -> str:
        if self.kind == "mouse":
            return MOUSE.get(self.value, self.value)
        if self.kind == "lock":
            return KINDS["lock"]
        if self.kind == "open":
            return "열기: " + self.value
        keys, _, times = self.value.partition("*")
        shown = MEDIA.get(keys) or "+".join(k.capitalize() for k in keys.split("+"))
        return shown + (f" ({times}번)" if times and keys not in MEDIA else "")


def defaults() -> list[Command]:
    keys = [
        ("바탕화면 보여줘", "win+d"), ("다른 창 보여줘", "alt+tab"), ("창 크게 해줘", "win+up"), ("창 내려줘", "win+down"),
        ("내 폴더 열어", "win+e"), ("복사해", "ctrl+c"), ("붙여넣기", "ctrl+v"), ("저장해", "ctrl+s"),
        ("되돌려", "ctrl+z"), ("전체 선택", "ctrl+a"), ("화면 캡처", "win+shift+s"),
        ("소리 키워", "volume_up*5"), ("소리 줄여", "volume_down*5"), ("소리 꺼", "volume_mute"),
        ("노래 틀어", "play_pause"), ("다음 곡", "next_track"),
    ]
    mouse = [("클릭해", "click"), ("두 번 클릭", "double"), ("오른쪽 클릭", "right"),
             ("위로 올려", "up"), ("아래로 내려", "down")]
    return ([Command(s, "keys", v) for s, v in keys] + [Command(s, "mouse", v) for s, v in mouse]
            + [Command("화면 잠금", "lock")])


def clean(raw: object) -> list[Command] | None:
    """설정 파일에서 읽은 목록. 틀린 항목은 버리고, 목록이 아니면 None."""
    if not isinstance(raw, list):
        return None
    out = []
    for item in raw:
        if (isinstance(item, dict) and item.get("kind") in KINDS and isinstance(item.get("say"), str)
                and isinstance(item.get("value", ""), str) and item["say"].strip()):
            out.append(Command(item["say"].strip(), item["kind"], item.get("value", "")))
    return out


def names(name: str, wake_phrase: str, wake_aliases: list[str]) -> list[str]:
    """부르는 이름과, 목소리 등록 때 그 이름이 들린 모양들."""
    out = [name.strip()]
    size = len(name.split())
    if size and wake_phrase.split()[:size] == name.split():
        for alias in wake_aliases:
            heard = " ".join(alias.split()[:size])
            if heard not in out and similarity(name, heard) >= 0.6:
                out.append(heard)
    return [n for n in out if n]


def pick(heard: str, called: list[str], commands: list[Command], threshold: float,
         rivals: list[str] = ()) -> Command | None:
    """들린 말에 맞는 명령 하나. 애매하면 None.

    이름이 같이 들려야 하고, 명령 부분만 따로 봐도 충분히 비슷해야 한다.
    rivals는 호출어처럼 명령과 겨룰 다른 말이다.
    """
    if not called or max(similarity(n, heard) for n in called) < 0.6:
        return None
    scored = []
    for command in commands:
        whole = best_score([f"{n} {command.say}" for n in called], heard, max_extra=0.6)
        part = similarity(command.say, heard)
        if whole >= threshold and part >= threshold - 0.05:
            scored.append((whole + part, command))
    if not scored:
        return None
    scored.sort(key=lambda s: s[0], reverse=True)
    top = scored[0][0]
    if len(scored) > 1 and top - scored[1][0] < MARGIN:
        return None
    if rivals and best_score(list(rivals), heard) * 2 >= top:
        return None
    return scored[0][1]


def say_problem(say: str, others: list[str]) -> str | None:
    """명령으로 쓰기 어려운 말이면 이유를 돌려준다."""
    if syllables(say) < 2:
        return "명령은 두 글자 이상으로 적어 주세요."
    if not any(0xAC00 <= ord(c) <= 0xD7A3 for c in say):
        return "명령은 한글로 적어 주세요."
    for other in others:
        if min(similarity(say, other), similarity(other, say)) >= TOO_CLOSE:
            return f"\"{other}\"와 소리가 너무 비슷합니다. 다르게 정해 주세요."
    return None
