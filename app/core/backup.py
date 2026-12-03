"""备份 / 恢复引擎。

备份包是一个 zip：
    manifest.json          元信息 + 文件清单
    payload/0000/...       第 1 个存档路径的内容
    payload/0001/...       第 2 个存档路径的内容

恢复时把每个 payload 目录打成 tar.gz 推到设备再解开。
用 tar 而不是逐文件 push，是因为它能一次覆盖整棵目录，速度快且不易中断。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
import time
import zipfile
from pathlib import Path
from uuid import uuid4

from ..adb import AdbError, Device, shq
from .models import GameCandidate, SavePath, Snapshot
from .snapshot import human_size

MANIFEST_NAME = "manifest.json"
PAYLOAD_DIR = "payload"
DEVICE_TMP = "/sdcard/.android_gamesaves"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_id(package: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in package)


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


class BackupEngine:
    def __init__(self, storage, backup_root: Path, tmp_dir: Path):
        self.storage = storage
        self.backup_root = Path(backup_root)
        self.tmp_dir = Path(tmp_dir)
        self.backup_root.mkdir(parents=True, exist_ok=True)
        self.tmp_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ 备份
    def create(
        self,
        device: Device,
        game: GameCandidate,
        save_paths: list[SavePath],
        note: str = "",
        on_progress=None,
    ) -> dict:
        def report(pct: int, text: str) -> None:
            if on_progress:
                on_progress(pct, text)

        usable = [p for p in save_paths if not p.requires_root]
        if not usable:
            raise AdbError("没有可用的存档路径（需 root 的路径暂不支持）")

        stage = self.tmp_dir / f"bk_{uuid4().hex[:10]}"
        payload_root = stage / PAYLOAD_DIR
        payload_root.mkdir(parents=True, exist_ok=True)

        entries: list[dict] = []
        total_files = 0
        try:
            for idx, sp in enumerate(usable):
                report(
                    int(idx * 60 / max(len(usable), 1)),
                    f"拉取 {sp.label or sp.remote}…",
                )
                entry = self._stage_one(device, sp, idx, payload_root)
                total_files += entry["file_count"]
                entries.append(entry)

            report(70, "写入清单…")
            if total_files == 0:
                raise AdbError(
                    "这些路径下没有任何文件，无法创建备份。请确认存档路径是否正确。"
                )
            version = ""
            try:
                version = device.package_info(game.package).get("version_name", "")
            except Exception:
                version = ""

            manifest = {
                "app": "android_gamesaves",
                "manifest_version": 1,
                "package": game.package,
                "display_name": game.display_name,
                "version_name": version,
                "device": {
                    "serial": device.serial,
                    "model": device.model,
                    "brand": device.brand,
                    "android": device.android,
                },
                "created_at": _now(),
                "note": note,
                "entries": entries,
            }
            (stage / MANIFEST_NAME).write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            report(82, "打包压缩…")
            backup_id = (
                f"{_safe_id(game.package)}_{time.strftime('%Y%m%d_%H%M%S')}_"
                f"{uuid4().hex[:4]}"
            )
            target_dir = self.backup_root / _safe_id(game.package)
            target_dir.mkdir(parents=True, exist_ok=True)
            zip_path = target_dir / f"{backup_id}.zip"

            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                zf.write(stage / MANIFEST_NAME, MANIFEST_NAME)
                for file_path in payload_root.rglob("*"):
                    if file_path.is_file():
                        arc = file_path.relative_to(stage).as_posix()
                        zf.write(file_path, arc)

            report(94, "计算校验值…")
            size_bytes = zip_path.stat().st_size
            record = {
                "id": backup_id,
                "package": game.package,
                "display_name": game.display_name,
                "version_name": version,
                "device_title": device.title,
                "android_version": device.android,
                "created_at": manifest["created_at"],
                "size_bytes": size_bytes,
                "file_count": total_files,
                "note": note,
                "zip_path": str(zip_path),
                "sha256": _sha256_file(zip_path),
                "manifest": json.dumps(manifest, ensure_ascii=False),
            }
            self.storage.add_backup(record)
            report(100, f"完成：{human_size(size_bytes)}")
            return record
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    def _stage_one(
        self, device: Device, sp: SavePath, idx: int, payload_root: Path
    ) -> dict:
        dest = payload_root / f"{idx:04d}"
        dest.mkdir(parents=True, exist_ok=True)

        holder = payload_root / f"_raw_{idx:04d}"
        holder.mkdir(parents=True, exist_ok=True)
        device.client.pull(device.serial, sp.remote, str(holder), timeout=3600)

        children = [p for p in holder.iterdir()]
        source = children[0] if len(children) == 1 else holder
        kind = "dir" if source.is_dir() else "file"

        if kind == "dir":
            shutil.copytree(source, dest, dirs_exist_ok=True)
            shutil.rmtree(holder, ignore_errors=True)
        else:
            shutil.copy2(source, dest / source.name)
            shutil.rmtree(holder, ignore_errors=True)

        file_count = sum(1 for p in dest.rglob("*") if p.is_file())
        return {
            "index": idx,
            "remote": sp.remote,
            "kind": kind,
            "label": sp.label or sp.remote,
            "requires_root": sp.requires_root,
            "file_count": file_count,
        }

    # ------------------------------------------------------------------ 恢复
    def restore(
        self,
        device: Device,
        record: dict,
        on_progress=None,
        pre_backup: bool = True,
        game: GameCandidate | None = None,
        save_paths: list[SavePath] | None = None,
    ) -> dict:
        def report(pct: int, text: str) -> None:
            if on_progress:
                on_progress(pct, text)

        zip_path = Path(record.get("zip_path", ""))
        if not zip_path.is_file():
            raise AdbError(f"备份文件不存在：{zip_path}")

        manifest = json.loads(record.get("manifest") or "{}")
        entries = manifest.get("entries") or []
        if not entries:
            raise AdbError("备份清单为空，无法恢复")

        if any(e.get("requires_root") for e in entries):
            raise AdbError("该备份包含需要 root 的路径，当前版本暂不支持恢复")

        # 恢复前先给现状拍一份，随时可回滚
        if pre_backup and game and save_paths:
            report(2, "恢复前自动备份当前存档…")
            try:
                self.create(device, game, save_paths, note="恢复前自动快照")
            except Exception:
                pass

        stage = self.tmp_dir / f"rs_{uuid4().hex[:10]}"
        stage.mkdir(parents=True, exist_ok=True)
        pushed: list[str] = []
        try:
            report(10, "解包备份…")
            with zipfile.ZipFile(zip_path) as zf:
                zf.extractall(stage)

            device.mkdir(DEVICE_TMP)
            total = len(entries)
            for i, entry in enumerate(entries):
                idx = entry.get("index", i)
                src = stage / PAYLOAD_DIR / f"{idx:04d}"
                if not src.is_dir():
                    continue
                remote = entry["remote"]
                report(
                    20 + int(i * 60 / max(total, 1)),
                    f"恢复 {entry.get('label') or remote}…",
                )
                tar_name = f"rs_{uuid4().hex[:8]}.tar.gz"
                local_tar = stage / tar_name
                with tarfile.open(local_tar, "w:gz") as tar:
                    tar.add(str(src), arcname=".")

                remote_tar = f"{DEVICE_TMP}/{tar_name}"
                device.client.push(device.serial, str(local_tar), remote_tar, timeout=3600)
                pushed.append(remote_tar)

                script = (
                    f"mkdir -p {shq(remote)} && "
                    f"cd {shq(remote)} && "
                    f"tar -xzf {shq(remote_tar)} && "
                    f"rm -f {shq(remote_tar)}"
                )
                out = device.client.shell(device.serial, script, timeout=1800)
                if "error" in out.lower() or "not found" in out.lower():
                    raise AdbError(f"设备端解包失败：{out.strip()}")

            report(95, "清理临时文件…")
            for remote_tar in pushed:
                try:
                    device.client.shell(
                        device.serial, f"rm -f {shq(remote_tar)}", timeout=30
                    )
                except Exception:
                    pass
            device.remove(DEVICE_TMP)

            self.storage.add_restore(
                record.get("id", ""),
                record.get("package", ""),
                _now(),
                "success",
                f"已恢复 {total} 个路径",
            )
            report(100, "恢复完成")
            return {"ok": True, "entries": total}
        except Exception as exc:
            self.storage.add_restore(
                record.get("id", ""),
                record.get("package", ""),
                _now(),
                "failed",
                str(exc),
            )
            raise
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    # ------------------------------------------------------------------ 其它
    def delete(self, record: dict) -> None:
        zip_path = Path(record.get("zip_path", ""))
        try:
            zip_path.unlink(missing_ok=True)
        except OSError:
            pass
        self.storage.delete_backup(record.get("id", ""))

    def read_manifest(self, record: dict) -> dict:
        try:
            return json.loads(record.get("manifest") or "{}")
        except Exception:
            return {}


def build_paths_from_manifest(manifest: dict) -> list[SavePath]:
    paths: list[SavePath] = []
    for entry in manifest.get("entries") or []:
        paths.append(
            SavePath(
                remote=entry.get("remote", ""),
                label=entry.get("label", ""),
                kind=entry.get("kind", "dir"),
                requires_root=bool(entry.get("requires_root")),
                source="preset",
                confidence="高",
            )
        )
    return paths
