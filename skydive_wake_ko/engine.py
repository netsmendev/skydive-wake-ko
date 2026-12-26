"""마이크 소리 -> 말소리 구간(VAD) -> 한국어 글자. 모두 PC 안에서만 처리한다."""

from __future__ import annotations

import logging
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)
RATE = 16000
MODEL_FILES = ["encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt", "bpe.vocab",
               "silero_vad.onnx"]
QUIET = 0.05        # 말소리의 가장 큰 값이 이보다 작으면 마이크 소리가 작은 것으로 본다


def model_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "models"


def models_ready() -> bool:
    return all((model_dir() / f).is_file() for f in MODEL_FILES)


class Recognizer:
    """소리를 넣으면 한 마디가 끝날 때마다 글자를 돌려준다."""

    def __init__(self) -> None:
        import sherpa_onnx as so

        d = model_dir()
        self._asr = so.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.onnx"),
            joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"), num_threads=2,
            decoding_method="modified_beam_search", max_active_paths=4,
            modeling_unit="bpe", bpe_vocab=str(d / "bpe.vocab"), hotwords_score=4.0)
        pieces = (line.split("\t")[0] for line in (d / "bpe.vocab").read_text("utf-8").splitlines())
        self._letters = {p for p in pieces if len(p) == 1}
        self._hints = ""
        self.level = 0.0        # 마지막 말소리의 크기(0~1)
        cfg = so.VadModelConfig()
        cfg.silero_vad.model = str(d / "silero_vad.onnx")
        cfg.silero_vad.threshold = 0.5
        cfg.silero_vad.min_silence_duration = 0.35
        cfg.silero_vad.min_speech_duration = 0.25
        cfg.silero_vad.max_speech_duration = 8.0
        cfg.sample_rate = RATE
        self._vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=30)
        self._window = cfg.silero_vad.window_size
        self.reset()

    def set_hints(self, phrases: list[str]) -> None:
        """자주 나올 말을 알려주면 비슷한 소리 가운데 그 말을 먼저 고른다.

        모델이 모르는 글자가 하나라도 섞이면 힌트 전체가 무시되므로, 그런 말은 뺀다.
        """
        known = (" ".join("".join(c for c in p if c.isalnum() or c == " ").split()) for p in phrases)
        self._hints = "/".join(dict.fromkeys(
            p for p in known if p and all(c in self._letters for c in p.replace(" ", ""))))

    def text(self, samples: np.ndarray) -> str:
        self.level = float(np.abs(samples).max()) if len(samples) else 0.0
        if self.level > 1e-4:       # 작은 목소리는 키워서 듣는다
            samples = samples * min(20.0, 0.5 / self.level)
        pad = np.zeros(int(RATE * 0.3), dtype=np.float32)
        stream = self._asr.create_stream(hotwords=self._hints) if self._hints else self._asr.create_stream()
        stream.accept_waveform(RATE, np.concatenate([pad, samples, pad]))
        self._asr.decode_stream(stream)
        return stream.result.text.strip()

    @property
    def speaking(self) -> bool:
        return self._vad.is_speech_detected()

    def feed(self, samples: np.ndarray) -> list[str]:
        self._rest = np.concatenate([self._rest, samples])
        while len(self._rest) >= self._window:
            block, self._rest = self._rest[: self._window], self._rest[self._window:]
            self._vad.accept_waveform(block)
            self._past = np.concatenate([self._past, block])[-RATE * 12:]
            self._total += len(block)
        return self._drain()

    def flush(self) -> list[str]:
        self._vad.flush()
        return self._drain()

    def reset(self) -> None:
        self._vad.reset()
        self._rest = np.zeros(0, dtype=np.float32)
        self._past = np.zeros(0, dtype=np.float32)  # 최근 12초. 첫 음절이 잘리지 않게 앞부분을 되살린다
        self._total = 0

    def _with_lead_in(self, start: int, samples: np.ndarray) -> np.ndarray:
        """말이 시작됐다고 판단한 곳보다 0.4초 앞부터 돌려준다."""
        begin = self._total - len(self._past)
        lead = self._past[max(0, start - int(RATE * 0.4) - begin): max(0, start - begin)]
        return np.concatenate([lead, samples])

    def _drain(self) -> list[str]:
        out = []
        while not self._vad.empty():
            part = self._vad.front
            heard = self.text(self._with_lead_in(part.start, np.asarray(part.samples, dtype=np.float32)))
            self._vad.pop()
            if heard:
                out.append(heard)
        return out


def input_devices() -> list[str]:
    """윈도우 기본 방식(MME)의 마이크 이름. 같은 장치가 여러 번 나오지 않게 한다."""
    import sounddevice as sd

    try:
        api = sd.default.hostapi
        names = [d["name"] for d in sd.query_devices()
                 if d["max_input_channels"] > 0 and d["hostapi"] == api]
    except Exception:
        log.exception("마이크 목록을 읽지 못함")
        return []
    return list(dict.fromkeys(names))


class Listener(threading.Thread):
    """마이크를 계속 듣고 들린 말을 on_text로 넘긴다. 연결이 끊기면 다시 연결한다."""

    def __init__(self, on_text: Callable[[str, float], None], on_state: Callable[[str], None],
                 on_tick: Callable[[bool], None]) -> None:
        super().__init__(daemon=True, name="listener")
        self.on_text, self.on_state, self.on_tick = on_text, on_state, on_tick
        self.device = ""
        self.hints: list[str] = []
        self._quit = threading.Event()
        self._reopen = threading.Event()
        self._on = threading.Event()
        self._on.set()

    def set_device(self, name: str) -> None:
        if name != self.device:
            self.device = name
            self._reopen.set()

    def set_enabled(self, on: bool) -> None:
        self._on.set() if on else self._on.clear()

    @property
    def enabled(self) -> bool:
        return self._on.is_set()

    def stop(self) -> None:
        self._quit.set()
        self._on.set()

    def run(self) -> None:
        import sounddevice as sd

        self.on_state("loading")
        try:
            rec = Recognizer()
        except Exception:
            log.exception("음성인식 모델을 열지 못함")
            self.on_state("model_error")
            return
        hints: list[str] | None = None
        last_error = ""
        while not self._quit.is_set():
            if not self._on.is_set():
                self.on_state("paused")     # 멈춤: 마이크를 완전히 닫는다
                self._on.wait()
                continue
            self._reopen.clear()
            chunks: queue.Queue[np.ndarray] = queue.Queue(maxsize=200)

            def callback(data, _frames, _time, _status) -> None:
                try:
                    chunks.put_nowait(data[:, 0].copy())
                except queue.Full:
                    pass

            try:
                with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=1600,
                                    device=self.device or None, callback=callback):
                    rec.reset()
                    self.on_state("ready")
                    if last_error:
                        log.info("마이크가 다시 연결됨")
                        last_error = ""
                    while not (self._quit.is_set() or self._reopen.is_set() or not self._on.is_set()):
                        if hints is not self.hints:
                            hints = self.hints
                            rec.set_hints(hints)
                        for heard in rec.feed(chunks.get(timeout=3)):
                            self.on_text(heard, rec.level)
                        self.on_tick(rec.speaking)
            except Exception as exc:  # 마이크 없음, 뽑힘, 권한 꺼짐, 소리 끊김
                if repr(exc) != last_error:     # 같은 오류로 기록이 가득 차지 않게
                    last_error = repr(exc)
                    log.warning("마이크 오류: %s", last_error)
                self.on_state("mic_error")
                # 장치를 새로 꽂아도 알아보도록 목록을 다시 읽는다
                try:
                    sd._terminate()
                    sd._initialize()
                except Exception:
                    log.debug("오디오 다시 시작 실패", exc_info=True)
                time.sleep(2)
