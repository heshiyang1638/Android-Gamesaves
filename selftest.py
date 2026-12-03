"""离线自检：不连手机，验证模块导入、界面构建和核心算法是否正常。

用法：
    D:\\Programs\\miniconda3\\envs\\py312\\python.exe selftest.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# 自检的临时文件也放在项目目录内，不写系统盘
TMP_ROOT = BASE_DIR / "data" / "tmp" / "selftest"
TMP_ROOT.mkdir(parents=True, exist_ok=True)


def check_snapshot_logic() -> None:
    from app.core.models import FileEntry, Snapshot
    from app.core.snapshot import diff_snapshots, infer_roots

    before = Snapshot(
        root="/sdcard/Android/data/com.demo",
        files={
            "files/cache/a.bin": FileEntry(size=100, mtime=1, sha1="aaa"),
            "files/save/slot1.sav": FileEntry(size=200, mtime=1, sha1="bbb"),
        },
    )
    after = Snapshot(
        root="/sdcard/Android/data/com.demo",
        files={
            "files/cache/a.bin": FileEntry(size=100, mtime=1, sha1="aaa"),
            "files/save/slot1.sav": FileEntry(size=260, mtime=2, sha1="ccc"),
            "files/save/slot2.sav": FileEntry(size=90, mtime=2, sha1="ddd"),
        },
    )
    diff = diff_snapshots(before, after)
    assert diff.added == ["files/save/slot2.sav"], diff.added
    assert diff.modified == ["files/save/slot1.sav"], diff.modified
    assert not diff.deleted
    roots = infer_roots(diff.changed)
    assert roots and roots[0][0] == "files/save", roots
    print("[ok] 差分比对与目录推断")


def check_storage() -> None:
    from app.core.models import SavePath
    from app.core.storage import Storage

    with tempfile.TemporaryDirectory(dir=TMP_ROOT) as tmp:
        db = Storage(Path(tmp) / "t.db")
        db.upsert_game(
            "com.demo",
            alias="演示游戏",
            save_paths=[{"remote": "/sdcard/Android/data/com.demo/files/save"}],
        )
        game = db.get_game("com.demo")
        assert game and game["alias"] == "演示游戏"
        assert game["save_paths"][0]["remote"].endswith("/files/save")
        sp = SavePath(remote="/x", label="x")
        assert sp.kind == "dir"
    print("[ok] SQLite 存储")


def check_backup_roundtrip() -> None:
    """不连设备，只验证 zip 打包/解包与清单结构。"""
    import json
    import zipfile

    from app.core.backup import MANIFEST_NAME, PAYLOAD_DIR

    with tempfile.TemporaryDirectory(dir=TMP_ROOT) as tmp:
        stage = Path(tmp) / "stage"
        (stage / PAYLOAD_DIR / "0000").mkdir(parents=True)
        (stage / PAYLOAD_DIR / "0000" / "slot1.sav").write_bytes(b"hello")
        manifest = {
            "package": "com.demo",
            "entries": [{"index": 0, "remote": "/sdcard/x", "kind": "dir"}],
        }
        (stage / MANIFEST_NAME).write_text(json.dumps(manifest), encoding="utf-8")
        zip_path = Path(tmp) / "b.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            for p in stage.rglob("*"):
                if p.is_file():
                    zf.write(p, p.relative_to(stage).as_posix())
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            assert MANIFEST_NAME in names
            assert f"{PAYLOAD_DIR}/0000/slot1.sav" in names
            data = json.loads(zf.read(MANIFEST_NAME))
            assert data["package"] == "com.demo"
    print("[ok] 备份包结构")


def check_ui() -> None:
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow
    from app.ui.theme import STYLE

    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow()
    assert window.stack.count() == 4, window.stack.count()
    window.show()
    app.processEvents()
    window.runner.wait(8000)
    app.processEvents()
    window.close()
    print("[ok] 主界面构建（4 个页面）")


def main() -> int:
    print("== Android 存档管家 自检 ==")
    check_snapshot_logic()
    check_storage()
    check_backup_roundtrip()
    check_ui()
    print("== 全部通过 ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
