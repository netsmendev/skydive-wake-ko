"""트레이 프로그램 본체: 들은 말을 보고 Skydive를 열고 닫는다."""

from __future__ import annotations

import logging
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox

from . import APP_NAME, commands, config, skydive
from .engine import QUIET, Listener, input_devices
from .match import Memory, best_score
from .ui import SettingsWindow, tray_image

log = logging.getLogger(__name__)
COOLDOWN = 3.0
WARN_BEFORE = 15      # 자동으로 닫기 몇 초 전에 알릴지
LONGEST_QUIET = 1800  # 움직임이 있어도 말이 이만큼(초) 없으면 잊은 것으로 보고 닫는다

PROBLEMS = {
    "no_window": "Skydive를 열지 못했습니다. ChatGPT 앱에서 Skydive를 한 번 직접 열어 설정을 마쳐 주세요.",
    "no_focus": "Skydive는 열었지만 마이크를 켜지 못했습니다. Skydive 창을 한 번 누른 뒤 다시 불러 주세요.",
    "no_admin": "Skydive는 열었지만 관리자 권한이 없어 마이크를 켜지 못했습니다. "
                "프로그램을 다시 실행하고 윈도우 확인 창에서 '예'를 눌러 주세요.",
}


class App:
    def __init__(self, cfg: config.Config | None = None, tray: bool = True) -> None:
        self.cfg = cfg or config.load()
        self.root = tk.Tk()
        self.root.withdraw()
        self.events: queue.Queue[tuple] = queue.Queue()
        self.settings: SettingsWindow | None = None
        self.mic_state = "loading"
        self.session = False      # 호출어로 연 Skydive가 떠 있는지
        self.busy = False         # 열거나 닫는 중
        self.last_voice = 0.0
        self.last_action = 0.0
        self.memory = Memory()
        self.warned = False       # 곧 닫는다고 알렸는지
        self.told_resting = False # Skydive를 쓰는 동안 명령을 쉰다고 알렸는지
        self.told_name = False    # 이름을 먼저 부르라고 알렸는지
        self.can_autostart = skydive.is_admin() and skydive.installed_safely()
        self.autostart = skydive.autostart_enabled()
        self.icon = self._make_tray() if tray else None
        self.listener = Listener(
            on_text=lambda t, level: self.events.put(("heard", t, level)),
            on_state=lambda s: self.events.put(("mic", s)),
            on_tick=self._tick)
        self.listener.device = self.cfg.microphone
        self.listener.hints = self.cfg.hints

    # --- 트레이 ---
    def _make_tray(self):
        import pystray

        item = pystray.MenuItem
        send = lambda name: lambda *_: self.events.put((name,))
        return pystray.Icon("skydive-wake-ko", tray_image("loading"), APP_NAME, pystray.Menu(
            item(lambda _: self.status_text(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            item("듣기", send("toggle"), checked=lambda _: self.listener.enabled),
            item("설정", send("settings"), default=True),
            pystray.Menu.SEPARATOR,
            item("끝내기", send("quit"))))

    @property
    def state(self) -> str:
        return "session" if self.session and self.mic_state == "ready" else self.mic_state

    def status_text(self) -> str:
        return {"ready": f"대기 중: \"{self.cfg.wake_phrase}\"" if self.cfg.wake_phrase else "호출어를 정해 주세요",
                "session": "Skydive 사용 중 (음성 명령은 쉼)", "paused": "멈춤", "loading": "준비 중",
                "mic_error": "마이크를 쓸 수 없음", "model_error": "음성인식 파일 없음"}[self.state]

    def refresh(self) -> None:
        if self.icon:
            self.icon.icon = tray_image(self.state)
            self.icon.title = f"{APP_NAME} - {self.status_text()}"[:127]
            self.icon.update_menu()

    def notify(self, text: str) -> None:
        if self.icon:
            try:
                self.icon.notify(text, APP_NAME)
            except Exception:
                log.debug("알림 실패", exc_info=True)

    def beep(self, freq: int) -> None:
        if not self.cfg.sound:
            return

        def play() -> None:
            try:
                import winsound
                winsound.Beep(freq, 130)
            except (ImportError, RuntimeError):
                pass
        threading.Thread(target=play, daemon=True).start()

    # --- 들은 말 처리 ---
    def _tick(self, speaking: bool) -> None:
        if speaking:
            self.last_voice = time.monotonic()

    def on_heard(self, text: str, level: float = 1.0) -> None:
        """들린 말은 비교만 하고 버린다. 파일이나 로그에 남기지 않는다."""
        self.last_voice = now = time.monotonic()
        heard = self.memory.join(text, now)
        if self.settings:
            self.settings.on_heard(heard, quiet=level < QUIET)
            return
        if self.busy or now - self.last_action < COOLDOWN:
            return
        if self.session:
            # Skydive가 듣는 동안에는 명령을 두 번 처리하지 않게 닫는 말만 본다
            if self.cfg.stop_phrase and self._score([self.cfg.stop_phrase], heard) >= self.cfg.threshold:
                self._run(lambda: self._close("닫는 말"))
            elif not self.told_resting and self.find_command(heard):
                self.told_resting = True
                self.notify("Skydive가 열려 있는 동안에는 음성 명령을 쉽니다. Skydive를 닫으면 다시 됩니다.")
            return
        command = self.find_command(heard)
        if command:
            self.memory.clear()
            self.beep(1200)
            self._run(lambda: self._command(command))
        elif self._score(self.cfg.wake_phrases, heard) >= self.cfg.threshold:
            self.memory.clear()
            self.beep(880)
            self._run(self._open)
        elif self.cfg.commands_on and self.cfg.called and not self.told_name:
            missed = commands.pick_bare(heard[0], self.cfg.commands, self.cfg.threshold)
            if missed:
                self.told_name = True
                self.notify(f"\"{self.cfg.called} {missed.say}\"처럼 이름을 먼저 불러 주세요. "
                            "이름 없이 쓰려면 설정의 음성 명령에서 켤 수 있습니다.")

    @staticmethod
    def _score(phrases: list[str], heard: list[str]) -> float:
        return max(best_score(phrases, said) for said in heard)

    def find_command(self, heard: list[str]) -> commands.Command | None:
        cfg = self.cfg
        if cfg.commands_on:
            for said in heard:
                found = commands.pick(said, cfg.called_names, cfg.commands, cfg.threshold, cfg.wake_phrases)
                if found:
                    return found
            if cfg.commands_bare:
                return commands.pick_bare(heard[0], cfg.commands, cfg.threshold)
        return None

    def _run(self, job) -> None:
        self.busy = True

        def work() -> None:
            try:
                result = job()
            except Exception:
                log.exception("Skydive 조작 실패")
                result = ("problem", "no_window")
            self.events.put(result)
        threading.Thread(target=work, daemon=True).start()

    def _open(self) -> tuple:
        result = skydive.open_skydive(self.cfg.open_method, self.cfg.open_hotkey, self.cfg.voice_hotkey)
        log.info("Skydive 열기: %s", result)
        return ("opened",) if result == "ok" else ("problem", result)

    def _command(self, command: commands.Command) -> tuple:
        try:
            done = skydive.run_command(command.kind, command.value)
        except (OSError, ValueError):
            log.exception("명령 실행 실패")
            done = False
        return ("command", command, done)

    def _close(self, why: str) -> tuple:
        done = skydive.close_skydive()
        log.info("Skydive 닫기 (%s): %s", why, "됨" if done else "안 됨")
        return ("closed", done)

    def check_session(self) -> None:
        if self.session and not self.busy:
            if not skydive.find_window():
                log.info("Skydive 창이 사라짐 (이 프로그램이 닫지 않음)")
                self.session = False
                self.refresh()
            elif self.cfg.auto_close_seconds and self.listener.enabled and self.mic_state == "ready":
                self._check_idle()
        self.root.after(1000, self.check_session)

    def _check_idle(self) -> None:
        """말도 없고 마우스와 키보드도 멈춰 있을 때 닫는다. Skydive가 일할 때는 마우스와 키보드가 움직인다."""
        limit, quiet = self.cfg.auto_close_seconds, time.monotonic() - self.last_voice
        left = min(limit - min(quiet, skydive.idle_seconds()), max(limit, LONGEST_QUIET) - quiet)
        if left <= 0:
            self._run(lambda: self._close("말과 움직임 없음"))
        elif left > WARN_BEFORE:
            self.warned = False
        elif not self.warned:
            self.warned = True
            self.beep(660)
            self.notify(f"{WARN_BEFORE}초 뒤 Skydive를 닫습니다. 계속 쓰려면 아무 말이나 해 주세요.")

    # --- 설정 ---
    def microphones(self) -> list[str]:
        return input_devices()

    def open_settings(self) -> None:
        if self.settings:
            self.settings.win.lift()
            self.settings.win.focus_force()
        else:
            self.settings = SettingsWindow(self)

    def apply_settings(self, autostart: bool) -> bool:
        try:
            config.save(self.cfg)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"설정을 저장하지 못했습니다.\n{exc}")
            return False
        if self.can_autostart and autostart != self.autostart:
            if skydive.set_autostart(autostart):
                self.autostart = autostart
            else:
                messagebox.showwarning(APP_NAME, "자동 실행 설정을 바꾸지 못했습니다. 나머지 설정은 저장했습니다.")
        self.listener.set_device(self.cfg.microphone)
        self.listener.hints = self.cfg.hints
        self.refresh()
        return True

    # --- 실행 ---
    def handle(self, event: tuple) -> None:
        name = event[0]
        if name == "heard":
            self.on_heard(event[1], event[2])
        elif name == "mic":
            changed, self.mic_state = self.mic_state != event[1], event[1]
            if self.settings:
                self.settings.show_state(event[1])
            if changed:
                self.refresh()
                if event[1] == "mic_error":
                    self.notify("마이크를 쓸 수 없습니다. 연결되면 자동으로 다시 듣습니다.")
        elif name in ("opened", "problem"):
            self.busy, self.last_action = False, time.monotonic()
            self.last_voice = self.last_action
            self.session = name == "opened" or event[1] != "no_window"
            self.warned = False
            if name == "problem":
                self.beep(330)
                self.notify(PROBLEMS[event[1]])
            self.refresh()
        elif name == "command":
            self.busy = False       # 명령은 이어서 말할 수 있게 쉬는 시간을 두지 않는다
            if not event[2]:
                self.beep(330)
                self.notify(f"\"{event[1].say}\" 명령을 실행하지 못했습니다. 설정을 확인해 주세요.")
        elif name == "closed":
            self.busy, self.last_action = False, time.monotonic()
            self.session = not event[1]
            self.last_voice = self.last_action
            self.beep(520 if event[1] else 330)
            if not event[1]:
                self.notify("Skydive를 닫지 못했습니다. 직접 닫아 주세요.")
            self.refresh()
        elif name == "toggle":
            self.listener.set_enabled(not self.listener.enabled)
        elif name == "settings":
            self.open_settings()
        elif name == "quit":
            self.listener.stop()
            if self.icon:
                self.icon.stop()
            self.root.quit()

    def poll(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                self.handle(event)
            except Exception:
                log.exception("처리 실패: %s", event[0])
        self.root.after(50, self.poll)

    def run(self) -> None:
        if self.icon:
            self.icon.run_detached()
        self.listener.start()
        self.poll()
        self.check_session()
        if not self.cfg.wake_phrase:
            self.open_settings()
        self.root.mainloop()
