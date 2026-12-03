"""备份库页：查看历史备份、恢复到当前设备、删除。"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..widgets import card, h1, h2, muted, tiny
from ...core.backup import build_paths_from_manifest
from ...core.gamescan import pretty_name
from ...core.models import GameCandidate
from ...core.snapshot import human_size


class BackupPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.records: list[dict] = []
        self._build()
        self.refresh()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(14)

        head = QHBoxLayout()
        head.addWidget(h1("备份库"))
        head.addStretch(1)
        self.btn_refresh = QPushButton("刷新")
        self.btn_refresh.setObjectName("Ghost")
        self.btn_refresh.clicked.connect(self.refresh)
        head.addWidget(self.btn_refresh)
        outer.addLayout(head)
        outer.addWidget(muted("所有备份都保存在项目目录的 data/backups 下，按游戏包名分文件夹。"))

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = card()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(8)
        left_layout.addWidget(h2("备份记录"))
        self.list = QListWidget()
        self.list.itemSelectionChanged.connect(self._on_select)
        left_layout.addWidget(self.list, 1)
        splitter.addWidget(left)

        right = card()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(18, 16, 18, 16)
        right_layout.setSpacing(10)
        right_layout.addWidget(h2("详情"))
        self.detail = QTextBrowser()
        right_layout.addWidget(self.detail, 1)

        actions = QHBoxLayout()
        self.btn_open = QPushButton("打开所在文件夹")
        self.btn_open.setObjectName("Ghost")
        self.btn_open.clicked.connect(self._open_folder)
        actions.addWidget(self.btn_open)
        actions.addStretch(1)
        self.btn_delete = QPushButton("删除")
        self.btn_delete.setObjectName("Danger")
        self.btn_delete.clicked.connect(self._delete)
        actions.addWidget(self.btn_delete)
        self.btn_restore = QPushButton("恢复到当前设备")
        self.btn_restore.setObjectName("Primary")
        self.btn_restore.clicked.connect(self._restore)
        actions.addWidget(self.btn_restore)
        right_layout.addLayout(actions)

        splitter.addWidget(right)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        outer.addWidget(splitter, 1)

        self.lbl_hint = tiny("")
        outer.addWidget(self.lbl_hint)

    # ---------------------------------------------------------------- 列表
    def refresh(self) -> None:
        self.records = self.main.db.list_backups()
        self.list.blockSignals(True)
        self.list.clear()
        for rec in self.records:
            title = rec.get("display_name") or pretty_name(rec.get("package", ""))
            text = (
                f"{title}\n{rec.get('created_at', '')}　·　"
                f"{human_size(rec.get('size_bytes', 0))}　·　{rec.get('file_count', 0)} 个文件"
            )
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, rec.get("id"))
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.lbl_hint.setText(f"共 {len(self.records)} 条备份记录")
        if self.records:
            self.list.setCurrentRow(0)
        else:
            self.detail.setHtml(
                "<p style='color:#7A8296'>还没有备份。先去「游戏」页选一个应用，"
                "用差分扫描定位存档后创建第一份备份。</p>"
            )
            self._set_actions(False)

    def _set_actions(self, enabled: bool) -> None:
        self.btn_restore.setEnabled(enabled)
        self.btn_delete.setEnabled(enabled)
        self.btn_open.setEnabled(enabled)

    def current_record(self) -> dict | None:
        item = self.list.currentItem()
        if not item:
            return None
        rid = item.data(Qt.UserRole)
        for rec in self.records:
            if rec.get("id") == rid:
                return rec
        return None

    def _on_select(self) -> None:
        rec = self.current_record()
        if not rec:
            self._set_actions(False)
            return
        self._set_actions(True)
        manifest = self.main.engine.read_manifest(rec)
        device = manifest.get("device", {})
        entries = manifest.get("entries", [])
        html = [
            f"<h3 style='margin:0 0 6px 0'>{rec.get('display_name') or rec.get('package')}</h3>",
            f"<p style='color:#8B93A7;margin:0 0 10px 0'>{rec.get('package')}</p>",
            "<table cellspacing='0' cellpadding='4'>",
            f"<tr><td style='color:#8B93A7'>备份时间</td><td>{rec.get('created_at')}</td></tr>",
            f"<tr><td style='color:#8B93A7'>游戏版本</td><td>{rec.get('version_name') or '—'}</td></tr>",
            f"<tr><td style='color:#8B93A7'>来源设备</td><td>{rec.get('device_title') or '—'}</td></tr>",
            f"<tr><td style='color:#8B93A7'>Android</td><td>{rec.get('android_version') or '—'}</td></tr>",
            f"<tr><td style='color:#8B93A7'>备份体积</td><td>{human_size(rec.get('size_bytes', 0))}</td></tr>",
            f"<tr><td style='color:#8B93A7'>文件数</td><td>{rec.get('file_count', 0)}</td></tr>",
            f"<tr><td style='color:#8B93A7'>SHA-256</td><td><code>{rec.get('sha256', '')[:32]}…</code></td></tr>",
            "</table>",
            "<p style='color:#8B93A7;margin-top:14px'>备份内容</p><ul>",
        ]
        for entry in entries:
            kind = "目录" if entry.get("kind") == "dir" else "文件"
            html.append(
                f"<li>{entry.get('label') or entry.get('remote')}"
                f"　<span style='color:#7A8296'>{kind} · {entry.get('file_count', 0)} 个文件</span></li>"
            )
        html.append("</ul>")
        if rec.get("note"):
            html.append(f"<p style='color:#8B93A7'>备注：{rec.get('note')}</p>")
        if device.get("model"):
            html.append(
                f"<p style='color:#6E7688'>原始机型：{device.get('brand', '')} {device.get('model', '')}</p>"
            )
        self.detail.setHtml("".join(html))

    # ---------------------------------------------------------------- 操作
    def _open_folder(self) -> None:
        rec = self.current_record()
        if not rec:
            return
        folder = Path(rec.get("zip_path", "")).parent
        if folder.is_dir():
            os.startfile(str(folder))  # noqa: S606

    def _delete(self) -> None:
        rec = self.current_record()
        if not rec:
            return
        ret = QMessageBox.question(
            self,
            "删除备份",
            f"确定删除这条备份吗？\n{rec.get('created_at')}　{human_size(rec.get('size_bytes', 0))}\n"
            "文件会从磁盘上移除，无法恢复。",
        )
        if ret != QMessageBox.Yes:
            return
        self.main.engine.delete(rec)
        self.refresh()

    def _restore(self) -> None:
        rec = self.current_record()
        if not rec:
            return
        device = self.main.device
        if device is None:
            QMessageBox.warning(self, "未连接设备", "请先在「设备」页连接手机。")
            return
        manifest = self.main.engine.read_manifest(rec)
        if any(e.get("requires_root") for e in manifest.get("entries", [])):
            QMessageBox.warning(self, "不支持", "该备份包含需要 root 的路径，当前版本无法恢复。")
            return

        ret = QMessageBox.question(
            self,
            "确认恢复",
            f"将把这份备份写入当前设备：\n{device.title}\n\n"
            "恢复前会自动对设备上的现有存档做一次快照，出问题可以回滚。\n是否继续？",
        )
        if ret != QMessageBox.Yes:
            return

        game = GameCandidate(
            package=rec.get("package", ""),
            display_name=rec.get("display_name") or pretty_name(rec.get("package", "")),
            has_external=True,
        )
        paths = build_paths_from_manifest(manifest)
        engine = self.main.engine

        self.btn_restore.setEnabled(False)
        self.lbl_hint.setText("正在恢复…")
        self.main.runner.run(
            lambda progress: engine.restore(
                device, rec, on_progress=progress, pre_backup=True, game=game, save_paths=paths
            ),
            on_progress=lambda pct, text: self.lbl_hint.setText(f"{text}　{pct}%"),
            on_done=self._on_restored,
            on_error=self._on_restore_error,
        )

    def _on_restored(self, result: dict) -> None:
        self.btn_restore.setEnabled(True)
        self.lbl_hint.setText("恢复完成")
        QMessageBox.information(
            self, "恢复完成", f"已写入 {result.get('entries', 0)} 个路径。\n请打开游戏确认进度。"
        )
        self.refresh()

    def _on_restore_error(self, message: str) -> None:
        self.btn_restore.setEnabled(True)
        self.lbl_hint.setText("恢复失败")
        QMessageBox.critical(self, "恢复失败", message)
