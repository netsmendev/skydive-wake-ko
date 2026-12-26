import json

import pytest

from skydive_wake_ko import config
from skydive_wake_ko.commands import Command, clean, defaults, guess_name, learn, names, pick, pick_bare, say_problem
from skydive_wake_ko.match import Memory

D = defaults()


def said(heard, called=("코비야",), commands=D):
    found = pick(heard, list(called), commands, 0.85, ["코비야 일하자"])
    return found.say if found else None


@pytest.mark.parametrize("command", D, ids=lambda c: c.say)
def test_every_default_is_heard_and_distinct(command):
    assert said(f"코비야 {command.say}") == command.say
    assert said(f"고비아, {command.say}.") == command.say
    assert say_problem(command.say, [c.say for c in D if c is not command]) is None


@pytest.mark.parametrize("heard", ["", "저장해", "코비야", "코비야 일하자", "커피 저장해", "이거 저장해 줘", "코비야 밥 먹자",
                                   "어제 코비야 저장해 라고 말했더니 정말로 저장이 됐어"])
def test_ignored(heard):
    assert said(heard) is None


def test_ambiguous_is_not_run():
    twins = [Command("불 켜줘", "keys", "f1"), Command("불 켜줘", "keys", "f2")]
    assert said("코비야 불 켜줘", commands=twins) is None


def test_names_follow_enrolled_voice():
    assert names("다백아", "다백아 일어나", ["다베가 일어나", "다베가 이러나"]) == ["다백아", "다베가"]
    assert names("비서야", "다백아 일어나", ["다베가 일어나"]) == ["비서야"]


@pytest.mark.parametrize("phrase, aliases, name", [
    ("코비야 일하자", [], "코비야"), ("코비야일하자", [], "코비야"), ("다백아일어나", [], "다백아"),
    ("코비야일하자", ["코비아 일하자", "코디아 이러잖아"], "코비야"), ("헤이스카이", [], ""),
    ("헤이스카이", ["헤이 스카이"], "헤이"), ("", [], "")])
def test_guess_name(phrase, aliases, name):
    assert guess_name(phrase, aliases) == name


def test_phrase_without_spaces_still_runs_commands():
    cfg = config.Config(wake_phrase="코비야일하자", wake_aliases=["코비아 일하자", "코디아 이러잖아"])
    assert cfg.called_names == ["코비야", "코비아", "코디아"]
    for c in D:
        assert pick(f"코비야 {c.say}", cfg.called_names, D, 0.85, cfg.wake_phrases) == c
    assert pick("코비야 일하자", cfg.called_names, D, 0.85, cfg.wake_phrases) is None


def test_bare_commands():
    for c in D:
        assert pick_bare(c.say + ".", D, 0.77) == c
    for heard in ["", "메뉴판 보여줘", "단무지 다른 거 보여줘", "불 꺼", "저장했어", "이거 복사해 와", "다음 곡 뭐야",
                  "창문 내려줘", "코비야 일하자", "어제 말한 것 좀 저장해"]:
        assert pick_bare(heard, D, 0.77) is None, heard


def test_learn_rejects_dangerous_forms():
    own = defaults()
    sound_off = next(c for c in own if c.say == "소리 꺼")
    assert learn(sound_off, "코비야 소리 거.", ["코비야"], own) is None and sound_off.heard == ["소리 거"]
    assert learn(sound_off, "소리 키워", ["코비야"], own) and learn(sound_off, "꺼", ["코비야"], own)
    assert learn(sound_off, "코비야", ["코비야"], own) and sound_off.heard == ["소리 거"]
    assert pick_bare("소리 거", own, 0.85) is sound_off
    raw = json.loads(json.dumps([{"say": "소리 꺼", "kind": "keys", "value": "volume_mute", "heard": ["소리 거", 3]}]))
    assert clean(raw)[0].heard == ["소리 거"]


def test_memory_joins_only_recent_short_speech():
    m = Memory()
    assert m.join("코비야", 0) == ["코비야"]
    assert m.join("저장해", 2) == ["저장해", "코비야 저장해"]
    assert m.join("복사해", 9) == ["복사해"]
    m.join("오늘은 손님이 정말 많이 왔네요", 10)
    assert m.join("저장해", 11) == ["저장해"]


def test_settings_file(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"wake_phrase": "코비야 일하자"}), "utf-8")   # 0.1.0에서 쓰던 파일
    old = config.load(path)
    assert old.commands == D and old.called == "코비야" and old.commands_on and not old.commands_bare
    path.write_text(json.dumps({"wake_phrase": "코비야일하자", "auto_close_seconds": 60}), "utf-8")
    assert config.load(path).auto_close_seconds == 300                      # 짧던 예전 기본값
    path.write_text(json.dumps({"auto_close_seconds": 60, "commands_bare": False}), "utf-8")
    assert config.load(path).auto_close_seconds == 60                       # 직접 고른 값
    old.commands = [Command("새 탭", "keys", "ctrl+t")]
    config.save(old, path)
    assert config.load(path) == old
    old.commands = []
    config.save(old, path)
    assert config.load(path).commands == []
    assert clean([{"say": "가나", "kind": "delete", "value": ""}, 3, {"say": " ", "kind": "lock"}]) == []
