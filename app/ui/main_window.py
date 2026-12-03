"""主窗口：左侧导航 + 右侧页面栈。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import (
    APP_NAME,
    DB_PATH,
    TMP_DIR,
    backup_root,
    clean_tmp,
    ensure_dirs,
    load_config,
    save_config,
)
from ..core.backup import BackupEngine
from ..core.gamescan import pretty_name
from ..core.models import GameCandidate
from ..core.storage import Storage
from ..core.tasks import TaskRunner
from .pages import BackupPage, DevicePage, GamesPage, SavePage

NAV_ITEMS = [
    ("设备", "连接手机与权限状态"),
    ("游戏", "扫描并选择应用"),
    ("存档识别", "差分定位存档目录"),
    ("备份库", "查看与恢复备份"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        ensure_dirs()
        clean_tmp()

        self.cfg = load_config()
        self.db = Storage(DB_PATH)
        self.engine = BackupEngine(self.db, backup_root(self.cfg), TMP_DIR)
        self.cfg_tmp_dir = str(TMP_DIR)
        self.runner = TaskRunner(self)

        self.adb_path = ""
        self.device = None
        self.games_page: GamesPage | None = None
        self.save_page: SavePage | None = None
        self.backup_page: BackupPage | None = None
        self.device_page: DevicePage | None = None

        self._build()
        self._restore_geometry()

    # ---------------------------------------------------------------- 布局
    def _build(self) -> None:
        self.setWindowTitle(f"{APP_NAME}")
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(212)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 22, 16, 18)
        side_layout.setSpacing(6)

        brand = QLabel(APP_NAME)
        brand.setObjectName("BrandTitle")
        side_layout.addWidget(brand)
        sub = QLabel("单机游戏存档备份 / 跨机同步")
        sub.setObjectName("BrandSub")
        sub.setWordWrap(True)
        side_layout.addWidget(sub)
        side_layout.addSpacing(18)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: list[QPushButton] = []
        for idx, (title, _desc) in enumerate(NAV_ITEMS):
            btn = QPushButton(title)
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self.goto(i))
            side_layout.addWidget(btn)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)

        side_layout.addStretch(1)
        self.lbl_side_status = QLabel("adb 未就绪")
        self.lbl_side_status.setObjectName("BrandSub")
        self.lbl_side_status.setWordWrap(True)
        side_layout.addWidget(self.lbl_side_status)

        layout.addWidget(sidebar)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        self.device_page = DevicePage(self)
        self.games_page = GamesPage(self)
        self.save_page = SavePage(self)
        self.backup_page = BackupPage(self)
        for page in (self.device_page, self.games_page, self.save_page, self.backup_page):
            self.stack.addWidget(page)

        self.nav_buttons[0].setChecked(True)
        self.stack.setCurrentIndex(0)

    def _restore_geometry(self) -> None:
        geo = self.cfg.get("window") or {}
        width = int(geo.get("width", 1180))
        height = int(geo.get("height", 760))
        self.resize(width, height)

    # ---------------------------------------------------------------- 导航
    def goto(self, index: int) -> None:
        if 0 <= index < self.stack.count():
            self.stack.setCurrentIndex(index)
            self.nav_buttons[index].setChecked(True)
            page = self.stack.widget(index)
            if page is self.games_page and self.games_page:
                self.games_page.refresh()
            elif page is self.backup_page and self.backup_page:
                self.backup_page.refresh()

    # ---------------------------------------------------------------- 状态
    def set_device(self, device) -> None:
        self.device = device
        if device is None:
            self.lbl_side_status.setText("未连接设备")
        else:
            mode = "完整模式" if device.has_root() else "受限模式"
            self.lbl_side_status.setText(f"{device.title}\n{mode}")
        if self.games_page:
            self.games_page.refresh()

    def open_save_page(self, cand: GameCandidate) -> None:
        if self.save_page:
            self.save_page.load_game(cand)
        self.goto(2)

    def refresh_backups(self) -> None:
        if self.backup_page:
            self.backup_page.refresh()

    # ---------------------------------------------------------------- 关闭
    def closeEvent(self, event) -> None:  # noqa: N802
        self.cfg["window"] = {"width": self.width(), "height": self.height()}
        save_config(self.cfg)
        # 等后台的 adb 任务收尾，避免线程还在跑时对象被销毁
        try:
            self.runner.wait(3000)
        except Exception:
            pass
        super().closeEvent(event)
