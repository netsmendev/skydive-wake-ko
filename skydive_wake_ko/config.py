"""설정 저장. %APPDATA%\\SkydiveWakeKo\\config.json"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_ID, commands
from .commands import Command

SENSITIVITY = {"엄격": 0.92, "보통": 0.85, "느슨": 0.77}


@dataclass
class Config:
    wake_phrase: str = ""            # 비어 있으면 처음 실행으로 보고 설정 창을 연다
    wake_aliases: list[str] = field(default_factory=list)  # 목소리 등록으로 추가된 표현
    stop_phrase: str = ""            # 비워 두면 쓰지 않음
    sensitivity: str = "보통"
    auto_close_seconds: int = 300    # 말도 움직임도 없으면 닫기. 0이면 닫지 않음
    microphone: str = ""             # 비어 있으면 윈도우 기본 마이크
    sound: bool = True
    open_method: str = "app"         # app: 앱을 바로 열기 / hotkey: 단축키 누르기
    open_hotkey: str = "ctrl+shift+space"
    voice_hotkey: str = "ctrl+d"     # 비워 두면 열기만 함
    commands_on: bool = True
    command_name: str = ""           # 비어 있으면 호출어에서 짐작한다
    commands_bare: bool = False      # 이름 없이 명령만 말해도 실행
    commands: list[Command] = field(default_factory=commands.defaults)

    @property
    def threshold(self) -> float:
        return SENSITIVITY.get(self.sensitivity, SENSITIVITY["보통"])

    @property
    def wake_phrases(self) -> list[str]:
        return [p for p in [self.wake_phrase, *self.wake_aliases] if p.strip()]

    @property
    def called(self) -> str:
        """명령 앞에 붙여 부르는 이름"""
        return self.command_name.strip() or commands.guess_name(self.wake_phrase, self.wake_aliases)

    @property
    def called_names(self) -> list[str]:
        return commands.names(self.called, self.wake_phrase, self.wake_aliases) if self.called else []

    @property
    def hints(self) -> list[str]:
        """음성인식에 미리 알려줄 말"""
        found = [self.wake_phrase, self.stop_phrase]
        if self.commands_on:
            found += [self.called, *(c.say for c in self.commands)]
        return [p for p in found if p.strip()]


def config_dir() -> Path:
    if os.environ.get("SKYDIVE_WAKE_HOME"):
        base = Path(os.environ["SKYDIVE_WAKE_HOME"])
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home())) / APP_ID
    else:
        base = Path.home() / ".config" / APP_ID
    base.mkdir(parents=True, exist_ok=True)
    return base


def load(path: Path | None = None) -> Config:
    path = path or config_dir() / "config.json"
    try:
        raw = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return Config()
    cfg, default = Config(), Config()
    if not isinstance(raw, dict):
        return cfg
    for f in fields(Config):
        if f.name == "commands":
            found = commands.clean(raw.get("commands"))
            cfg.commands = commands.defaults() if found is None else found
            continue
        value = raw.get(f.name)
        want = type(getattr(default, f.name))
        if type(value) is want and (want is not list or all(isinstance(v, str) for v in value)):
            setattr(cfg, f.name, value)
    if "commands_bare" not in raw and cfg.auto_close_seconds == 60:
        cfg.auto_close_seconds = default.auto_close_seconds     # 0.2.0까지의 짧은 기본값을 새 기본값으로
    cfg.auto_close_seconds = max(0, min(3600, cfg.auto_close_seconds))
    if cfg.sensitivity not in SENSITIVITY:
        cfg.sensitivity = default.sensitivity
    return cfg


def save(cfg: Config, path: Path | None = None) -> None:
    path = path or config_dir() / "config.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(path)
