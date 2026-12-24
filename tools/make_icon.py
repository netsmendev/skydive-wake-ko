import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from skydive_wake_ko.ui import tray_image  # noqa: E402

(root / "build").mkdir(exist_ok=True)
tray_image("ready", 256).save(root / "build" / "app.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 256)])
