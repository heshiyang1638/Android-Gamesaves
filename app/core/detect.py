"""启发式存档识别。

在没有差分数据时，先按"像不像存档"给文件打分，把可疑目录排到前面。
它只是候选提示，最终以差分结果为准。
"""

from __future__ import annotations

import time
from pathlib import Path

from .models import Snapshot

SAVE_EXTS = {
    ".sav": 4,
    ".save": 4,
    ".dat": 2,
    ".db": 3,
    ".sqlite": 3,
    ".sqlite3": 3,
    ".json": 2,
    ".xml": 2,
    ".plist": 3,
    ".bin": 1,
    ".slot": 4,
    ".profile": 3,
    ".cfg": 1,
    ".ini": 1,
    ".bak": 2,
}

NAME_HINTS = (
    "save",
    "saves",
    "savegame",
    "slot",
    "profile",
    "player",
    "userdata",
    "user_data",
    "game_data",
    "gamedata",
    "存档",
    "记录",
)

DIR_HINTS = ("/save", "/saves", "/savegame", "/slot", "/profile", "/userdata", "/data/save")

SKIP_HINTS = ("cache", "/lib/", "/code_cache/", ".log", "/logs/")


def _score_file(rel: str, size: int, mtime: int, now: int) -> tuple[int, list[str]]:
    lower = rel.lower()
    if any(hint in lower for hint in SKIP_HINTS):
        return 0, []

    score = 0
    reasons: list[str] = []

    ext = Path(lower).suffix
    if ext in SAVE_EXTS:
        score += SAVE_EXTS[ext]
        reasons.append(f"扩展名 {ext}")

    name = Path(lower).name
    if any(hint in name for hint in NAME_HINTS):
        score += 4
        reasons.append("文件名疑似存档")

    if any(hint in lower for hint in DIR_HINTS):
        score += 3
        reasons.append("路径含存档关键字")

    if 1024 <= size <= 20 * 1024 * 1024:
        score += 1
    if mtime and now - mtime <= 7 * 86400:
        score += 1
        reasons.append("最近一周有改动")

    return score, reasons


def heuristic_roots(snapshot: Snapshot, top: int = 8) -> list[tuple[str, int, list[str]]]:
    """返回 [(相对目录, 得分, 理由列表)]，按得分降序。"""
    now = int(time.time())
    buckets: dict[str, dict] = {}

    for rel, entry in snapshot.files.items():
        score, reasons = _score_file(rel, entry.size, entry.mtime, now)
        if score < 4:
            continue
        parent = str(Path(rel).parent.as_posix())
        bucket = buckets.setdefault(parent, {"score": 0, "count": 0, "reasons": set()})
        bucket["score"] += score
        bucket["count"] += 1
        bucket["reasons"].update(reasons)

    ordered = sorted(buckets.items(), key=lambda kv: -kv[1]["score"])[:top]
    result: list[tuple[str, int, list[str]]] = []
    for directory, data in ordered:
        reasons = list(data["reasons"])[:3]
        reasons.append(f"{data['count']} 个可疑文件")
        result.append((directory, data["score"], reasons))
    return result
