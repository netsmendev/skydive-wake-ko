"""윈도우에서만: 가짜 Skydive를 열어 열기 -> 마이크 키 -> 닫기까지 실제 창으로 확인한다."""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

tk = pytest.importorskip("tkinter")
from skydive_wake_ko import config, skydive  # noqa: E402
from skydive_wake_ko.commands import Command  # noqa: E402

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
    cfg = config.Config(wake_phrase="코비야 일하자", stop_phrase="이제 그만하자", sound=False)
    for attempt in range(5):
        try:
            a = mod.App(cfg, tray=False)
            break
        except tk.TclError:
            # 윈도우에서는 창을 연달아 만들 때 가끔 실패하므로 다시 해 본다
            if sys.platform != "win32":
                pytest.skip("화면 없음")
            if attempt == 4:
                raise
            time.sleep(1)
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
    app.on_heard("커피 주세요")
    assert "반응하지 않습니다" in s.heard.get()
    s.phrase.set("다백아 일어나")
    s.start_enroll()
    for heard in ("일어나", "다베가 일어나.", "다베가 이러나", "다백아 일어나"):
        app.memory.clear()
        app.on_heard(heard)
    assert s.enroll_left == 0 and s.aliases == ["다베가 일어나", "다베가 이러나"]
    assert "Skydive가 켜집니다" in s.heard.get()
    app.memory.clear()
    app.on_heard("다베가")
    app.on_heard("저장해.")
    assert "명령 실행: 저장해" in s.heard.get()
    app.root.update()
    s.save()
    saved = config.load(tmp_path / "config.json")
    assert saved.wake_phrase == "다백아 일어나" and len(saved.wake_aliases) == 2
    assert saved.command_name == "" and saved.called_names == ["다백아", "다베가"]
    assert app.settings is None


def test_commands_run_only_when_idle(app, monkeypatch):
    done = []
    monkeypatch.setattr(skydive, "run_command", lambda kind, value: done.append((kind, value)) or value != "f5")
    app.cfg.commands.append(Command("새로 고침", "keys", "f5"))
    app.on_heard("코비야 저장해.")
    assert pump(app, lambda: not app.busy)
    app.on_heard("코비아")                    # 쉬었다 말해도 이어서 알아듣는다
    app.on_heard("위로 올려")
    assert pump(app, lambda: not app.busy)
    app.on_heard("위로 올려")                 # 이름 없이 말하면 무시한다
    app.on_heard("코비야 새로 고침")            # 실패해도 다음 명령을 받는다
    assert pump(app, lambda: not app.busy)
    assert done == [("keys", "ctrl+s"), ("mouse", "up"), ("keys", "f5")]
    app.session = True
    app.on_heard("코비야 저장해.")
    app.session, app.cfg.commands_on = False, False
    app.memory.clear()
    app.on_heard("코비야 저장해.")
    assert len(done) == 3 and not app.busy


def test_command_dialog(app, monkeypatch, tmp_path):
    from skydive_wake_ko import ui

    said = []
    monkeypatch.setattr(ui.messagebox, "showwarning", lambda _t, text, **_k: said.append(text))
    app.open_settings()
    tab = app.settings.commands
    count = len(tab.items)

    def fill(index, say, kind, value=""):
        d = ui.CommandDialog(tab, index)
        d.say.set(say)
        d.kind.set(ui.KINDS[kind])
        d._kind_changed()
        if kind in d.values:
            d.values[kind].set(value)
        app.root.update()
        d.accept()
        alive = bool(d.win.winfo_exists())
        if alive:
            d.win.destroy()
        return not alive

    assert fill(None, "새 탭 열어", "keys", "Ctrl + T")
    assert tab.items[-1] == Command("새 탭 열어", "keys", "ctrl+t") and len(tab.items) == count + 1
    assert fill(None, "우리 가게 홈페이지", "open", "https://example.com")
    assert fill(count, "새 탭 만들어", "keys", "ctrl+t")
    assert not fill(None, "저장 해", "keys", "ctrl+t") and "비슷합니다" in said[-1]
    assert not fill(None, "이상한 키", "keys", "ctrl+없음") and "단축키" in said[-1]
    assert not fill(None, "없는 파일", "open", str(tmp_path / "없음.exe")) and "찾지 못했습니다" in said[-1]
    assert not fill(None, "잠가 버려", "keys", "win+l") and "화면 잠그기" in said[-1]
    tab.name.set("비서야")
    app.settings.save()
    saved = config.load(tmp_path / "config.json")
    assert saved.command_name == "비서야" and saved.commands[count].say == "새 탭 만들어"


@pytest.mark.parametrize("percent", [100, 150])
def test_settings_fit_on_small_laptop(app, percent):
    """1920x1080에 배율 150%면 쓸 수 있는 높이가 약 670이다. 제목 줄을 빼고도 저장 버튼이 보여야 한다."""
    app.root.tk.call("tk", "scaling", 96 * percent / 100 / 72)
    app.open_settings()
    app.root.update()
    win = app.settings.win
    scale = win.winfo_fpixels("1i") / 96
    print(f"창 크기 {win.winfo_width()}x{win.winfo_height()}, 배율 {scale:.2f}")
    assert win.winfo_reqheight() / scale <= 630


@pytest.mark.skipif(sys.platform != "win32", reason="윈도우 전용")
def test_real_keys_and_mouse(app, tmp_path):
    """실제로 누른 키와 마우스가 맨 앞 창에 들어가는지 확인한다."""
    import ctypes

    log = tmp_path / "keys.txt"
    log.write_text("")
    target = subprocess.Popen([sys.executable, str(HERE / "fake_skydive.py"), str(log), "Target"])
    try:
        assert pump(app, lambda: "focus" in log.read_text())
        ctypes.windll.user32.SetCursorPos(400, 160)
        for heard, expect in [("코비야 저장해", "key s 4"), ("코비야 되돌려", "key z 4"), ("코비야 클릭해", "click 1"),
                              ("코비야 오른쪽 클릭", "click 3"), ("코비야 두 번 클릭", "double"),
                              ("코비야 위로 올려", "wheel 120"), ("코비야 아래로 내려", "wheel -120")]:
            app.on_heard(heard)
            assert pump(app, lambda: expect in log.read_text() and not app.busy, 5), (heard, log.read_text())
        # Ctrl 같은 키가 눌린 채 남지 않는다
        assert not any(ctypes.windll.user32.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B))
    finally:
        target.kill()


@pytest.mark.skipif(sys.platform != "win32", reason="윈도우 전용")
def test_open_file(tmp_path):
    mark = tmp_path / "opened.txt"
    script = tmp_path / "run me.cmd"
    script.write_text(f'@echo ok> "{mark}"\n')
    assert skydive.open_target(str(script))
    end = time.monotonic() + 15
    while not mark.exists() and time.monotonic() < end:
        time.sleep(0.2)
    assert mark.exists()
    assert not skydive.open_target(str(tmp_path / "없음.exe"))


@pytest.mark.skipif(not os.environ.get("SHOT_DIR"), reason="화면 저장용")
def test_screenshots(app):
    from PIL import ImageGrab

    from skydive_wake_ko import ui

    app.open_settings()
    s = app.settings
    s.win.attributes("-topmost", True)
    out = Path(os.environ["SHOT_DIR"])
    out.mkdir(exist_ok=True)

    def shot(name):
        for _ in range(10):
            app.root.update()
            time.sleep(0.05)
        w = s.win
        x, y = w.winfo_rootx(), w.winfo_rooty()
        ImageGrab.grab((x, y, x + w.winfo_width(), y + w.winfo_height()),
                       **({} if sys.platform == "win32" else {"xdisplay": os.environ["DISPLAY"]})).save(out / name)

    app.on_heard("코비아 일하자.")
    shot("1_wake.png")
    s.tabs.select(1)
    app.on_heard("코비아 저장해.")
    shot("2_commands.png")
    d = ui.CommandDialog(s.commands, 0)
    d.win.attributes("-topmost", True)
    shot("3_dialog.png")
    d.win.destroy()
    s.tabs.select(2)
    shot("4_more.png")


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
