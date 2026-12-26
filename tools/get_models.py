"""음성인식 모델을 받아 models 폴더에 넣는다 (약 330MB를 받아 필요한 87MB만 남김)."""

import hashlib
import struct
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
NAME = "sherpa-onnx-zipformer-korean-2024-06-24"
FILES = {
    "encoder.int8.onnx": ("encoder-epoch-99-avg-1.int8.onnx",
        "8b196d723421a0513c98ec25da2c43420c029e817f5e4a90b29ff80291c0af2b"),
    "decoder.onnx": ("decoder-epoch-99-avg-1.onnx",
        "b486221625f4680659c21eaf0505c50e64a897583af4f9ca6f87dea762a33885"),
    "joiner.int8.onnx": ("joiner-epoch-99-avg-1.int8.onnx",
        "eb654db1ea2cc9d63474855f65958b6059084692a9f2eb4f3812aceb1e416a20"),
    "tokens.txt": ("tokens.txt",
        "016bdf0965029263b7ad01b742366ee542ef0bef38261510e8176ff6f2e9e668"),
    "bpe.vocab": ("bpe.model",
        "4dbdff57db7b1e00e8feba8637dec4d2606221f614ce44336c04fd20b07f4c0f"),
    "silero_vad.onnx": ("",
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"),
}
OUT = Path(__file__).resolve().parent.parent / "models"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def bpe_vocab(model: bytes) -> bytes:
    """SentencePiece 모델에서 조각과 점수만 뽑는다. 음성인식에 힌트를 줄 때 필요하다."""
    def varint(data: bytes, i: int) -> tuple[int, int]:
        value = shift = 0
        while True:
            value |= (data[i] & 0x7F) << shift
            shift, i = shift + 7, i + 1
            if data[i - 1] < 0x80:
                return value, i

    def items(data: bytes):
        i = 0
        while i < len(data):
            tag, i = varint(data, i)
            kind = tag & 7
            if kind == 2:
                size, i = varint(data, i)
                yield tag >> 3, data[i:i + size]
                i += size
            elif kind == 5:
                yield tag >> 3, data[i:i + 4]
                i += 4
            elif kind == 1:
                i += 8
            else:
                _, i = varint(data, i)

    lines = []
    for field, piece in items(model):
        if field == 1:
            parts = dict(items(piece))
            score = struct.unpack("<f", parts.get(2, bytes(4)))[0]
            lines.append(f"{parts[1].decode('utf-8')}\t{score}\n")
    return "".join(lines).encode("utf-8")


def main() -> int:
    OUT.mkdir(exist_ok=True)
    if all((OUT / n).is_file() and sha(OUT / n) == digest for n, (_, digest) in FILES.items()):
        print("모델이 이미 있습니다.")
        return 0
    urllib.request.urlretrieve(BASE + "silero_vad.onnx", OUT / "silero_vad.onnx")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "model.tar.bz2"
        print("모델을 받는 중...")
        urllib.request.urlretrieve(BASE + NAME + ".tar.bz2", archive)
        with tarfile.open(archive) as tar:
            for name, (source, _) in FILES.items():
                if source:
                    with tar.extractfile(f"{NAME}/{source}") as src:
                        data = src.read()
                    (OUT / name).write_bytes(bpe_vocab(data) if name == "bpe.vocab" else data)
    bad = [n for n, (_, digest) in FILES.items() if sha(OUT / n) != digest]
    for n in bad:
        (OUT / n).unlink()
        print(f"파일이 예상과 다릅니다: {n}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
