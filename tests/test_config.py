from skydive_wake_ko import config


def test_round_trip(tmp_path):
    path = tmp_path / "c.json"
    cfg = config.Config(wake_phrase="코비야 일하자", wake_aliases=["코비아 일하자"], auto_close_seconds=60)
    config.save(cfg, path)
    assert config.load(path) == cfg


def test_broken_or_wrong_values_fall_back(tmp_path):
    path = tmp_path / "c.json"
    assert config.load(path) == config.Config()
    path.write_text("{고장", "utf-8")
    assert config.load(path) == config.Config()
    path.write_text('{"wake_phrase": 3, "sound": "yes", "auto_close_seconds": -5, "sensitivity": "x"}', "utf-8")
    cfg = config.load(path)
    assert (cfg.wake_phrase, cfg.sound, cfg.auto_close_seconds, cfg.sensitivity) == ("", True, 0, "보통")
