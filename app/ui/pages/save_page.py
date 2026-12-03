"""存档页：差分扫描定位存档目录，并就地创建备份。"""

from __future__ import annotations

import dataclasses
import time
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..widgets import badge, card, h1, h2, muted, set_badge_kind, tiny
from ...adb import AdbError
from ...core.detect import heuristic_roots
from ...core.models import GameCandidate, SavePath, Snapshot
from ...core.snapshot import (
    cleanup,
    diff_snapshots,
    human_size,
    infer_roots,
    merge_roots,
    take_snapshot,
)

HEADERS = ["选择", "存档路径", "来源", "置信度", "命中"]


class SavePage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.game: GameCandidate | None = None
        self.baseline: Snapshot | None = None
        self.second: Snapshot | None = None
        self.paths: list[SavePath] = []
        self._build()

    # ---------------------------------------------------------------- 界面
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(14)

        self.lbl_title = h1("存档识别")
        outer.addWidget(self.lbl_title)
        self.lbl_sub = muted("先在「游戏」页选择一个应用")
        outer.addWidget(self.lbl_sub)

        steps = card()
        steps_layout = QVBoxLayout(steps)
        steps_layout.setContentsMargins(20, 18, 20, 18)
        steps_layout.setSpacing(12)

        row1 = QHBoxLayout()
        self.btn_step1 = QPushButton("① 记录基线快照")
        self.btn_step1.clicked.connect(self.step1)
        row1.addWidget(self.btn_step1)
        row1.addWidget(
            muted("拍下当前状态作为对照。目录较大时会自动改用元信息模式。"), 1
        )
        steps_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("②"))
        hint = muted(
            "现在拿起手机，打开这个游戏，进游戏里存一次档（最好换一个明确的存档位），"
            "然后完全退出游戏再回来。"
        )
        hint.setWordWrap(True)
        row2.addWidget(hint, 1)
        steps_layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.btn_step2 = QPushButton("③ 比对并定位存档")
        self.btn_step2.clicked.connect(self.step2)
        self.btn_step2.setEnabled(False)
        row3.addWidget(self.btn_step2)
        row3.addWidget(muted("两次快照之间发生变化的文件，就是存档。"), 1)
        steps_layout.addLayout(row3)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        steps_layout.addWidget(self.progress)
        outer.addWidget(steps)

        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 52)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemChanged.connect(self._sync_backup_button)
        outer.addWidget(self.table, 1)

        foot = QHBoxLayout()
        self.btn_manual = QPushButton("手动添加路径")
        self.btn_manual.setObjectName("Ghost")
        self.btn_manual.clicked.connect(self._manual_add)
        foot.addWidget(self.btn_manual)
        self.btn_clear = QPushButton("清空结果")
        self.btn_clear.setObjectName("Ghost")
        self.btn_clear.clicked.connect(self._clear_results)
        foot.addWidget(self.btn_clear)
        foot.addStretch(1)
        self.btn_backup = QPushButton("保存路径并立即备份")
        self.btn_backup.setObjectName("Primary")
        self.btn_backup.setEnabled(False)
        self.btn_backup.clicked.connect(self.save_and_backup)
        foot.addWidget(self.btn_backup)
        outer.addLayout(foot)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFixedHeight(110)
        self.log.setPlaceholderText("操作日志")
        outer.addWidget(self.log)

    # ---------------------------------------------------------------- 载入游戏
    def load_game(self, cand: GameCandidate) -> None:
        self._drop_snapshots()
        self.game = cand
        self.paths = []
        self.table.setRowCount(0)
        self.progress.setValue(0)
        self.log.clear()

        self.lbl_title.setText(f"存档识别 · {cand.title}")
        self.lbl_sub.setText(cand.package)
        self.btn_step1.setEnabled(True)
        self.btn_step2.setEnabled(False)
        self.btn_backup.setEnabled(False)

        if not cand.has_external:
            self._log(
                "该应用没有 /sdcard/Android/data 目录，存档大概率只存在于内部存储，"
                "免 root 无法读取。可尝试换一个游戏，或在已 root 的设备上操作。"
            )
        elif cand.capability in ("仅运行数据", "外部目录为空"):
            self._log(
                f"扫描结果显示：{cand.capability}。"
                "该游戏很可能把存档写在内部存储（/data/data），免 root 拿不到。"
            )
            self._log("仍可以拍基线做差分验证，但两次快照大概率不会有变化。")

    def _drop_snapshots(self) -> None:
        for snap in (self.baseline, self.second):
            if snap is not None:
                cleanup(snap)
        self.baseline = None
        self.second = None

    # ---------------------------------------------------------------- 步骤
    def step1(self) -> None:
        if not self.game or self.main.device is None:
            QMessageBox.warning(self, "缺少条件", "请先在「设备」页连接手机并选择游戏。")
            return
        device = self.main.device
        root = self.game.external_path
        if not device.path_exists(root):
            QMessageBox.warning(
                self,
                "目录不存在",
                f"设备上不存在目录：\n{root}\n\n该游戏的存档可能存放在内部存储，需要 root 才能读取。",
            )
            return

        self._set_busy(True)
        max_bytes = int(self.main.cfg.get("max_pull_mb", 500)) * 1024 * 1024
        work = Path(self.main.cfg_tmp_dir)

        self.main.runner.run(
            lambda progress: take_snapshot(
                device, root, work, max_bytes, progress, label="基线快照"
            ),
            on_progress=self._on_progress,
            on_done=self._on_baseline,
            on_error=self._on_error,
        )

    def _on_baseline(self, snap: Snapshot) -> None:
        self.baseline = snap
        self._set_busy(False)
        self.btn_step2.setEnabled(True)
        self._log(
            f"基线完成：{snap.file_count} 个文件，{human_size(snap.total_size)}，"
            f"模式={'完整' if snap.method == 'full' else '元信息'}"
        )
        self._log("请现在去手机上打开游戏并保存一次存档，然后回来点「③ 比对并定位存档」。")
        self._show_heuristic(snap)

    def _show_heuristic(self, snap: Snapshot) -> None:
        candidates = heuristic_roots(snap)
        if not candidates:
            self._log("启发式扫描没有发现明显存档特征，建议直接用差分法定位。")
            return
        rows = [
            (directory, "启发式", "低", "／".join(reasons) if reasons else "特征匹配")
            for directory, _score, reasons in candidates
        ]
        self._log(f"启发式预判出 {len(rows)} 个可疑目录，先列在下方，差分完成后会校准。")
        self._render_rows(rows, checked=False)

    def step2(self) -> None:
        if not self.baseline or self.main.device is None:
            return
        device = self.main.device
        root = self.game.external_path if self.game else self.baseline.root
        max_bytes = int(self.main.cfg.get("max_pull_mb", 500)) * 1024 * 1024
        work = Path(self.main.cfg_tmp_dir)

        self._set_busy(True)
        self.main.runner.run(
            lambda progress: take_snapshot(
                device, root, work, max_bytes, progress, label="二次快照"
            ),
            on_progress=self._on_progress,
            on_done=self._on_second,
            on_error=self._on_error,
        )

    def _on_second(self, snap: Snapshot) -> None:
        self.second = snap
        self._set_busy(False)
        diff = diff_snapshots(self.baseline, snap)
        self._log(
            f"二次快照完成，比对结果：新增 {len(diff.added)} / 修改 {len(diff.modified)} / "
            f"删除 {len(diff.deleted)}"
        )

        if diff.is_empty:
            self._log(
                "两次快照之间没有任何文件变化。可能是：游戏把存档写在了内部存储，"
                "或者你还没有真正存档，或者目录不是这一处。"
            )
            QMessageBox.information(
                self,
                "没有检测到变化",
                "两次快照完全一致。\n\n请确认：\n"
                "1. 游戏里确实执行了保存；\n"
                "2. 保存后已退出游戏（部分游戏退出时才写盘）；\n"
                "3. 存档不在内部存储（内部存储需要 root）。",
            )
            return

        changed = diff.changed
        diff_roots = infer_roots(changed)
        heur: list[tuple[str, int]] = []
        if self.baseline:
            heur = [(d, score) for d, score, _reasons in heuristic_roots(self.baseline)]
        merged = merge_roots(diff_roots, heur)

        rows = []
        for directory, count, source in merged:
            confidence = "高" if source == "diff" else "低"
            detail = f"{count} 个变动文件" if source == "diff" else "特征匹配"
            rows.append((directory, "差分" if source == "diff" else "启发式", confidence, detail))
        self._render_rows(rows, checked=True)

        if diff_roots:
            self._log(
                "差分定位成功，已勾选最可能的目录。请确认后点右下角「保存路径并立即备份」。"
            )
        else:
            self._log("差分结果为空，请看下方启发式候选并手动确认。")

    # ---------------------------------------------------------------- 结果表
    def _render_rows(self, rows: list[tuple[str, str, str, str]], checked: bool) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.paths = []
        root = self.baseline.root if self.baseline else (
            self.game.external_path if self.game else ""
        )
        for directory, source, confidence, detail in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)

            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            check.setCheckState(Qt.Checked if checked else Qt.Unchecked)
            self.table.setItem(row, 0, check)

            display = directory if directory not in (".", "") else "（根目录）"
            self.table.setItem(row, 1, QTableWidgetItem(display))
            self.table.setItem(row, 2, QTableWidgetItem(source))
            self.table.setItem(row, 3, QTableWidgetItem(confidence))
            self.table.setItem(row, 4, QTableWidgetItem(detail))

            self.paths.append(
                SavePath(
                    remote=self._join(root, directory),
                    label=display,
                    kind="dir",
                    requires_root=False,
                    source="diff" if source == "差分" else "heuristic",
                    confidence=confidence,
                )
            )
        self.table.blockSignals(False)
        self._sync_backup_button()

    def _has_checked(self) -> bool:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.Checked:
                return True
        return False

    def _sync_backup_button(self, *_args) -> None:
        if not self.paths:
            self.btn_backup.setEnabled(False)
            return
        self.btn_backup.setEnabled(self._has_checked())

    @staticmethod
    def _join(root: str, relative: str) -> str:
        if relative in ("", "."):
            return root.rstrip("/")
        return root.rstrip("/") + "/" + relative.strip("/")

    def _manual_add(self) -> None:
        if not self.game:
            QMessageBox.warning(self, "未选择游戏", "请先在「游戏」页选择一个应用。")
            return
        default = self.game.external_path
        text, ok = QInputDialog.getText(
            self, "手动添加存档路径", "设备上的绝对路径（目录）：", text=default
        )
        if not ok:
            return
        remote = (text or "").strip().rstrip("/")
        if not remote:
            return
        row = self.table.rowCount()
        self.table.insertRow(row)
        check = QTableWidgetItem()
        check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        check.setCheckState(Qt.Checked)
        self.table.setItem(row, 0, check)
        self.table.setItem(row, 1, QTableWidgetItem(remote))
        self.table.setItem(row, 2, QTableWidgetItem("手动"))
        self.table.setItem(row, 3, QTableWidgetItem("高"))
        self.table.setItem(row, 4, QTableWidgetItem("用户指定"))
        self.paths.append(
            SavePath(
                remote=remote,
                label=remote,
                kind="dir",
                requires_root=remote.startswith("/data/"),
                source="manual",
                confidence="高",
            )
        )
        self._sync_backup_button()

    def _clear_results(self) -> None:
        self.table.setRowCount(0)
        self.paths = []
        self.btn_backup.setEnabled(False)

    # ---------------------------------------------------------------- 备份
    def save_and_backup(self) -> None:
        if not self.game or self.main.device is None:
            return
        selected: list[SavePath] = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item and item.checkState() == Qt.Checked and row < len(self.paths):
                selected.append(self.paths[row])
        if not selected:
            QMessageBox.warning(self, "未选择路径", "请至少勾选一个存档路径。")
            return
        blocked = [p for p in selected if p.requires_root]
        if blocked:
            QMessageBox.warning(
                self,
                "暂不支持",
                "选中的路径位于 /data 分区，需要 root 权限，当前版本暂不支持写入。",
            )
            return

        self.main.db.upsert_game(
            self.game.package,
            alias=self.game.display_name,
            save_paths=[dataclasses.asdict(p) for p in selected],
            engines=self.game.engines,
            updated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        )

        self._set_busy(True)
        device = self.main.device
        engine = self.main.engine
        game = self.game

        self.main.runner.run(
            lambda progress: engine.create(device, game, selected, note="", on_progress=progress),
            on_progress=self._on_progress,
            on_done=self._on_backup_done,
            on_error=self._on_error,
        )

    def _on_backup_done(self, record: dict) -> None:
        self._set_busy(False)
        self._log(f"备份完成：{record['id']}（{human_size(record['size_bytes'])}）")
        self.main.refresh_backups()
        QMessageBox.information(
            self,
            "备份完成",
            f"已保存到：\n{record['zip_path']}\n\n"
            f"文件数：{record['file_count']}\n校验：{record['sha256'][:16]}…",
        )

    # ---------------------------------------------------------------- 通用
    def _set_busy(self, busy: bool) -> None:
        self.btn_step1.setEnabled(not busy)
        self.btn_step2.setEnabled(not busy and self.baseline is not None)
        self.btn_backup.setEnabled(not busy and self._has_checked())
        if not busy:
            self.progress.setValue(0)

    def _on_progress(self, pct: int, text: str) -> None:
        self.progress.setValue(max(0, min(100, pct)))
        self._log(text)

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        self._log(f"失败：{message}")
        QMessageBox.critical(self, "操作失败", message)

    def _log(self, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log.appendPlainText(f"[{stamp}] {text}")
