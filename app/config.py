"""全局配置。

设计原则：所有运行期数据（配置、数据库、备份、临时文件）都只落在项目目录内，
不写入 C 盘或用户其它目录。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "Android 存档管家"
APP_SUBTITLE = "手机单机游戏存档备份与跨机同步"
APP_VERSION = "0.1.0"

# app/config.py -> app/ -> 项目根目录
# 打包成 exe 后，以 exe 所在目录为准，这样 adb 与 data 都跟着绿色包走
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BACKUP_ROOT = DATA_DIR / "backups"
TMP_DIR = DATA_DIR / "tmp"
LOG_DIR = DATA_DIR / "logs"
CONFIG_PATH = DATA_DIR / "config.json"
DB_PATH = DATA_DIR / "gamesaves.db"

ADB_RELATIVE_CANDIDATES = [
    BASE_DIR / "tools" / "adb" / "platform-tools" / "adb.exe",
    BASE_DIR / "tools" / "adb" / "adb.exe",
]

DEFAULT_CONFIG = {
    "adb_path": "",
    "backup_root": str(BACKUP_ROOT),
    "max_pull_mb": 500,
    "only_game_like": False,
    "window": {"width": 1180, "height": 760},
}


def ensure_dirs() -> None:
    for p in (DATA_DIR, TMP_DIR, LOG_DIR, BACKUP_ROOT):
        p.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    ensure_dirs()
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.is_file():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg.update(data)
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    ensure_dirs()
    try:
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def backup_root(cfg: dict) -> Path:
    p = Path(cfg.get("backup_root") or BACKUP_ROOT)
    p.mkdir(parents=True, exist_ok=True)
    return p


def resolve_adb(cfg: dict) -> str:
    """按 配置 -> 项目内置 -> PATH -> ANDROID_HOME 的顺序查找 adb。"""
    configured = (cfg.get("adb_path") or "").strip()
    if configured and Path(configured).is_file():
        return configured

    for cand in ADB_RELATIVE_CANDIDATES:
        if cand.is_file():
            return str(cand)

    found = shutil.which("adb")
    if found:
        return found

    for env_name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        root = os.environ.get(env_name)
        if root:
            p = Path(root) / "platform-tools" / "adb.exe"
            if p.is_file():
                return str(p)

    return ""


def clean_tmp() -> None:
    """启动时清理上次残留的临时文件。"""
    if not TMP_DIR.is_dir():
        return
    for child in TMP_DIR.iterdir():
        try:
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
        except Exception:
            pass
