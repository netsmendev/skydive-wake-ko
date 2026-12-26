from pathlib import Path

import numpy as np
import pytest

from skydive_wake_ko.__main__ import self_test
from skydive_wake_ko.engine import Recognizer, models_ready


@pytest.mark.skipif(not models_ready(), reason="tools/get_models.py를 먼저 실행")
def test_recordings(tmp_path):
    out = tmp_path / "out.txt"
    code = self_test(str(Path(__file__).parent / "audio"), str(out))
    assert code == 0, out.read_text("utf-8")


@pytest.mark.skipif(not models_ready(), reason="tools/get_models.py를 먼저 실행")
def test_unknown_letters_do_not_disable_hints():
    """모델이 모르는 글자가 하나라도 섞이면 힌트 전체가 무시되던 문제를 막는다."""
    rec = Recognizer()
    rec.set_hints(["다음 곡", "뷁쉙 하자", "다음/곡", "", "소리 꺼!"])
    assert rec._hints == "다음 곡/다음곡/소리 꺼"
    rec.set_hints([])
    assert rec._hints == "" and isinstance(rec.text(np.zeros(16000, "float32")), str)
