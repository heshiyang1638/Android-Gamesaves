"""adb 命令行封装。

只做薄封装，不引入第三方 adb 库，便于打包成单文件 exe 时控制依赖。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Sequence

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class AdbError(RuntimeError):
    pass


class AdbNotFound(AdbError):
    pass


class AdbClient:
    def __init__(self, adb_path: str | Path):
        self.adb_path = str(adb_path)
        if not Path(self.adb_path).is_file():
            raise AdbNotFound(f"找不到 adb 可执行文件：{self.adb_path}")

    # ---------------------------------------------------------------- 基础执行
    def _cmd(self, serial: str | None, args: Sequence[str]) -> list[str]:
        cmd = [self.adb_path]
        if serial:
            cmd += ["-s", serial]
        cmd += list(args)
        return cmd

    def run(
        self,
        args: Sequence[str],
        serial: str | None = None,
        timeout: int = 60,
        stdin_data: bytes | None = None,
        binary: bool = False,
    ):
        cmd = self._cmd(serial, args)
        try:
            proc = subprocess.run(
                cmd,
                input=stdin_data,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError as exc:
            raise AdbNotFound(f"无法启动 adb：{self.adb_path}") from exc
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"adb 命令超时（{timeout}s）：{' '.join(args)}") from exc

        out = proc.stdout or b""
        err = proc.stderr or b""
        if binary:
            return proc.returncode, out, err
        return (
            proc.returncode,
            out.decode("utf-8", "replace"),
            err.decode("utf-8", "replace"),
        )

    # ---------------------------------------------------------------- 常用命令
    def version(self) -> str:
        rc, out, err = self.run(["version"], timeout=15)
        if rc != 0:
            raise AdbError(err.strip() or "adb 无法运行")
        return out.strip()

    def start_server(self) -> None:
        self.run(["start-server"], timeout=30)

    def devices(self) -> list[dict]:
        rc, out, err = self.run(["devices", "-l"], timeout=20)
        if rc != 0:
            raise AdbError(err.strip() or "adb devices 执行失败")
        result: list[dict] = []
        for raw in out.splitlines():
            line = raw.strip()
            if not line or line.lower().startswith("list of devices"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            info = {"serial": parts[0], "state": parts[1], "raw": line}
            for token in parts[2:]:
                if ":" in token:
                    key, value = token.split(":", 1)
                    info[key] = value
            result.append(info)
        return result

    def shell(self, serial: str, command: str, timeout: int = 60) -> str:
        rc, out, err = self.run(["shell", command], serial=serial, timeout=timeout)
        if rc != 0 and not out.strip():
            raise AdbError(err.strip() or f"shell 命令失败：{command}")
        # adb 有时把 shell 报错也写到 stdout，统一去掉尾部空行
        return out

    def exec_out(self, serial: str, command: str, timeout: int = 120) -> bytes:
        rc, out, err = self.run(
            ["exec-out", command], serial=serial, timeout=timeout, binary=True
        )
        return out

    def pull(self, serial: str, remote: str, local: str, timeout: int = 1800) -> str:
        rc, out, err = self.run(
            ["pull", remote, local], serial=serial, timeout=timeout
        )
        if not Path(local).exists():
            raise AdbError(err.strip() or out.strip() or f"拉取失败：{remote}")
        return out

    def push(self, serial: str, local: str, remote: str, timeout: int = 1800) -> str:
        rc, out, err = self.run(
            ["push", local, remote], serial=serial, timeout=timeout
        )
        if rc != 0:
            raise AdbError(err.strip() or out.strip() or f"推送失败：{local}")
        return out

    def wait_for_device(self, serial: str, timeout: int = 30) -> None:
        self.run(["wait-for-device"], serial=serial, timeout=timeout)
