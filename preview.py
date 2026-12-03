"""界面截图工具（开发用）。

会用真实设备渲染界面但不弹窗显示，输出到 docs/screenshots。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.adb import AdbClient  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import STYLE  # noqa: E402


def pump(app: QApplication, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.05)


def wait_for(app: QApplication, predicate, timeout: float = 60.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    adb = BASE / "tools" / "adb" / "platform-tools" / "adb.exe"
    client = AdbClient(adb)
    print("ADB:", client.version().splitlines()[0])
    print("DEVICES:", client.devices())

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1180, 760)
    window.show()
    pump(app, 0.8)

    out = BASE / "docs" / "screenshots"
    out.mkdir(parents=True, exist_ok=True)

    def shot(name: str) -> None:
        app.processEvents()
        window.grab().save(str(out / f"{name}.png"))
        print("SHOT", name)

    # 设备页：等异步探测和设备信息加载完成
    window.goto(0)
    pump(app, 4.0)
    shot("device")

    # 游戏页：真机扫描一次，等结果出来
    window.goto(1)
    if window.device is not None:
        window.games_page.scan()
        ok = wait_for(app, lambda: len(window.games_page.candidates) > 0, timeout=90)
        print("SCAN_READY:", ok, len(window.games_page.candidates))
        pump(app, 0.6)
    shot("games")

    # 存档识别页：选中第一个候选游戏
    if window.games_page.candidates:
        window.open_save_page(window.games_page.candidates[0])
        pump(app, 0.6)
    window.goto(2)
    pump(app, 0.4)
    shot("save")

    window.goto(3)
    pump(app, 0.4)
    shot("backup")

    window.runner.wait(8000)
    app.processEvents()
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
