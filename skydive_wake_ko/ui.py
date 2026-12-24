"""설정 창과 트레이 그림."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk
from typing import TYPE_CHECKING

from . import APP_NAME, __version__
from .config import SENSITIVITY
from .match import best_score, phrase_hint, phrase_problem, usable_alias

if TYPE_CHECKING:
    from .app import App

DEFAULT_MIC = "윈도우 기본 마이크"
CLOSE_CHOICES = {"닫지 않음": 0, "30초": 30, "1분": 60, "2분": 120, "5분": 300, "10분": 600}
ENROLL_COUNT = 3


def tray_image(state: str, size: int = 64):
    """파랑: 대기 / 초록: Skydive 사용 중 / 회색: 멈춤 / 빨강: 문제"""
    from PIL import Image, ImageDraw

    color = {"ready": "#2563eb", "session": "#16a34a", "paused": "#8b8f98",
             "loading": "#d97706"}.get(state, "#dc2626")
    img = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, 248, 248), fill=color)
    d.rounded_rectangle((100, 52, 156, 144), 28, fill="white")
    d.arc((76, 84, 180, 176), 0, 180, fill="white", width=14)
    d.line((128, 174, 128, 206), fill="white", width=14)
    d.line((96, 206, 160, 206), fill="white", width=14)
    return img.resize((size, size), Image.LANCZOS)


class SettingsWindow:
    def __init__(self, app: "App") -> None:
        self.app, cfg = app, app.cfg
        self.aliases = list(cfg.wake_aliases)
        self.alias_phrase = cfg.wake_phrase
        self.enroll_left = 0

        win = self.win = tk.Toplevel(app.root)
        win.title(f"{APP_NAME} 설정")
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda _e: self.close())
        style = ttk.Style(win)
        style.configure("Hint.TLabel", foreground="#5b6170")
        style.configure("Head.TLabel", font=("맑은 고딕", 11, "bold"))
        f = ttk.Frame(win, padding=20)
        f.grid()
        f.columnconfigure(1, weight=1)
        row = iter(range(100))

        def label(text: str, r: int) -> None:
            ttk.Label(f, text=text).grid(row=r, column=0, sticky="w", pady=6, padx=(0, 14))

        def hint(var_or_text, r: int):
            kw = {"textvariable": var_or_text} if isinstance(var_or_text, tk.Variable) else {"text": var_or_text}
            w = ttk.Label(f, style="Hint.TLabel", wraplength=400, justify="left", **kw)
            w.grid(row=r, column=1, columnspan=2, sticky="w", pady=(0, 6))
            return w

        # 호출어
        r = next(row)
        label("호출어", r)
        self.phrase = tk.StringVar(win, cfg.wake_phrase)
        entry = ttk.Entry(f, textvariable=self.phrase, width=30, font=("맑은 고딕", 11))
        entry.grid(row=r, column=1, columnspan=2, sticky="ew", pady=6)
        entry.focus_set()
        self.phrase_note = tk.StringVar(win)
        hint(self.phrase_note, next(row))
        self.phrase.trace_add("write", lambda *_: self._phrase_changed())

        # 목소리 등록
        r = next(row)
        label("내 목소리 등록", r)
        self.enroll_btn = ttk.Button(f, text=f"{ENROLL_COUNT}번 말해서 등록", command=self.start_enroll)
        self.enroll_btn.grid(row=r, column=1, sticky="w", pady=6)
        self.enroll_note = tk.StringVar(win)
        hint(self.enroll_note, next(row))

        # 민감도
        r = next(row)
        label("민감도", r)
        self.sens = tk.StringVar(win, cfg.sensitivity)
        box = ttk.Frame(f)
        box.grid(row=r, column=1, columnspan=2, sticky="w", pady=6)
        for name in SENSITIVITY:
            ttk.Radiobutton(box, text=name, value=name, variable=self.sens,
                            command=self._refresh_test).pack(side="left", padx=(0, 14))
        hint("잘못 켜지면 '엄격', 불러도 안 켜지면 '느슨'으로 바꾸세요.", next(row))

        # 닫기
        r = next(row)
        label("닫는 말 (선택)", r)
        self.stop = tk.StringVar(win, cfg.stop_phrase)
        ttk.Entry(f, textvariable=self.stop, width=30).grid(row=r, column=1, columnspan=2, sticky="ew", pady=6)
        r = next(row)
        label("말이 없으면 닫기", r)
        current = next((k for k, v in CLOSE_CHOICES.items() if v == cfg.auto_close_seconds),
                       f"{cfg.auto_close_seconds}초")
        self.close_choices = {**CLOSE_CHOICES, current: cfg.auto_close_seconds}
        self.auto_close = tk.StringVar(win, current)
        ttk.Combobox(f, textvariable=self.auto_close, values=list(self.close_choices), state="readonly",
                     width=12).grid(row=r, column=1, sticky="w", pady=6)
        hint("Skydive는 듣고만 있어도 사용량이 줄어듭니다. 다만 오래 걸리는 작업 중에도 "
             "이 시간이 지나면 닫히니, 긴 작업을 시킬 때는 넉넉하게 잡으세요.", next(row))

        # 마이크
        r = next(row)
        label("마이크", r)
        mics = [DEFAULT_MIC, *app.microphones()]
        if cfg.microphone and cfg.microphone not in mics:
            mics.append(cfg.microphone)
        self.mic = tk.StringVar(win, cfg.microphone or DEFAULT_MIC)
        ttk.Combobox(f, textvariable=self.mic, values=mics, state="readonly").grid(
            row=r, column=1, columnspan=2, sticky="ew", pady=6)

        # 고급: 단축키
        r = next(row)
        label("여는 단축키", r)
        self.open_key = tk.StringVar(win, cfg.open_hotkey)
        ttk.Entry(f, textvariable=self.open_key, width=20).grid(row=r, column=1, sticky="w", pady=6)
        r = next(row)
        label("마이크 켜는 단축키", r)
        self.voice_key = tk.StringVar(win, cfg.voice_hotkey)
        ttk.Entry(f, textvariable=self.voice_key, width=20).grid(row=r, column=1, sticky="w", pady=6)
        hint("Skydive 설정에서 단축키를 바꾸셨을 때만 고치세요.", next(row))

        r = next(row)
        self.sound = tk.BooleanVar(win, cfg.sound)
        ttk.Checkbutton(f, text="켜지고 꺼질 때 소리 내기", variable=self.sound).grid(
            row=r, column=1, sticky="w", pady=(6, 0))
        r = next(row)
        self.auto = tk.BooleanVar(win, app.autostart)
        ttk.Checkbutton(f, text="윈도우 시작할 때 자동 실행", variable=self.auto,
                        state="normal" if app.can_autostart else "disabled").grid(row=r, column=1, sticky="w")
        if not app.can_autostart:
            hint("자동 실행은 설치 파일로 설치하고 관리자 권한으로 실행했을 때 쓸 수 있습니다.", next(row))

        ttk.Separator(f).grid(row=next(row), column=0, columnspan=3, sticky="ew", pady=12)
        ttk.Label(f, text="지금 말해 보세요", style="Head.TLabel").grid(row=(r := next(row)), column=0,
                                                              columnspan=3, sticky="w")
        self.last_heard = ""
        self.heard = tk.StringVar(win)
        self.result = ttk.Label(f, textvariable=self.heard, wraplength=520, justify="left")
        self.result.grid(row=next(row), column=0, columnspan=3, sticky="w", pady=(6, 2))
        ttk.Label(f, text="이 창이 열려 있는 동안에는 결과만 보여주고 Skydive를 열지 않습니다.",
                  style="Hint.TLabel").grid(row=next(row), column=0, columnspan=3, sticky="w")

        buttons = ttk.Frame(f)
        buttons.grid(row=next(row), column=0, columnspan=3, sticky="ew", pady=(16, 0))
        ttk.Label(buttons, text=f"v{__version__}", style="Hint.TLabel").pack(side="left")
        ttk.Button(buttons, text="저장", command=self.save).pack(side="right")
        ttk.Button(buttons, text="취소", command=self.close).pack(side="right", padx=8)
        win.bind("<Return>", lambda _e: self.save())

        self._phrase_changed()
        self.show_state(app.mic_state)
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_width()) // 2
        y = max(0, (win.winfo_screenheight() - win.winfo_height()) // 2 - 30)
        win.geometry(f"+{x}+{y}")
        win.lift()

    # --- 호출어, 목소리 등록 ---
    def _phrase_changed(self) -> None:
        phrase = self.phrase.get().strip()
        problem = phrase_problem(phrase)
        self.phrase_note.set(problem or phrase_hint(phrase))
        if phrase != self.alias_phrase:      # 호출어를 바꾸면 예전 목소리 등록은 버린다
            self.aliases, self.alias_phrase, self.enroll_left = [], phrase, 0
        self.enroll_btn.state(["disabled" if problem or self.enroll_left else "!disabled"])
        self._enroll_text()
        self._refresh_test()

    def _enroll_text(self, extra: str = "") -> None:
        if self.enroll_left:
            text = f"\"{self.phrase.get().strip()}\"라고 말하세요. {self.enroll_left}번 남았습니다."
        elif self.aliases:
            text = f"등록됨. 추가로 알아듣는 말: {', '.join(self.aliases)}"
        else:
            text = "이름처럼 특이한 말이 잘 안 들리면 등록해 보세요. 녹음은 저장하지 않습니다."
        self.enroll_note.set(f"{extra} {text}".strip())

    def start_enroll(self) -> None:
        self.aliases, self.enroll_left = [], ENROLL_COUNT
        self.enroll_btn.state(["disabled"])
        self._enroll_text()

    def on_heard(self, text: str) -> None:
        self.last_heard = text
        if self.enroll_left:
            phrase = self.phrase.get().strip()
            if usable_alias(phrase, text):
                clean = "".join(c for c in text if c.isalnum() or c == " ").strip()
                if clean != phrase and clean not in self.aliases:
                    self.aliases.append(clean)
                self.enroll_left -= 1
                self._enroll_text()
            else:
                self._enroll_text(f"\"{text}\"로 들려서 건너뛰었습니다.")
            if not self.enroll_left:
                self.enroll_btn.state(["!disabled"])
        self._refresh_test()

    def _refresh_test(self) -> None:
        if not hasattr(self, "heard"):
            return
        if not self.last_heard:
            return
        phrases = [p for p in [self.phrase.get().strip(), *self.aliases] if p]
        score, need = best_score(phrases, self.last_heard), SENSITIVITY[self.sens.get()]
        hit = score >= need
        self.heard.set(f"{'켜집니다' if hit else '켜지지 않습니다'}  ·  들린 말: {self.last_heard}"
                       f"  ·  비슷한 정도 {score:.0%} (기준 {need:.0%})")
        self.result.configure(foreground="#15803d" if hit else "#b45309")

    def show_state(self, state: str) -> None:
        text = {"loading": "음성인식을 준비하고 있습니다...",
                "ready": "듣고 있습니다. 호출어를 말해 보세요.",
                "paused": "듣기가 멈춰 있습니다. 트레이 메뉴에서 '듣기'를 켜 주세요.",
                "mic_error": "마이크를 쓸 수 없습니다. 윈도우 설정 > 개인 정보 > 마이크에서 "
                             "데스크톱 앱의 마이크 사용이 켜져 있는지 확인해 주세요.",
                "model_error": "음성인식 파일을 찾지 못했습니다. 프로그램을 다시 설치해 주세요."}.get(state, "")
        if state != "ready" or not self.last_heard:
            self.heard.set(text)
            self.result.configure(foreground="#b91c1c" if "error" in state else "")

    # --- 저장 ---
    def save(self) -> None:
        from .skydive import parse_hotkey

        phrase, stop = self.phrase.get().strip(), self.stop.get().strip()
        problem = phrase_problem(phrase) or (stop and phrase_problem(stop) and
                                             "닫는 말: " + phrase_problem(stop))
        if not problem and stop and best_score([stop], phrase) >= 0.77:
            problem = "호출어와 닫는 말이 너무 비슷합니다. 다르게 정해 주세요."
        try:
            if not parse_hotkey(self.open_key.get()):
                problem = problem or "여는 단축키를 적어 주세요."
            parse_hotkey(self.voice_key.get())
        except ValueError as exc:
            problem = problem or f"단축키에 {exc}"
        if problem:
            messagebox.showwarning(APP_NAME, problem, parent=self.win)
            return
        cfg = self.app.cfg
        cfg.wake_phrase, cfg.wake_aliases, cfg.stop_phrase = phrase, self.aliases, stop
        cfg.sensitivity = self.sens.get()
        cfg.auto_close_seconds = self.close_choices[self.auto_close.get()]
        cfg.microphone = "" if self.mic.get() == DEFAULT_MIC else self.mic.get()
        cfg.sound = self.sound.get()
        cfg.open_hotkey, cfg.voice_hotkey = self.open_key.get().strip(), self.voice_key.get().strip()
        if self.app.apply_settings(self.auto.get()):
            self.close()

    def close(self) -> None:
        self.app.settings = None
        self.win.destroy()
