"""游戏页：扫描手机上的第三方应用，打分并排序，供用户勾选。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..widgets import badge, card, h1, muted, set_badge_kind, tiny
from ...core.gamescan import scan
from ...core.models import GameCandidate
from ...core.snapshot import human_size, human_time

HEADERS = ["选择", "应用", "包名", "引擎", "外部数据 / 存档", "最近活动", "可信度"]


class GamesPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.candidates: list[GameCandidate] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(14)

        head = QHBoxLayout()
        head.addWidget(h1("游戏"))
        head.addStretch(1)
        self.btn_scan = QPushButton("扫描手机应用")
        self.btn_scan.setObjectName("Primary")
        self.btn_scan.clicked.connect(self.scan)
        head.addWidget(self.btn_scan)
        outer.addLayout(head)
        outer.addWidget(
            muted(
                "Android 没有统一的「这是游戏」标记，这里用外部数据目录、引擎特征、"
                "包名和活跃度综合打分。排序只是建议，你可以手动选择任意应用。"
            )
        )

        bar = QHBoxLayout()
        self.edit_search = QLineEdit()
        self.edit_search.setPlaceholderText("搜索应用名或包名…")
        self.edit_search.textChanged.connect(self._apply_filter)
        bar.addWidget(self.edit_search, 1)
        self.chk_game_like = QCheckBox("只看疑似游戏")
        self.chk_game_like.setChecked(bool(self.main.cfg.get("only_game_like", False)))
        self.chk_game_like.toggled.connect(self._remember_filter)
        bar.addWidget(self.chk_game_like)
        self.btn_manual = QPushButton("手动指定包名")
        self.btn_manual.setObjectName("Ghost")
        self.btn_manual.clicked.connect(self._manual_add)
        bar.addWidget(self.btn_manual)
        outer.addLayout(bar)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 52)
        header.setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 150)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.doubleClicked.connect(lambda _idx: self._go_save())
        outer.addWidget(self.table, 1)

        foot = QHBoxLayout()
        self.lbl_status = muted("尚未扫描")
        foot.addWidget(self.lbl_status)
        foot.addStretch(1)
        self.btn_go = QPushButton("下一步：识别存档")
        self.btn_go.setObjectName("Primary")
        self.btn_go.setEnabled(False)
        self.btn_go.clicked.connect(self._go_save)
        foot.addWidget(self.btn_go)
        outer.addLayout(foot)

    # ---------------------------------------------------------------- 扫描
    def refresh(self) -> None:
        if self.main.device is None:
            self.lbl_status.setText("请先在「设备」页连接手机")
            self.btn_scan.setEnabled(False)
        else:
            self.btn_scan.setEnabled(True)
            self.lbl_status.setText("已连接设备，点击右上角开始扫描")

    def scan(self) -> None:
        device = self.main.device
        if device is None:
            QMessageBox.warning(self, "未连接设备", "请先在「设备」页连接手机。")
            return
        self.btn_scan.setEnabled(False)
        self.btn_scan.setText("扫描中…")
        only = self.chk_game_like.isChecked()
        self.main.runner.run(
            lambda progress: scan(device, progress, only_game_like=False),
            on_progress=self._on_progress,
            on_done=lambda result: self._on_done(result, only),
            on_error=self._on_error,
        )

    def _on_progress(self, pct: int, text: str) -> None:
        self.lbl_status.setText(f"{text}　{pct}%")

    def _on_done(self, candidates: list[GameCandidate], only: bool) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_scan.setText("重新扫描")
        aliases = self.main.db.list_game_aliases()
        for cand in candidates:
            alias = aliases.get(cand.package, "")
            if alias:
                cand.display_name = alias
        self.candidates = candidates
        self._fill_table()
        self._apply_filter()
        game_like = sum(1 for c in candidates if c.likely_game)
        self.lbl_status.setText(
            f"共 {len(candidates)} 个第三方应用，其中疑似游戏 {game_like} 个"
        )

    def _on_error(self, message: str) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_scan.setText("扫描手机应用")
        self.lbl_status.setText("扫描失败")
        QMessageBox.critical(self, "扫描失败", message)

    def _fill_table(self) -> None:
        self.table.setRowCount(len(self.candidates))
        for row, cand in enumerate(self.candidates):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            check.setCheckState(Qt.Unchecked)
            self.table.setItem(row, 0, check)

            name_item = QTableWidgetItem(cand.title)
            name_item.setData(Qt.UserRole, cand.package)
            self.table.setItem(row, 1, name_item)

            self.table.setItem(row, 2, QTableWidgetItem(cand.package))

            engine_item = QTableWidgetItem("/".join(cand.engines) or "—")
            self.table.setItem(row, 3, engine_item)

            if cand.has_external:
                ext_text = human_size(cand.external_size_kb * 1024)
                if cand.capability:
                    ext_text = f"{ext_text} · {cand.capability}"
            else:
                ext_text = "无"
            ext_item = QTableWidgetItem(ext_text)
            ext_item.setToolTip("；".join(cand.reasons) or "—")
            if not cand.has_external:
                ext_color = "#8A93A6"
            elif cand.capability in ("仅运行数据", "外部目录为空"):
                ext_color = "#FFBE4D"
            elif cand.capability == "有存档特征":
                ext_color = "#52E0A6"
            else:
                ext_color = "#C6CDDD"
            ext_item.setForeground(QColor(ext_color))
            self.table.setItem(row, 4, ext_item)

            self.table.setItem(
                row, 5, QTableWidgetItem(human_time(cand.external_mtime))
            )

            conf_item = QTableWidgetItem(cand.confidence)
            colors = {"高": "#52E0A6", "中": "#FFBE4D", "低": "#8A93A6"}
            conf_item.setForeground(QColor(colors.get(cand.confidence, "#7A8296")))
            self.table.setItem(row, 6, conf_item)

    # ---------------------------------------------------------------- 过滤
    def _remember_filter(self, checked: bool) -> None:
        """把筛选开关记到配置里，下次打开保持用户的选择。"""
        self.main.cfg["only_game_like"] = bool(checked)
        self._apply_filter()

    def _apply_filter(self) -> None:
        keyword = self.edit_search.text().strip().lower()
        only = self.chk_game_like.isChecked()
        visible = 0
        for row, cand in enumerate(self.candidates):
            show = True
            if keyword and keyword not in cand.package.lower() and keyword not in cand.title.lower():
                show = False
            if only and not cand.likely_game:
                show = False
            self.table.setRowHidden(row, not show)
            if show:
                visible += 1
        if self.candidates:
            self.lbl_status.setText(f"显示 {visible} / {len(self.candidates)} 个应用")

    # ---------------------------------------------------------------- 交互
    def _on_selection(self) -> None:
        self.btn_go.setEnabled(self.current_candidate() is not None)

    def current_candidate(self) -> GameCandidate | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.candidates):
            return None
        if self.table.isRowHidden(row):
            return None
        return self.candidates[row]

    def _go_save(self) -> None:
        cand = self.current_candidate()
        if cand is None:
            return
        self.main.open_save_page(cand)

    def _manual_add(self) -> None:
        text, ok = QInputDialog.getText(
            self, "手动指定包名", "输入应用包名，例如 com.example.game："
        )
        if not ok:
            return
        package = (text or "").strip()
        if not package:
            return
        if self.main.device is None:
            QMessageBox.warning(self, "未连接设备", "请先在「设备」页连接手机。")
            return
        ext = f"/sdcard/Android/data/{package}"
        exists = self.main.device.path_exists(ext)
        cand = GameCandidate(
            package=package,
            display_name=package,
            has_external=exists,
            external_path=ext,
            external_mtime=self.main.device.mtime(ext) if exists else 0,
            reasons=["手动指定"],
        )
        self.main.open_save_page(cand)
