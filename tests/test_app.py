"""윈도우에서만: 가짜 Skydive를 열어 열기 -> 마이크 키 -> 닫기까지 실제 창으로 확인한다."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")
from skydive_wake_ko import config, skydive  # noqa: E402

HERE = Path(__file__).parent


def test_hotkey_names():
    assert skydive.parse_hotkey("ctrl+shift+space") == [0x11, 0x10, 0x20]
    assert skydive.parse_hotkey("") == []
    with pytest.raises(ValueError):
        skydive.parse_hotkey("ctrl+없는키")


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("SKYDIVE_WAKE_HOME", str(tmp_path))
    from skydive_wake_ko import app as mod

    monkeypatch.setattr(mod, "input_devices", lambda: ["마이크 A"])
    monkeypatch.setattr(mod.skydive, "autostart_enabled", lambda: False)
    try:
        a = mod.App(config.Config(wake_phrase="코비야 일하자", stop_phrase="이제 그만하자", sound=False), tray=False)
    except tk.TclError:
        pytest.skip("화면 없음")
    a.mic_state = "ready"
    yield a
    a.root.destroy()


def pump(a, until, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        while not a.events.empty():
            a.handle(a.events.get())
        a.root.update()
        time.sleep(0.05)
    return until()


def test_state_machine(app, monkeypatch):
    calls = []
    monkeypatch.setattr(skydive, "open_skydive", lambda *a: calls.append("open") or "ok")
    monkeypatch.setattr(skydive, "close_skydive", lambda: calls.append("close") or True)
    app.on_heard("짜장면 하나 주세요")
    assert not app.busy
    app.on_heard("코비아 일하자.")
    assert pump(app, lambda: app.session)
    app.last_action = 0
    app.on_heard("코비야 일하자")           # 이미 열려 있으면 다시 열지 않는다
    app.on_heard("이제 그만하자")
    assert pump(app, lambda: not app.session and not app.busy)
    assert calls == ["open", "close"]
    monkeypatch.setattr(skydive, "open_skydive", lambda *a: "no_window")
    app.last_action = 0
    app.on_heard("코비야 일하자")
    assert pump(app, lambda: not app.busy) and not app.session


def test_settings_window(app, tmp_path):
    app.open_settings()
    s = app.settings
    s.on_heard("커피 주세요")
    assert "켜지지 않습니다" in s.heard.get()
    s.phrase.set("다백아 일어나")
    s.start_enroll()
    for heard in ("일어나", "다베가 일어나.", "다베가 이러나", "다백아 일어나"):
        s.on_heard(heard)
    assert s.enroll_left == 0 and s.aliases == ["다베가 일어나", "다베가 이러나"]
    assert "켜집니다" in s.heard.get()
    app.root.update()
    s.save()
    saved = config.load(tmp_path / "config.json")
    assert saved.wake_phrase == "다백아 일어나" and len(saved.wake_aliases) == 2
    assert app.settings is None


@pytest.mark.skipif(sys.platform != "win32", reason="윈도우 전용")
def test_real_window(app, monkeypatch, tmp_path):
    exe = Path(sys.base_prefix) / "Skydive.exe"      # 이름만 바꾼 파이썬
    shutil.copy(Path(sys.base_prefix) / "pythonw.exe", exe)
    log = tmp_path / "keys.txt"
    log.write_text("")
    monkeypatch.setenv("SKYDIVE_WAKE_TEST_TARGET",
                       subprocess.list2cmdline([str(exe), str(HERE / "fake_skydive.py"), str(log)]))
    try:
        assert skydive.find_window() is None
        app.on_heard("코비야 일하자")
        assert pump(app, lambda: app.session), "열리지 않음"
        assert pump(app, lambda: "key d 4" in log.read_text()), log.read_text()
        assert skydive.close_skydive()
        assert "closed" in log.read_text()
        app.busy = False
        app.check_session()
        assert not app.session
    finally:
        subprocess.run(["taskkill", "/F", "/IM", "Skydive.exe"], capture_output=True)
        time.sleep(0.5)
        exe.unlink(missing_ok=True)
