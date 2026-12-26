"""설정 창과 트레이 그림."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from dataclasses import replace
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from . import APP_NAME, __version__, commands
from .commands import KINDS, MOUSE, Command
from .config import SENSITIVITY
from .match import best_score, jamo, phrase_hint, phrase_problem, similarity, usable_alias

if TYPE_CHECKING:
    from .app import App

DEFAULT_MIC = "윈도우 기본 마이크"
CLOSE_CHOICES = {"닫지 않음": 0, "30초": 30, "1분": 60, "2분": 120, "5분": 300, "10분": 600, "30분": 1800}
ENROLL_COUNT = 3


def scaled(widget: tk.Misc, size: int) -> int:
    """화면 배율(100%, 150% 등)에 맞춘 픽셀 수"""
    return round(size * widget.winfo_fpixels("1i") / 96)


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
        line = tkfont.nametofont("TkDefaultFont", win).metrics("linespace")
        style.configure("Treeview", rowheight=line + 6)     # 화면 배율이 커도 글자가 잘리지 않게
        style.configure("Head.TLabel", font=("맑은 고딕", 11, "bold"))
        outer = ttk.Frame(win, padding=14)
        outer.grid()
        tabs = self.tabs = ttk.Notebook(outer)
        tabs.grid(row=0, column=0, sticky="nsew")
        f = ttk.Frame(tabs, padding=16)
        f.columnconfigure(1, weight=1)
        tabs.add(f, text="  Skydive 호출  ")
        command_tab = ttk.Frame(tabs, padding=16)
        tabs.add(command_tab, text="  음성 명령  ")
        row = iter(range(100))

        def label(text: str, r: int) -> None:
            ttk.Label(f, text=text).grid(row=r, column=0, sticky="w", pady=6, padx=(0, 14))

        def hint(var_or_text, r: int):
            kw = {"textvariable": var_or_text} if isinstance(var_or_text, tk.Variable) else {"text": var_or_text}
            w = ttk.Label(f, style="Hint.TLabel", wraplength=scaled(win, 400), justify="left", **kw)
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
        label("쓰지 않으면 닫기", r)
        current = next((k for k, v in CLOSE_CHOICES.items() if v == cfg.auto_close_seconds),
                       f"{cfg.auto_close_seconds}초")
        self.close_choices = {**CLOSE_CHOICES, current: cfg.auto_close_seconds}
        self.auto_close = tk.StringVar(win, current)
        ttk.Combobox(f, textvariable=self.auto_close, values=list(self.close_choices), state="readonly",
                     width=12).grid(row=r, column=1, sticky="w", pady=6)
        hint("Skydive는 듣고만 있어도 사용량이 줄어듭니다. 말이 없고 마우스와 키보드도 "
             "이 시간만큼 멈춰 있으면 먼저 알린 뒤 닫습니다.", next(row))

        # 마이크
        r = next(row)
        label("마이크", r)
        mics = [DEFAULT_MIC, *app.microphones()]
        if cfg.microphone and cfg.microphone not in mics:
            mics.append(cfg.microphone)
        self.mic = tk.StringVar(win, cfg.microphone or DEFAULT_MIC)
        ttk.Combobox(f, textvariable=self.mic, values=mics, state="readonly").grid(
            row=r, column=1, columnspan=2, sticky="ew", pady=6)

        # 자주 바꾸지 않는 것은 따로 둔다. 화면 배율이 큰 노트북에서도 저장 버튼이 보여야 한다
        f = ttk.Frame(tabs, padding=16)
        f.columnconfigure(1, weight=1)
        tabs.add(f, text="  기타  ")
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

        self.commands = CommandTab(self, command_tab)

        test = ttk.Frame(outer, padding=(4, 12, 4, 0))
        test.grid(row=1, column=0, sticky="ew")
        ttk.Label(test, text="지금 말해 보세요", style="Head.TLabel").pack(anchor="w")
        self.last_heard: list[str] = []
        self.quiet = False
        self.heard = tk.StringVar(win)
        self.result = ttk.Label(test, textvariable=self.heard, wraplength=scaled(win, 540), justify="left")
        self.result.pack(anchor="w", pady=(6, 2))
        ttk.Label(test, text="이 창이 열려 있는 동안에는 결과만 보여주고 실제로 실행하지 않습니다.",
                  style="Hint.TLabel").pack(anchor="w")

        buttons = ttk.Frame(outer, padding=(4, 14, 4, 0))
        buttons.grid(row=2, column=0, sticky="ew")
        ttk.Label(buttons, text=f"v{__version__}", style="Hint.TLabel").pack(side="left")
        ttk.Button(buttons, text="저장", command=self.save).pack(side="right")
        ttk.Button(buttons, text="취소", command=self.close).pack(side="right", padx=8)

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
        if jamo(phrase) == jamo(self.alias_phrase):     # 띄어쓰기만 바꿨으면 목소리 등록을 그대로 쓴다
            self.commands.follow(self.alias_phrase, self.aliases, phrase, self.aliases)
            self.alias_phrase = phrase
        else:                                           # 다른 호출어면 예전 목소리 등록은 버린다
            self.commands.follow(self.alias_phrase, self.aliases, phrase, [])
            self.aliases, self.alias_phrase, self.enroll_left = [], phrase, 0
        self.enroll_btn.state(["disabled" if problem or self.enroll_left else "!disabled"])
        self._enroll_text()
        self._refresh_test()
        self.update_hints()

    def update_hints(self) -> None:
        """저장하기 전이라도 지금 적은 말로 시험해 볼 수 있게 한다."""
        tab = self.commands
        self.app.listener.hints = [p for p in [self.phrase.get().strip(), self.stop.get().strip(),
                                               tab.name.get().strip(), *(c.say for c in tab.items)] if p]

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

    def on_heard(self, heard: list[str], quiet: bool = False) -> None:
        """heard: 들린 말 그대로와, 바로 앞말까지 이어 붙인 것"""
        self.last_heard, self.quiet = heard, quiet
        if self.commands.learning:
            self.commands.on_heard(heard[0])
            return
        if self.enroll_left:
            phrase = self.phrase.get().strip()
            text = next((h for h in heard if usable_alias(phrase, h)), None)
            if text:
                clean = " ".join("".join(c for c in text if c.isalnum() or c == " ").split())
                if clean != phrase and clean not in self.aliases:
                    self.aliases.append(clean)
                self.enroll_left -= 1
                self.app.memory.clear()
                self._enroll_text()
            else:
                self._enroll_text(f"\"{heard[0]}\"로 들려서 건너뛰었습니다.")
            if not self.enroll_left:
                self.enroll_btn.state(["!disabled"])
                self.commands.follow(phrase, [], phrase, self.aliases)
        self._refresh_test()

    def _refresh_test(self) -> None:
        if not hasattr(self, "heard") or not self.last_heard:
            return
        need = SENSITIVITY[self.sens.get()]
        phrases = [p for p in [self.phrase.get().strip(), *self.aliases] if p]
        found = self.commands.find(self.last_heard, phrases, need)
        score, said = max((best_score(phrases, h), h) for h in self.last_heard)
        if found:
            command, said = found
            text, hit = f"명령 실행: {command.say} ({command.describe()})  ·  들린 말: {said}", True
        else:
            hit = score >= need
            if hit:
                text = f"Skydive가 켜집니다  ·  들린 말: {said}"
            else:
                text = f"반응하지 않습니다  ·  들린 말: {self.last_heard[0]}\n{self._why_not(phrases, score, need)}"
        if self.quiet:
            text += "\n목소리가 작게 들어옵니다. 마이크에 가까이 말하거나 윈도우에서 마이크 볼륨을 올려 주세요."
        self.heard.set(text)
        self.result.configure(foreground="#15803d" if hit else "#b45309")

    def _why_not(self, phrases: list[str], score: float, need: float) -> str:
        """왜 반응하지 않았는지 알려준다."""
        tab, said = self.commands, self.last_heard[0]
        missed = commands.pick_bare(said, tab.items, need)
        called = tab.names(phrases)
        if missed and not tab.on.get():
            return "음성 명령이 꺼져 있습니다. 음성 명령 탭에서 켜 주세요."
        if missed and called:
            return f"이름을 먼저 불러 주세요: \"{called[0]} {missed.say}\""
        if tab.on.get() and called and max(similarity(n, h) for n in called for h in self.last_heard) >= 0.8 > score:
            return "이름은 들었지만 맞는 명령이 없습니다. 음성 명령 탭의 목록을 확인해 주세요."
        return f"호출어와 비슷한 정도 {score:.0%} (기준 {need:.0%})"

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
        tab = 0
        problem = phrase_problem(phrase) or (stop and phrase_problem(stop) and
                                             "닫는 말: " + phrase_problem(stop))
        if not problem and stop and best_score([stop], phrase) >= 0.77:
            problem = "호출어와 닫는 말이 너무 비슷합니다. 다르게 정해 주세요."
        if not problem:
            problem, tab = self.commands.problem(phrase, stop), 1
        if not problem:
            tab = 2
            try:
                if not parse_hotkey(self.open_key.get()):
                    problem = "여는 단축키를 적어 주세요."
                parse_hotkey(self.voice_key.get())
            except ValueError as exc:
                problem = f"단축키를 확인해 주세요. {exc}"
        if problem:
            self.tabs.select(tab)
            messagebox.showwarning(APP_NAME, problem, parent=self.win)
            return
        cfg = self.app.cfg
        cfg.commands_on, cfg.commands_bare = self.commands.on.get(), self.commands.bare.get()
        cfg.command_name, cfg.commands = self.commands.saved_name(phrase), self.commands.items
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
        self.app.listener.hints = self.app.cfg.hints
        self.win.destroy()


class CommandTab:
    """이름 + 명령 목록"""

    def __init__(self, owner: SettingsWindow, f: ttk.Frame) -> None:
        self.owner, cfg = owner, owner.app.cfg
        self.items = [replace(c, heard=list(c.heard)) for c in cfg.commands]
        self.learning: Command | None = None        # 목소리를 등록하고 있는 명령
        self.learn_left = 0
        f.columnconfigure(1, weight=1)
        f.rowconfigure(4, weight=1)

        self.on = tk.BooleanVar(f, cfg.commands_on)
        ttk.Checkbutton(f, text="음성 명령 사용", variable=self.on, command=owner._refresh_test).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        ttk.Label(f, text="부르는 이름").grid(row=1, column=0, sticky="w", padx=(0, 14), pady=6)
        self.name = tk.StringVar(f, cfg.called)
        ttk.Entry(f, textvariable=self.name, width=20, font=("맑은 고딕", 11)).grid(row=1, column=1, sticky="w")
        self.example = tk.StringVar(f)
        ttk.Label(f, textvariable=self.example, style="Hint.TLabel", wraplength=scaled(f, 500), justify="left").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(2, 6))
        self.bare = tk.BooleanVar(f, cfg.commands_bare)
        ttk.Checkbutton(f, text="이름 없이 말해도 실행 (다른 사람 말이나 TV 소리에도 움직일 수 있습니다)",
                        variable=self.bare, command=self._name_changed).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(0, 10))

        box = ttk.Frame(f)
        box.grid(row=4, column=0, columnspan=3, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(box, columns=("say", "do"), show="headings", height=8, selectmode="browse")
        self.tree.heading("say", text="말", anchor="w")
        self.tree.heading("do", text="하는 일", anchor="w")
        self.tree.column("say", width=scaled(f, 210))
        self.tree.column("do", width=scaled(f, 290))
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar = ttk.Scrollbar(box, command=self.tree.yview)
        bar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.bind("<Double-1>", lambda _e: self.edit())
        self.tree.bind("<Delete>", lambda _e: self.remove())

        row = ttk.Frame(f)
        row.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        for text, job in (("추가", self.add), ("고치기", self.edit), ("지우기", self.remove)):
            ttk.Button(row, text=text, command=job, width=8).pack(side="left", padx=(0, 6))
        self.learn_btn = ttk.Button(row, text="내 목소리 등록", command=self.learn)
        self.learn_btn.pack(side="left")
        ttk.Button(row, text="기본값으로", command=self.reset).pack(side="right")
        self.fill()
        self.name.trace_add("write", lambda *_: self._name_changed())
        self._name_changed()

    def _name_changed(self) -> None:
        name = self.name.get().strip() or "이름"
        how = (f"\"저장해\" 또는 \"{name} 저장해\"라고 말하세요." if self.bare.get()
               else f"\"{name} 저장해\"처럼 이름을 먼저 부르세요.")
        self.example.set(how + " 지금 맨 앞에 있는 창에서 실행됩니다. Skydive가 열려 있는 동안에는 쉽니다.")
        self.owner._refresh_test()
        if hasattr(self.owner, "commands"):
            self.owner.update_hints()

    def follow(self, old: str, old_aliases: list[str], new: str, new_aliases: list[str]) -> None:
        """이름을 따로 정하지 않았으면 호출어에서 짐작한 이름을 따라간다."""
        if self.name.get().strip() in ("", commands.guess_name(old, old_aliases)):
            self.name.set(commands.guess_name(new, new_aliases))

    def fill(self, select: int | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        for i, c in enumerate(self.items):
            self.tree.insert("", "end", iid=str(i), values=(c.say + ("  (내 목소리)" if c.heard else ""), c.describe()))
        if select is not None and self.items:
            iid = str(max(0, min(select, len(self.items) - 1)))
            self.tree.selection_set(iid)
            self.tree.see(iid)

    def _selected(self) -> int | None:
        chosen = self.tree.selection()
        return int(chosen[0]) if chosen else None

    def learn(self) -> None:
        """고른 명령을 세 번 듣고, 들린 모양을 함께 기억한다."""
        if self.learning:
            self.stop_learning("등록을 그만두었습니다.")
            return
        i = self._selected()
        if i is None:
            messagebox.showinfo(APP_NAME, "목록에서 명령을 먼저 골라 주세요.", parent=self.owner.win)
            return
        self.learning, self.learn_left = self.items[i], ENROLL_COUNT
        self.learning.heard.clear()
        self.learn_btn.configure(text="그만두기")
        self._learn_text()

    def _learn_text(self, extra: str = "") -> None:
        self.owner.heard.set(f"{extra} \"{self.learning.say}\"라고 말하세요. {self.learn_left}번 남았습니다.".strip())
        self.owner.result.configure(foreground="#1d4ed8")

    def on_heard(self, text: str) -> None:
        problem = commands.learn(self.learning, text, self.names([self.owner.phrase.get().strip()]), self.items)
        self.owner.app.memory.clear()
        if problem:
            self._learn_text(problem)
            return
        self.learn_left -= 1
        if self.learn_left:
            self._learn_text(f"들린 말: {text}")
        else:
            extra = ", ".join(self.learning.heard)
            self.stop_learning(f"\"{self.learning.say}\" 등록이 끝났습니다. "
                               + (f"이렇게 들려도 알아듣습니다: {extra}" if extra else "지금도 정확히 들립니다."))

    def stop_learning(self, text: str) -> None:
        index = next((i for i, c in enumerate(self.items) if c is self.learning), None)
        self.learning = None
        self.learn_btn.configure(text="내 목소리 등록")
        self.fill(index)
        self.owner.heard.set(text)
        self.owner.result.configure(foreground="#15803d")

    def add(self) -> None:
        CommandDialog(self, None)

    def edit(self) -> None:
        if not self.learning and (i := self._selected()) is not None:
            CommandDialog(self, i)

    def remove(self) -> None:
        if not self.learning and (i := self._selected()) is not None:
            del self.items[i]
            self.fill(i)

    def reset(self) -> None:
        if not self.learning and messagebox.askyesno(APP_NAME, "직접 추가하거나 고친 명령이 사라집니다. 기본 명령으로 되돌릴까요?",
                               parent=self.owner.win):
            self.items = commands.defaults()
            self.fill()

    def names(self, phrases: list[str]) -> list[str]:
        name = self.name.get().strip()
        return commands.names(name, phrases[0] if phrases else "", phrases[1:]) if name else []

    def find(self, heard: list[str], phrases: list[str], need: float) -> tuple[Command, str] | None:
        if self.on.get():
            for said in heard:
                found = commands.pick(said, self.names(phrases), self.items, need, phrases)
                if found:
                    return found, said
            found = commands.pick_bare(heard[0], self.items, need) if self.bare.get() else None
            if found:
                return found, heard[0]
        return None

    def saved_name(self, phrase: str) -> str:
        """짐작한 이름 그대로면 비워 둔다. 나중에 호출어를 바꾸면 이름도 따라 바뀐다."""
        name = self.name.get().strip()
        return "" if name == commands.guess_name(phrase, self.owner.aliases) else name

    def problem(self, phrase: str, stop: str) -> str | None:
        if not self.on.get():
            return None
        name = self.name.get().strip()
        if commands.say_problem(name, []):
            return "명령 앞에 부를 이름을 한글 두 글자 이상으로 적어 주세요. (예: 코비야)"
        if "".join(name.split()) == "".join(phrase.split()):
            return "부르는 이름이 호출어와 똑같으면 명령을 구별할 수 없습니다. 이름만 적어 주세요. (예: 코비야)"
        for other in filter(None, (phrase, stop)):
            for c in self.items:
                full = f"{name} {c.say}"
                if min(similarity(full, other), similarity(other, full)) >= 0.85:
                    return f"\"{full}\"가 \"{other}\"와 너무 비슷합니다. 둘 중 하나를 바꿔 주세요."
        return None


class CommandDialog:
    """명령 하나를 추가하거나 고치는 창"""

    KEY_NAMES = {"Prior": "pageup", "Next": "pagedown", "Return": "enter", "Escape": "esc", "BackSpace": "backspace",
                 "Print": "printscreen", "plus": "plus", "equal": "plus", "minus": "minus", "comma": "comma",
                 "period": "period"}

    def __init__(self, tab: CommandTab, index: int | None) -> None:
        self.tab, self.index = tab, index
        now = tab.items[index] if index is not None else Command("", "keys", "")
        win = self.win = tk.Toplevel(tab.owner.win)
        win.title("명령 고치기" if index is not None else "명령 추가")
        win.transient(tab.owner.win)
        win.resizable(False, False)
        f = ttk.Frame(win, padding=18)
        f.grid()
        ttk.Label(f, text="말").grid(row=0, column=0, sticky="w", padx=(0, 14), pady=6)
        self.say = tk.StringVar(win, now.say)
        entry = ttk.Entry(f, textvariable=self.say, width=34)
        entry.grid(row=0, column=1, columnspan=2, sticky="ew")
        ttk.Label(f, text="하는 일").grid(row=1, column=0, sticky="w", pady=6)
        self.kind = tk.StringVar(win, KINDS[now.kind])
        kinds = ttk.Combobox(f, textvariable=self.kind, values=list(KINDS.values()), state="readonly")
        kinds.grid(row=1, column=1, columnspan=2, sticky="ew")
        kinds.bind("<<ComboboxSelected>>", lambda _e: self._kind_changed())
        self.values = {"keys": tk.StringVar(win), "open": tk.StringVar(win),
                       "mouse": tk.StringVar(win, MOUSE["click"])}
        if now.kind == "mouse":
            self.values["mouse"].set(MOUSE.get(now.value, MOUSE["click"]))
        elif now.kind in self.values:
            self.values[now.kind].set(now.value)
        self.area = ttk.Frame(f)
        self.area.grid(row=2, column=1, columnspan=2, sticky="ew", pady=6)
        self.note = ttk.Label(f, style="Hint.TLabel", wraplength=scaled(win, 330), justify="left")
        self.note.grid(row=3, column=1, columnspan=2, sticky="w")
        row = ttk.Frame(f)
        row.grid(row=4, column=0, columnspan=3, sticky="e", pady=(14, 0))
        ttk.Button(row, text="취소", command=win.destroy).pack(side="left", padx=8)
        ttk.Button(row, text="확인", command=self.accept).pack(side="left")
        self._kind_changed()
        entry.focus_set()
        win.update_idletasks()
        parent = tab.owner.win
        win.geometry(f"+{parent.winfo_rootx() + 60}+{parent.winfo_rooty() + 90}")
        win.grab_set()

    def _code(self) -> str:
        return next(k for k, v in KINDS.items() if v == self.kind.get())

    def _kind_changed(self) -> None:
        for w in self.area.winfo_children():
            w.destroy()
        code = self._code()
        notes = {
            "keys": "예: ctrl+shift+t, alt+f4, f5, win+d. 여러 번 누르려면 volume_up*5처럼 적습니다. "
                    "윈도우 키가 들어간 단축키는 직접 적어 주세요.",
            "open": "프로그램이나 파일을 고르거나 https://로 시작하는 주소를 적습니다.",
            "mouse": "지금 마우스가 있는 자리에서 실행합니다.",
            "lock": "윈도우 잠금 화면으로 갑니다."}
        self.note.configure(text=notes[code])
        if code == "mouse":
            ttk.Combobox(self.area, textvariable=self.values["mouse"], values=list(MOUSE.values()),
                         state="readonly").pack(side="left")
        elif code in ("keys", "open"):
            ttk.Entry(self.area, textvariable=self.values[code], width=24).pack(side="left", padx=(0, 6))
            if code == "keys":
                self.catch = ttk.Button(self.area, text="키 눌러서 입력", command=self._catch_keys)
                self.catch.pack(side="left")
            else:
                ttk.Button(self.area, text="찾아보기", command=self._browse).pack(side="left")

    def _browse(self) -> None:
        path = filedialog.askopenfilename(parent=self.win, title="열 프로그램이나 파일")
        if path:
            self.values["open"].set(path)

    def _catch_keys(self) -> None:
        self.catch.configure(text="지금 누르세요")
        self.catch.focus_set()
        self.catch.bind("<KeyPress>", self._caught)

    def _caught(self, event) -> str:
        from .skydive import VK

        key = self.KEY_NAMES.get(event.keysym, event.keysym.lower())
        if event.keysym.split("_")[0] in ("Control", "Shift", "Alt", "Win", "Super"):
            return "break"
        if len(key) != 1 or key not in VK:      # 한글 입력 상태여도 눌린 자리로 알아낸다
            key = next((n for n, code in VK.items() if code == event.keycode), key)
        if key in VK:
            mods = [n for n, bit in (("ctrl", 0x4), ("alt", 0x20000), ("shift", 0x1)) if event.state & bit]
            self.values["keys"].set("+".join([*mods, key]))
        else:
            self.note.configure(text="알아보지 못한 키입니다. 한/영 키로 영어로 바꾼 뒤 다시 누르거나 직접 적어 주세요.")
        self.catch.unbind("<KeyPress>")
        self.catch.configure(text="키 눌러서 입력")
        return "break"

    def accept(self) -> None:
        import os

        from .skydive import is_url, parse_hotkey

        say, kind = " ".join(self.say.get().split()), self._code()
        others = [c.say for i, c in enumerate(self.tab.items) if i != self.index]
        problem, value = commands.say_problem(say, others), ""
        if kind == "keys":
            value = self.values["keys"].get().strip().lower().replace(" ", "")
            try:
                if not parse_hotkey(value):
                    problem = problem or "누를 단축키를 적어 주세요."
            except ValueError as exc:
                problem = problem or f"단축키를 확인해 주세요. {exc}"
            if value.replace(" ", "") == "win+l":
                problem = problem or "화면 잠금은 '하는 일'에서 '화면 잠그기'를 골라 주세요."
        elif kind == "mouse":
            value = next(k for k, v in MOUSE.items() if v == self.values["mouse"].get())
        elif kind == "open":
            value = self.values["open"].get().strip().strip('"')
            if not (is_url(value) or os.path.exists(os.path.expandvars(value or "?"))):
                problem = problem or "프로그램이나 파일을 찾지 못했습니다. 위치를 확인해 주세요."
        if problem:
            messagebox.showwarning(APP_NAME, problem, parent=self.win)
            return
        command = Command(say, kind, value)
        if self.index is not None and self.tab.items[self.index].say == say:
            command.heard = self.tab.items[self.index].heard
        if self.index is None:
            self.tab.items.append(command)
            self.tab.fill(len(self.tab.items) - 1)
        else:
            self.tab.items[self.index] = command
            self.tab.fill(self.index)
        self.tab.owner.update_hints()
        self.win.destroy()
