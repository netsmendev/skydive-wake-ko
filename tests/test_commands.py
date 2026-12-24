import json

import pytest

from skydive_wake_ko import config
from skydive_wake_ko.commands import Command, clean, defaults, names, pick, say_problem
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
    assert old.commands == D and old.called == "코비야" and old.commands_on
    old.commands = [Command("새 탭", "keys", "ctrl+t")]
    config.save(old, path)
    assert config.load(path) == old
    old.commands = []
    config.save(old, path)
    assert config.load(path).commands == []
    assert clean([{"say": "가나", "kind": "delete", "value": ""}, 3, {"say": " ", "kind": "lock"}]) == []
