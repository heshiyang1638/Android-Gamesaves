"""目录快照与差分比对。

定位存档的核心思路不是"猜路径"，而是"前后对比"：
先拍一张基线快照，让用户去游戏里存一次档，再拍第二张，
两屏之间发生变化的文件就是存档。这个方法的准确率远高于按扩展名猜。
"""

from __future__ import annotations

import hashlib
import shutil
import time
from pathlib import Path
from uuid import uuid4

from ..adb import AdbError, Device, shq
from .models import DiffResult, FileEntry, Snapshot

HASH_LIMIT = 64 * 1024 * 1024  # 单文件超过 64MB 不再计算哈希，避免拖慢扫描


def _sha1(path: Path) -> str:
    try:
        if path.stat().st_size > HASH_LIMIT:
            return ""
        digest = hashlib.sha1()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return ""


def hash_walk(local_root: Path, on_progress=None) -> dict[str, FileEntry]:
    files: dict[str, FileEntry] = {}
    all_files = [p for p in local_root.rglob("*") if p.is_file()]
    total = len(all_files)
    for idx, path in enumerate(all_files):
        try:
            stat = path.stat()
        except OSError:
            continue
        rel = path.relative_to(local_root).as_posix()
        files[rel] = FileEntry(
            size=stat.st_size, mtime=int(stat.st_mtime), sha1=_sha1(path)
        )
        if on_progress and total and idx % 50 == 0:
            on_progress(int(idx * 100 / total), f"计算校验值 {idx}/{total}")
    return files


def take_snapshot(
    device: Device,
    remote_root: str,
    work_dir: Path,
    max_bytes: int = 500 * 1024 * 1024,
    on_progress=None,
    label: str = "扫描",
) -> Snapshot:
    """对设备目录拍快照。

    小目录走完整模式（拉回本地逐文件哈希，最准确）；
    大目录走元信息模式（只读 mtime/size，速度快但区分度略低）。
    """
    remote_root = remote_root.rstrip("/")
    if not device.path_exists(remote_root):
        raise AdbError(f"设备上不存在该路径：{remote_root}")

    is_dir = device.is_dir(remote_root)
    if not is_dir:
        # 单文件：直接拉取父目录范围内的一个文件
        return _snapshot_single_file(device, remote_root, work_dir, on_progress, label)

    if on_progress:
        on_progress(2, f"{label}：统计目录体积…")
    size_kb = device.dir_size_kb(remote_root)

    if size_kb * 1024 <= max_bytes:
        return _snapshot_full(device, remote_root, work_dir, size_kb, on_progress, label)
    return _snapshot_meta(device, remote_root, size_kb, on_progress, label)


def _snapshot_full(
    device: Device,
    remote_root: str,
    work_dir: Path,
    size_kb: int,
    on_progress,
    label: str,
) -> Snapshot:
    holder = Path(work_dir) / f"pull_{uuid4().hex[:8]}"
    holder.mkdir(parents=True, exist_ok=True)
    if on_progress:
        on_progress(8, f"{label}：拉取 {size_kb / 1024:.1f} MB…")

    device.client.pull(device.serial, remote_root, str(holder), timeout=3600)

    name = Path(remote_root).name
    local_root = holder / name
    if not local_root.is_dir():
        children = [p for p in holder.iterdir()]
        if len(children) == 1 and children[0].is_dir():
            local_root = children[0]
        else:
            local_root = holder

    if on_progress:
        on_progress(50, f"{label}：计算校验值…")
    files = hash_walk(local_root, on_progress=lambda p, t: on_progress(50 + p // 2, t))
    if on_progress:
        on_progress(100, f"{label}：完成，{len(files)} 个文件")
    return Snapshot(root=remote_root, files=files, method="full", local_dir=str(local_root))


def _snapshot_single_file(
    device: Device, remote_path: str, work_dir: Path, on_progress, label: str
) -> Snapshot:
    holder = Path(work_dir) / f"pull_{uuid4().hex[:8]}"
    holder.mkdir(parents=True, exist_ok=True)
    parent = str(Path(remote_path).parent)
    device.client.pull(device.serial, parent, str(holder), timeout=1800)
    local_root = holder / Path(parent).name
    if not local_root.is_dir():
        local_root = holder
    files = hash_walk(local_root)
    rel = Path(remote_path).name
    if rel not in files:
        raise AdbError(f"未能拉取文件：{remote_path}")
    if on_progress:
        on_progress(100, f"{label}：完成")
    return Snapshot(
        root=parent,
        files={rel: files[rel]},
        method="full",
        local_dir=str(local_root),
    )


def _snapshot_meta(
    device: Device, remote_root: str, size_kb: int, on_progress, label: str
) -> Snapshot:
    if on_progress:
        on_progress(10, f"{label}：目录较大（{size_kb / 1024:.0f} MB），改用元信息模式…")
    script = (
        "cd " + shq(remote_root) + " 2>/dev/null && "
        "find . -type f -exec stat -c '%Y|%s|%n' {} + 2>/dev/null"
    )
    out = device.client.shell(device.serial, script, timeout=600)
    files: dict[str, FileEntry] = {}
    for raw in out.splitlines():
        line = raw.strip()
        if line.count("|") < 2:
            continue
        mtime_s, size_s, rel = line.split("|", 2)
        if rel.startswith("./"):
            rel = rel[2:]
        try:
            files[rel] = FileEntry(size=int(size_s), mtime=int(mtime_s))
        except ValueError:
            continue
    if not files:
        raise AdbError(
            "无法读取目录元信息（设备的 find/stat 可能不支持该用法）。"
            "可以调高设置里的体积上限，改用完整模式。"
        )
    if on_progress:
        on_progress(100, f"{label}：完成，{len(files)} 个文件（元信息模式）")
    return Snapshot(root=remote_root, files=files, method="meta")


def diff_snapshots(before: Snapshot, after: Snapshot) -> DiffResult:
    result = DiffResult()
    for rel, entry in after.files.items():
        old = before.files.get(rel)
        if old is None:
            result.added.append(rel)
            continue
        changed = old.size != entry.size or old.mtime != entry.mtime
        if not changed and old.sha1 and entry.sha1:
            changed = old.sha1 != entry.sha1
        if changed:
            result.modified.append(rel)
    for rel in before.files:
        if rel not in after.files:
            result.deleted.append(rel)
    result.added.sort()
    result.modified.sort()
    result.deleted.sort()
    return result


def infer_roots(changed: list[str], max_items: int = 6) -> list[tuple[str, int]]:
    """从变动文件推断"存档目录"。

    返回 [(相对目录, 命中文件数)]，"." 表示根目录本身。
    原则：优先"能覆盖最多变动文件的目录"，同时不要让目录深到只剩一个文件名。
    """
    if not changed:
        return []
    counts: dict[str, int] = {}
    for rel in changed:
        parent = str(Path(rel).parent.as_posix())
        counts[parent] = counts.get(parent, 0) + 1

    total = len(changed)
    scored: list[tuple[str, int, int]] = []
    for directory, count in counts.items():
        depth = 0 if directory == "." else directory.count("/") + 1
        # 覆盖率高、层级浅的目录优先
        scored.append((directory, count, depth))

    scored.sort(key=lambda x: (-x[1], x[2], len(x[0])))

    picked: list[tuple[str, int]] = []
    covered = 0
    for directory, count, _depth in scored:
        if len(picked) >= max_items:
            break
        picked.append((directory, count))
        covered += count
        if covered >= total * 0.9:
            break
    return picked


def merge_roots(
    primary: list[tuple[str, int]], secondary: list[tuple[str, int]]
) -> list[tuple[str, int, str]]:
    """把差分结果（高置信）和启发式结果（低置信）合并去重。"""
    seen: dict[str, tuple[int, str]] = {}
    for directory, count in primary:
        seen[directory] = (count, "diff")
    for directory, count in secondary:
        if directory in seen:
            continue
        seen[directory] = (count, "heuristic")
    ordered = sorted(seen.items(), key=lambda kv: (kv[1][1] != "diff", -kv[1][0]))
    return [(d, c, s) for d, (c, s) in ordered]


def cleanup(snapshot: Snapshot) -> None:
    if snapshot.local_dir:
        shutil.rmtree(snapshot.local_dir, ignore_errors=True)


def human_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def human_time(ts: int) -> str:
    if not ts:
        return "—"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
