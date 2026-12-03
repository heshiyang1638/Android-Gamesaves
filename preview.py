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
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app.adb import AdbClient  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import STYLE  # noqa: E402


def mask_serial(serial: str) -> str:
    """保留首尾，中间打码：TOSGH6QW6L7PEMNJ -> TOSG********NJ"""
    if len(serial) <= 6:
        return "*" * len(serial)
    return serial[:4] + "*" * (len(serial) - 6) + serial[-2:]


def mask_widgets(page, replacements) -> None:
    """把页面里所有控件文本中的敏感串替换掉（截图用）。"""
    def scrub(text: str) -> str:
        for old, new in replacements:
            if old and old in text:
                text = text.replace(old, new)
        return text

    for lbl in page.findChildren(QLabel):
        text = lbl.text()
        cleaned = scrub(text)
        if cleaned != text:
            lbl.setText(cleaned)

    lst = getattr(page, "list", None)
    if lst is not None:
        for i in range(lst.count()):
            item = lst.item(i)
            text = item.text()
            cleaned = scrub(text)
            if cleaned != text:
                item.setText(cleaned)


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

    # 隐私处理：序列号与 adb 绝对路径在截图里打码
    replacements = []
    if window.device is not None:
        serial = window.device.serial
        replacements.append((serial, mask_serial(serial)))
    replacements.append((getattr(window, "adb_path", "") or "", r"tools\adb\platform-tools\adb.exe"))
    mask_widgets(window.device_page, replacements)
    pump(app, 0.3)
    shot("device")

    # 游戏页：真机扫描一次，等结果出来
    window.goto(1)
    if window.device is not None:
        window.games_page.scan()
        ok = wait_for(app, lambda: len(window.games_page.candidates) > 0, timeout=90)
        print("SCAN_READY:", ok, len(window.games_page.candidates))
        pump(app, 0.6)
    # 只展示疑似游戏，避免把整机安装的应用清单拍进截图
    window.games_page.chk_game_like.setChecked(True)
    pump(app, 0.4)
    shot("games")
    window.games_page.chk_game_like.setChecked(False)
    pump(app, 0.2)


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
