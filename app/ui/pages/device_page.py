"""设备页：adb 状态、已连接设备、设备信息。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ...adb import AdbClient, Device
from ...config import resolve_adb
from ..widgets import (
    badge,
    card,
    h1,
    h2,
    hline,
    labeled_row,
    muted,
    set_badge_kind,
    tiny,
)


class DevicePage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self._build()
        self.refresh()

    # ---------------------------------------------------------------- 构建界面
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(16)

        head = QHBoxLayout()
        head.addWidget(h1("设备"))
        head.addStretch(1)
        self.btn_refresh = QPushButton("刷新设备")
        self.btn_refresh.setObjectName("Primary")
        self.btn_refresh.clicked.connect(self.refresh)
        head.addWidget(self.btn_refresh)
        outer.addLayout(head)
        outer.addWidget(
            muted("用数据线连接手机后，在手机上开启「USB 调试」并允许本机授权。")
        )

        # adb 状态卡
        self.status_card = card()
        status_layout = QVBoxLayout(self.status_card)
        status_layout.setContentsMargins(20, 16, 20, 16)
        status_layout.setSpacing(6)
        row = QHBoxLayout()
        row.addWidget(h2("ADB 运行环境"))
        row.addStretch(1)
        self.badge_adb = badge("检测中", "neutral")
        row.addWidget(self.badge_adb)
        status_layout.addLayout(row)
        self.lbl_adb_path = muted("—")
        self.lbl_adb_path.setWordWrap(True)
        status_layout.addWidget(self.lbl_adb_path)
        self.lbl_adb_msg = tiny("")
        self.lbl_adb_msg.setWordWrap(True)
        status_layout.addWidget(self.lbl_adb_msg)
        outer.addWidget(self.status_card)

        # 设备列表
        list_card = card()
        list_layout = QVBoxLayout(list_card)
        list_layout.setContentsMargins(20, 16, 20, 16)
        list_layout.setSpacing(10)
        list_layout.addWidget(h2("已连接设备"))
        self.list = QListWidget()
        self.list.setMinimumHeight(96)
        self.list.setMaximumHeight(170)
        self.list.itemSelectionChanged.connect(self._on_select)
        list_layout.addWidget(self.list)
        outer.addWidget(list_card)

        # 设备信息
        self.info_card = card()
        info_layout = QVBoxLayout(self.info_card)
        info_layout.setContentsMargins(20, 16, 20, 16)
        info_layout.setSpacing(4)
        info_layout.addWidget(h2("设备信息"))
        info_layout.addSpacing(4)
        self.info_rows = QVBoxLayout()
        self.info_rows.setSpacing(2)
        info_layout.addLayout(self.info_rows)
        self.lbl_root = badge("未连接", "neutral")
        root_row = QHBoxLayout()
        root_label = QLabel("Root 权限")
        root_label.setObjectName("Muted")
        root_label.setFixedWidth(88)
        root_row.addWidget(root_label)
        root_row.addWidget(self.lbl_root)
        root_row.addStretch(1)
        info_layout.addLayout(root_row)
        outer.addWidget(self.info_card)

        outer.addStretch(1)

        note = tiny(
            "说明：本工具只通过 adb 读写游戏存档文件，不刷机、不修改系统分区、"
            "不影响保修。拔线或关闭调试后手机不会有任何残留改动。"
        )
        note.setWordWrap(True)
        outer.addWidget(note)

    # ---------------------------------------------------------------- 刷新逻辑
    def refresh(self) -> None:
        self.btn_refresh.setEnabled(False)
        set_badge_kind(self.badge_adb, "neutral")
        self.badge_adb.setText("检测中")
        self.list.clear()
        self.main.runner.run(
            self._task_probe,
            on_done=self._on_probed,
            on_error=self._on_probe_error,
        )

    def _task_probe(self, progress):
        adb_path = resolve_adb(self.main.cfg)
        if not adb_path:
            raise RuntimeError(
                "未找到 adb。请把 platform-tools 放到项目的 tools/adb 目录，"
                "或在设置里指定 adb.exe 路径。"
            )
        progress(20, "启动 adb 服务…")
        client = AdbClient(adb_path)
        version = client.version()
        progress(60, "枚举设备…")
        devices = client.devices()
        progress(100, "完成")
        return {"adb_path": adb_path, "version": version, "devices": devices}

    def _on_probed(self, result: dict) -> None:
        self.btn_refresh.setEnabled(True)
        self.main.adb_path = result["adb_path"]
        set_badge_kind(self.badge_adb, "ok")
        self.badge_adb.setText("已就绪")
        self.lbl_adb_path.setText(result["adb_path"])
        first_line = result["version"].splitlines()[0] if result["version"] else ""
        self.lbl_adb_msg.setText(first_line)

        devices = result["devices"]
        if not devices:
            self.lbl_adb_msg.setText(
                first_line + "　·　未检测到设备，请插好数据线并开启 USB 调试"
            )
            self.main.set_device(None)
            self._clear_info()
            return

        self.list.blockSignals(True)
        for dev in devices:
            state = dev.get("state", "")
            model = dev.get("model", "")
            label = f"{dev['serial']}　{model}　[{state}]"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, dev)
            self.list.addItem(item)
        self.list.blockSignals(False)

        authorized = [d for d in devices if d.get("state") == "device"]
        if authorized:
            self.list.setCurrentRow(devices.index(authorized[0]))
        else:
            first = devices[0]
            self.lbl_adb_msg.setText(
                f"设备状态为「{first.get('state')}」。请解锁手机并在弹窗中点击「允许 USB 调试」。"
            )
            self.main.set_device(None)

    def _on_probe_error(self, message: str) -> None:
        self.btn_refresh.setEnabled(True)
        set_badge_kind(self.badge_adb, "danger")
        self.badge_adb.setText("异常")
        self.lbl_adb_path.setText(message)
        self._clear_info()
        self.main.set_device(None)

    def _clear_info(self) -> None:
        while self.info_rows.count():
            item = self.info_rows.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        set_badge_kind(self.lbl_root, "neutral")
        self.lbl_root.setText("未连接")

    # ---------------------------------------------------------------- 选择设备
    def _on_select(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        meta = item.data(Qt.UserRole) or {}
        if meta.get("state") != "device":
            self.main.set_device(None)
            self._clear_info()
            set_badge_kind(self.lbl_root, "warn")
            self.lbl_root.setText("设备未授权")
            return
        self.main.runner.run(
            lambda progress: self._task_load_device(meta, progress),
            on_done=self._on_device_loaded,
            on_error=self._on_probe_error,
        )

    def _task_load_device(self, meta: dict, progress):
        client = AdbClient(self.main.adb_path)
        device = Device(client, meta["serial"], meta)
        progress(30, "读取设备属性…")
        device.load_props()
        progress(70, "检测 root 权限…")
        device.has_root()
        progress(100, "完成")
        return device

    def _on_device_loaded(self, device: Device) -> None:
        self.main.set_device(device)
        while self.info_rows.count():
            item = self.info_rows.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        rows = [
            ("机型", device.market_name or "—"),
            ("品牌", device.brand or "—"),
            ("型号代码", device.model or "—"),
            ("Android", device.android or "—"),
            ("SDK", str(device.sdk) if device.sdk else "—"),
            ("序列号", device.serial),
        ]
        for key, value in rows:
            self.info_rows.addWidget(labeled_row(key, value))

        current = self.list.currentItem()
        if current is not None:
            current.setText(f"{device.serial}　{device.title}　[device]")
        if device.has_root():
            set_badge_kind(self.lbl_root, "ok")
            self.lbl_root.setText("已获取（完整模式）")
        else:
            set_badge_kind(self.lbl_root, "warn")
            self.lbl_root.setText("未获取（受限模式，仅能读写外部数据目录）")
