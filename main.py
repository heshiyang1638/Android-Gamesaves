"""Android 存档管家 —— 程序入口。"""

from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    from PySide6.QtWidgets import QApplication  # noqa: E402
except ImportError:  # pragma: no cover
    sys.stderr.write(
        "缺少依赖 PySide6。\n"
        f"当前解释器：{sys.executable}\n"
        "请先安装依赖：\n"
        "    pip install -r requirements.txt\n"
    )
    raise SystemExit(1)

from app.config import APP_NAME  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.theme import STYLE  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
