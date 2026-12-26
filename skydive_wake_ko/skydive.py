"""Skydive 창 열기, 마이크 켜기, 닫기 (윈도우 전용).

ChatGPT 앱의 파일이나 통신은 건드리지 않는다. 사람이 하듯 앱을 열고, 키를 누르고, 창을 닫을 뿐이다.
창 구성과 Ctrl+D 동작은 hang-glider(MIT, https://github.com/GonzaSalomon/hang-glider)를 참고했다.
"""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import time
from ctypes import wintypes

log = logging.getLogger(__name__)
PROCESS = "skydive.exe"
KNOWN_APP_ID = r"OpenAI.Codex_2p2nqsd0c76g0!Skydive"
_NO_WINDOW = 0x08000000

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "space": 0x20, "esc": 0x1B,
      "enter": 0x0D, "tab": 0x09, **{f"f{i}": 0x6F + i for i in range(1, 25)},
      "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
      "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
      "printscreen": 0x2C, "hangul": 0x15, "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE,
      "volume_up": 0xAF, "volume_down": 0xAE, "volume_mute": 0xAD, "play_pause": 0xB3,
      "next_track": 0xB0, "prev_track": 0xB1,
      **{c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}}
_EXTENDED = {VK[k] for k in ("win", "delete", "insert", "home", "end", "pageup", "pagedown", "left", "up",
                             "right", "down", "printscreen", "volume_up", "volume_down", "volume_mute",
                             "play_pause", "next_track", "prev_track")}


def split_repeat(text: str) -> tuple[str, int]:
    """'volume_up*5' -> ('volume_up', 5)"""
    keys, _, times = text.partition("*")
    if not times:
        return keys, 1
    if not times.strip().isdigit() or not 1 <= int(times) <= 20:
        raise ValueError("반복 횟수는 1~20으로 적어 주세요")
    return keys, int(times)


def parse_hotkey(text: str) -> list[int]:
    """'ctrl+shift+space' -> 가상 키 코드. 모르는 키가 있으면 ValueError."""
    names = [n.strip().lower() for n in split_repeat(text)[0].split("+") if n.strip()]
    unknown = [n for n in names if n not in VK]
    if unknown:
        raise ValueError(f"알 수 없는 키: {', '.join(unknown)}")
    return [VK[n] for n in names]


if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    ULONG_PTR = ctypes.c_size_t

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _MOUSEINPUT(ctypes.Structure):  # INPUT 구조체 크기를 맞추기 위해 필요
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _UNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    class _LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LASTINPUTINFO)]
    kernel32.GetTickCount.restype = wintypes.DWORD
    _ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [_ENUMPROC, wintypes.LPARAM]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    user32.SendInput.restype = wintypes.UINT
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    shell32.ShellExecuteW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                      wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int]
    shell32.ShellExecuteW.restype = ctypes.c_void_p


def _process_name(hwnd: int) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        return os.path.basename(buf.value).lower() if ok else ""
    finally:
        kernel32.CloseHandle(handle)


def find_window() -> int | None:
    """화면에 보이는 Skydive 입력 막대를 찾는다."""
    if sys.platform != "win32":
        return None
    found: list[tuple[int, int]] = []

    @_ENUMPROC
    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width, height = rect.right - rect.left, rect.bottom - rect.top
        if rect.left <= -10000 or width <= 100 or height <= 20 or _process_name(hwnd) != PROCESS:
            return True
        title, cls = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        user32.GetClassNameW(hwnd, cls, 256)
        score = 4 * (title.value.strip().lower() == "skydive") + ("overlay" not in cls.value.lower())
        found.append((score, hwnd))
        return True

    user32.EnumWindows(visit, 0)
    return max(found)[1] if found else None


def _foreground_is_skydive() -> bool:
    hwnd = user32.GetForegroundWindow()
    return bool(hwnd) and _process_name(hwnd) == PROCESS


def _focus(hwnd: int) -> bool:
    if _foreground_is_skydive():
        return True
    user32.SetForegroundWindow(hwnd)
    if _foreground_is_skydive():
        return True
    # 다른 창이 앞에 있으면 윈도우가 막는 경우가 있어, 그 창의 입력에 잠시 붙어서 다시 시도한다
    me = kernel32.GetCurrentThreadId()
    front = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    attached = bool(front and front != me and user32.AttachThreadInput(me, front, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(me, front, False)
    time.sleep(0.1)
    return _foreground_is_skydive()


def _send(item: "_INPUT") -> bool:
    return user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(_INPUT)) == 1


def _key(code: int, up: bool) -> bool:
    flags = (2 if up else 0) | (1 if code in _EXTENDED else 0)
    return _send(_INPUT(type=1, u=_UNION(ki=_KEYBDINPUT(code, 0, flags, 0, 0))))


def press(hotkey: str) -> bool:
    codes, times = parse_hotkey(hotkey), split_repeat(hotkey)[1]
    if not codes:
        return False
    ok = True
    for _ in range(times):
        down: list[int] = []
        try:
            for code in codes:
                ok = _key(code, up=False) and ok
                down.append(code)
                time.sleep(0.02)
        finally:
            for code in reversed(down):     # 키가 눌린 채 남지 않게 꼭 뗀다
                ok = _key(code, up=True) and ok
                time.sleep(0.02)
    return ok


def mouse(action: str) -> bool:
    """지금 마우스가 있는 자리에서 누르거나 굴린다."""
    def event(flags: int, data: int = 0) -> bool:
        return _send(_INPUT(type=0, u=_UNION(mi=_MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0))))

    if action in ("up", "down"):
        return all([event(0x0800, 120 if action == "up" else -120) for _ in range(5)])
    down, up = (0x0008, 0x0010) if action == "right" else (0x0002, 0x0004)
    return all([event(f) for f in (down, up) * (2 if action == "double" else 1)])


def is_url(target: str) -> bool:
    return target.lower().startswith(("https://", "http://"))


def open_target(target: str) -> bool:
    """프로그램, 파일, 주소를 연다. 탐색기를 거쳐 관리자 권한이 넘어가지 않게 한다."""
    if not is_url(target):
        target = os.path.normpath(os.path.expandvars(target.strip().strip('"')))
        if not os.path.exists(target):
            return False
    subprocess.Popen(["explorer.exe", target])
    return True


def run_command(kind: str, value: str) -> bool:
    if sys.platform != "win32":
        return False
    if kind == "keys":
        return press(value)
    if kind == "mouse":
        return mouse(value)
    if kind == "open":
        return open_target(value)
    return bool(user32.LockWorkStation())   # Win+L은 프로그램이 대신 누를 수 없다


_app_id: str | None = None


def app_id() -> str:
    """시작 메뉴에 등록된 Skydive의 이름표. 앱이 바뀌어도 찾을 수 있게 먼저 물어본다."""
    global _app_id
    if _app_id is None:
        _app_id = KNOWN_APP_ID
        try:
            out = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-StartApps | Where-Object Name -eq 'Skydive' | Select-Object -First 1).AppID"],
                capture_output=True, text=True, timeout=15, creationflags=_NO_WINDOW).stdout.strip()
            if out.endswith("!Skydive"):
                _app_id = out
        except (OSError, subprocess.SubprocessError):
            log.debug("Skydive 앱 이름표를 찾지 못해 기본값을 씀", exc_info=True)
    return _app_id


def _launch(open_method: str, hotkey: str) -> None:
    test_target = os.environ.get("SKYDIVE_WAKE_TEST_TARGET")  # 자동 시험에서만 쓴다
    if test_target:
        subprocess.Popen(test_target)
    elif open_method == "hotkey":
        press(hotkey)
    else:
        # 탐색기를 거쳐야 이 프로그램의 관리자 권한이 Skydive로 넘어가지 않는다
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id()])


def _wait_window(seconds: float) -> int | None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        hwnd = find_window()
        if hwnd:
            return hwnd
        time.sleep(0.1)
    return None


def open_skydive(open_method: str, hotkey: str, voice_hotkey: str) -> str:
    """열고 마이크를 켠다. 결과: 'ok' | 'no_window' | 'no_focus' | 'no_admin'"""
    if sys.platform != "win32":
        return "no_window"
    hwnd = find_window()
    if not hwnd:
        _launch(open_method, hotkey)
        hwnd = _wait_window(5)
        if not hwnd and open_method != "hotkey" and not os.environ.get("SKYDIVE_WAKE_TEST_TARGET"):
            press(hotkey)
            hwnd = _wait_window(4)
        if not hwnd:
            return "no_window"
        time.sleep(1.0)  # 창이 뜬 직후에는 키를 받지 못한다
    if not voice_hotkey.strip():
        return "ok"
    if not is_admin() and not os.environ.get("SKYDIVE_WAKE_TEST_TARGET"):
        return "no_admin"
    # Skydive가 맨 앞일 때만 누른다. 다른 프로그램에 Ctrl+D가 들어가면 안 된다.
    if not _focus(hwnd):
        return "no_focus"
    return "ok" if press(voice_hotkey) else "no_admin"


def idle_seconds() -> float:
    """마우스나 키보드가 마지막으로 움직인 뒤 지난 시간. Skydive가 대신 움직인 것도 포함된다."""
    if sys.platform != "win32":
        return float("inf")
    info = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(info)):
        return float("inf")
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def close_skydive() -> bool:
    """창 닫기를 부탁한다. 강제로 끝내지는 않는다."""
    hwnd = find_window()
    if not hwnd:
        return True
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    end = time.monotonic() + 3
    while time.monotonic() < end:
        if not find_window():
            return True
        time.sleep(0.1)
    return False


# --- 관리자 권한, 자동 실행 -------------------------------------------------

def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(shell32.IsUserAnAdmin())
    except OSError:
        return False


def _command() -> tuple[str, str]:
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    return exe, "-m skydive_wake_ko"


def relaunch_as_admin() -> bool:
    """윈도우 확인 창을 띄워 관리자 권한으로 다시 실행한다. 거절하면 False."""
    exe, args = _command()
    result = shell32.ShellExecuteW(None, "runas", exe, (args + " --elevated").strip(), os.getcwd(), 1)
    return (result or 0) > 32


TASK = "SkydiveWakeKo"


def installed_safely() -> bool:
    """Program Files처럼 관리자만 바꿀 수 있는 곳에 설치됐는지 본다.

    아무나 고칠 수 있는 폴더의 파일을 관리자 권한 자동 실행에 등록하면, 다른 프로그램이
    그 파일을 바꿔치기해 권한을 얻을 수 있다. 그래서 그런 경우에는 등록하지 않는다.
    """
    exe = os.path.normcase(os.path.realpath(sys.executable))
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    return getattr(sys, "frozen", False) and any(
        r and exe.startswith(os.path.normcase(os.path.realpath(r)) + os.sep) for r in roots)


def autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    return subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True,
                          creationflags=_NO_WINDOW).returncode == 0


def set_autostart(on: bool) -> bool:
    """로그인할 때 확인 창 없이 시작하도록 작업 스케줄러에 등록한다. 관리자 권한이 필요하다."""
    if sys.platform != "win32":
        return False
    if on:
        if not installed_safely():
            return False
        exe, args = _command()
        cmd = ["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "ONLOGON", "/RL", "HIGHEST",
               "/RU", os.environ.get("USERDOMAIN", ".") + "\\" + os.environ["USERNAME"], "/IT",
               "/TR", f'"{exe}" {args} --elevated'.replace("  ", " ")]
    else:
        cmd = ["schtasks", "/Delete", "/F", "/TN", TASK]
    done = subprocess.run(cmd, capture_output=True, creationflags=_NO_WINDOW)
    if done.returncode:
        log.warning("자동 실행 설정 실패: %r", done.stderr)
    return done.returncode == 0
