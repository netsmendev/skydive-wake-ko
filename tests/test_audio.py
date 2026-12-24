from pathlib import Path

import pytest

from skydive_wake_ko.__main__ import self_test
from skydive_wake_ko.engine import models_ready


@pytest.mark.skipif(not models_ready(), reason="tools/get_models.py를 먼저 실행")
def test_recordings(tmp_path):
    out = tmp_path / "out.txt"
    code = self_test(str(Path(__file__).parent / "audio"), str(out))
    assert code == 0, out.read_text("utf-8")
