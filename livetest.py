"""真机连通性检查（只读）。

只执行 getprop / pm list / ls / stat / du / pull 这类读取命令，
不安装、不修改、不删除手机上的任何内容。

用法：
    python livetest.py            只做扫描
    python livetest.py --backup   额外跑一次端到端备份（备份文件写在项目临时目录，测完删除）
"""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.adb import AdbClient, Device
from app.config import load_config, resolve_adb
from app.core.backup import BackupEngine
from app.core.gamescan import scan
from app.core.models import GameCandidate, SavePath
from app.core.storage import Storage


def test_backup(device: Device, package: str) -> bool:
    """端到端备份测试：只从手机读取，产物写在本机临时目录。"""
    print("\n== 端到端备份测试 ==")
    print("目标包名:", package)

    root = f"/sdcard/Android/data/{package}"
    if not device.path_exists(root):
        print("该应用没有外部数据目录，跳过")
        return False

    remote = root + "/files" if device.path_exists(root + "/files") else root
    print("读取路径:", remote)

    work = BASE_DIR / "data" / "tmp" / "livetest"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)

    storage = Storage(work / "test.db")
    engine = BackupEngine(storage, work / "backups", work / "work")
    game = GameCandidate(package=package, display_name=package, has_external=True)

    started = time.time()
    record = engine.create(
        device,
        game,
        [SavePath(remote=remote, label="files", kind="dir")],
        note="端到端测试",
        on_progress=lambda pct, text: print(f"  [{pct:3d}%] {text}"),
    )
    elapsed = time.time() - started

    zip_path = Path(record["zip_path"])
    print("备份文件:", zip_path)
    print("存在:", zip_path.is_file(), "大小:", record["size_bytes"], "字节")
    print("文件数:", record["file_count"])
    print("SHA-256:", record["sha256"][:32], "…")
    print(f"耗时: {elapsed:.1f}s")

    manifest = engine.read_manifest(record)
    print("清单条目:", len(manifest.get("entries", [])))
    print("清单版本:", manifest.get("version_name") or "(读不到 versionName)")

    ok = zip_path.is_file() and record["file_count"] > 0
    shutil.rmtree(work, ignore_errors=True)
    print("临时文件已清理")
    print("结果:", "通过" if ok else "失败")
    return ok


def main() -> int:
    cfg = load_config()
    adb_path = resolve_adb(cfg)
    print("ADB:", adb_path)
    if not adb_path:
        print("没有找到 adb")
        return 1

    client = AdbClient(adb_path)
    devices = client.devices()
    print("DEVICES:", devices)
    authorized = [d for d in devices if d.get("state") == "device"]
    if not authorized:
        print("没有已授权的设备")
        return 1

    device = Device(client, authorized[0]["serial"], authorized[0])
    device.load_props()
    print("机型名称:", device.title)
    print("型号代码:", device.model)
    print("营销名称:", device.market_name or "(未提供)")
    print("品牌:", device.brand)
    print("Android:", device.android, "SDK:", device.sdk)
    print("Root:", "有" if device.has_root() else "无")
    print("/sdcard/Android/data 可读:", device.path_exists("/sdcard/Android/data"))

    started = time.time()
    candidates = scan(device, lambda pct, text: None, only_game_like=False)
    elapsed = time.time() - started
    print(f"\n扫描到 {len(candidates)} 个第三方应用，耗时 {elapsed:.1f}s")
    print(f"{'分数':>4} {'可信':<3} {'包名':<42} {'外部目录':<8} {'存档判断':<12} 引擎")
    for cand in candidates[:20]:
        ext = "有" if cand.has_external else "无"
        engines = "/".join(cand.engines) or "-"
        cap = cand.capability or "-"
        print(f"{cand.score:>4} {cand.confidence:<3} {cand.package:<42} {ext:<8} {cap:<12} {engines}")

    if "--backup" in sys.argv:
        pool = [c for c in candidates if c.likely_game and c.has_external]
        game = max(pool, key=lambda c: c.external_size_kb) if pool else None
        if game is None:
            print("\n没有同时具备引擎和外部目录的应用，跳过备份测试")
        else:
            test_backup(device, game.package)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

