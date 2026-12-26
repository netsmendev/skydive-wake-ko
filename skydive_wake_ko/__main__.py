from __future__ import annotations

import argparse
import logging
import logging.handlers
import sys
from pathlib import Path

if __package__ in (None, ""):  # PyInstaller로 묶었을 때
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skydive_wake_ko import APP_NAME, __version__, config, skydive


def self_test(folder: str, out: str) -> int:
    """wav 파일을 넣어 인식을 확인한다. 파일 이름의 yes_/no_ 가 정답이다."""
    import wave

    import numpy as np

    from skydive_wake_ko.engine import RATE, Recognizer
    from skydive_wake_ko.match import best_score

    rec, lines, wrong = Recognizer(), [], 0
    phrases = (Path(folder) / "phrases.txt").read_text("utf-8").splitlines()
    rec.set_hints([*phrases, *config.Config().hints])
    for path in sorted(Path(folder).glob("*.wav")):
        with wave.open(str(path)) as w:
            assert w.getframerate() == RATE and w.getnchannels() == 1
            pcm = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768
        rec.reset()
        heard = []
        silence = np.zeros(RATE, "float32")
        for part in np.array_split(np.concatenate([silence, pcm, silence]), 60):
            heard += rec.feed(part)
        heard += rec.flush()
        phrase = phrases[int(path.stem.split("_")[1])]
        score = max([best_score([phrase], h) for h in heard], default=0.0)
        ok = (score >= config.Config().threshold) == path.stem.startswith("yes")
        wrong += not ok
        lines.append(f"{'OK  ' if ok else 'FAIL'} {path.name} [{phrase}] {score:.2f} {heard}")
    lines.append(f"{len(lines)} files, {wrong} wrong")
    text = "\n".join(lines)
    Path(out).write_text(text, "utf-8") if out else print(text)
    return 1 if wrong or len(lines) < 2 else 0


def main() -> int:
    p = argparse.ArgumentParser(prog="skydive-wake-ko")
    p.add_argument("--elevated", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--no-admin", action="store_true", help="관리자 권한을 요청하지 않고 실행")
    p.add_argument("--self-test", metavar="폴더", help=argparse.SUPPRESS)
    p.add_argument("--out", default="", help=argparse.SUPPRESS)
    p.add_argument("--version", action="version", version=__version__)
    args = p.parse_args()
    if args.self_test:
        return self_test(args.self_test, args.out)

    handler = logging.handlers.RotatingFileHandler(
        config.config_dir() / "app.log", maxBytes=300_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if sys.platform != "win32":
        print("이 프로그램은 윈도우에서만 실행됩니다.")
        return 1

    if not (args.elevated or args.no_admin or skydive.is_admin()) and skydive.relaunch_as_admin():
        return 0

    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    mutex = k32.CreateMutexW(None, False, "Local\\SkydiveWakeKo")
    if ctypes.get_last_error() == 183:  # 이미 실행 중
        ctypes.windll.user32.MessageBoxW(None, "이미 실행 중입니다. 작업 표시줄 오른쪽의 마이크 그림을 찾아보세요.",
                                         APP_NAME, 0x40)
        return 0
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except OSError:
        pass

    from skydive_wake_ko.app import App

    App().run()
    del mutex
    return 0


if __name__ == "__main__":
    sys.exit(main())
