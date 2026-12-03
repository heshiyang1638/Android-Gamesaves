"""设备侧操作：属性读取、应用枚举、目录探测、root 检测。"""

from __future__ import annotations

import re
from pathlib import Path

from .client import AdbClient, AdbError


def shq(value: str) -> str:
    """把路径包成 shell 单引号字面量，挡住空格和特殊字符。"""
    return "'" + str(value).replace("'", "'\\''") + "'"


def _to_int(value: str, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


# 各家 ROM 用来存"营销名称"的属性，逐个尝试，取第一个非空值。
MARKET_NAME_PROPS = (
    "ro.vendor.oplus.market.name",
    "ro.product.marketname",
    "ro.oppo.marketname",
    "ro.vivo.market.name",
    "ro.product.oplus.marketname",
    "ro.config.marketname",
    "ro.vendor.product.marketname",
    "ro.product.odm.marketname",
    "ro.product.vendor.marketname",
    "ro.product.market_name",
    "ro.system.product.marketname",
)


class Device:
    def __init__(self, client: AdbClient, serial: str, meta: dict | None = None):
        self.client = client
        self.serial = serial
        self.meta = meta or {}
        self.model = ""
        self.market_name = ""
        self.brand = ""
        self.android = ""
        self.sdk = 0
        self._root: bool | None = None
        self._pkg_cache: dict[str, dict] = {}

    # ---------------------------------------------------------------- 基础信息
    def load_props(self) -> "Device":
        script = "; ".join(
            [
                "getprop ro.product.model",
                "getprop ro.product.brand",
                "getprop ro.build.version.release",
                "getprop ro.build.version.sdk",
            ]
        )
        out = self.client.shell(self.serial, script, timeout=30)
        lines = [ln.strip() for ln in out.splitlines()]
        while len(lines) < 4:
            lines.append("")
        self.model = lines[0]
        self.brand = lines[1]
        self.android = lines[2]
        self.sdk = _to_int(lines[3])
        self.market_name = self._read_market_name()
        return self

    def _read_market_name(self) -> str:
        """读取厂商写入的营销机型名，例如 OPPO K10 5G。读不到就返回空串。"""
        keys = " ".join(MARKET_NAME_PROPS)
        script = (
            f"for k in {keys}; do "
            'v=$(getprop "$k"); '
            'if [ -n "$v" ]; then echo "$k=$v"; fi; '
            "done"
        )
        try:
            out = self.client.shell(self.serial, script, timeout=30)
        except AdbError:
            return ""
        for raw in out.splitlines():
            key, _, value = raw.strip().partition("=")
            value = value.strip()
            if value and value.lower() not in ("unknown", "null", "0"):
                return value
        return ""

    @property
    def display_model(self) -> str:
        """优先营销名称，退回型号代码。"""
        return self.market_name or self.model or "—"

    @property
    def title(self) -> str:
        if self.market_name:
            if self.brand and not self.market_name.upper().startswith(self.brand.upper()):
                return f"{self.brand} {self.market_name}"
            return self.market_name
        name = " ".join(x for x in (self.brand, self.model) if x).strip()
        return name or self.serial

    def has_root(self) -> bool:
        if self._root is not None:
            return self._root
        probes = ["su -c id", "su 0 id", 'su -c "id"']
        for cmd in probes:
            try:
                out = self.client.shell(self.serial, cmd, timeout=15)
            except AdbError:
                continue
            if "uid=0" in out:
                self._root = True
                return True
        self._root = False
        return False

    # ---------------------------------------------------------------- 文件系统
    def path_exists(self, remote: str) -> bool:
        out = self.client.shell(
            self.serial, f"[ -e {shq(remote)} ] && echo 1 || echo 0", timeout=20
        )
        return out.strip().endswith("1")

    def is_dir(self, remote: str) -> bool:
        out = self.client.shell(
            self.serial, f"[ -d {shq(remote)} ] && echo 1 || echo 0", timeout=20
        )
        return out.strip().endswith("1")

    def mtime(self, remote: str) -> int:
        out = self.client.shell(
            self.serial, f"stat -c %Y {shq(remote)} 2>/dev/null", timeout=20
        )
        return _to_int(out)

    def dir_size_kb(self, remote: str) -> int:
        out = self.client.shell(
            self.serial, f"du -sk {shq(remote)} 2>/dev/null | cut -f1", timeout=120
        )
        return _to_int(out)

    def list_dir(self, remote: str) -> list[str]:
        out = self.client.shell(
            self.serial, f"ls -1 {shq(remote)} 2>/dev/null", timeout=60
        )
        return [ln.strip() for ln in out.splitlines() if ln.strip()]

    def remove(self, remote: str) -> None:
        self.client.shell(self.serial, f"rm -rf {shq(remote)}", timeout=60)

    def mkdir(self, remote: str) -> None:
        self.client.shell(self.serial, f"mkdir -p {shq(remote)}", timeout=30)

    # ---------------------------------------------------------------- 应用枚举
    def list_third_party(self) -> list[dict]:
        """返回 [{package, apk_path, install_dir}]，只含第三方应用。"""
        out = self.client.shell(self.serial, "pm list packages -3 -f", timeout=120)
        apps: dict[str, dict] = {}
        for raw in out.splitlines():
            line = raw.strip()
            if not line.startswith("package:"):
                continue
            body = line[len("package:") :]
            if "=" not in body:
                continue
            apk_path, package = body.rsplit("=", 1)
            package = package.strip()
            if not package:
                continue
            prev = apps.get(package)
            if prev is None or apk_path.endswith("/base.apk"):
                apps[package] = {
                    "package": package,
                    "apk_path": apk_path,
                    "install_dir": str(Path(apk_path).parent).replace("\\", "/"),
                }
        return sorted(apps.values(), key=lambda x: x["package"])

    def external_info(self, packages: list[str], chunk: int = 25) -> dict[str, dict]:
        """批量查询 /sdcard/Android/data/<pkg> 是否存在、大小、最后修改时间。

        走一次 shell 往返，避免每个包都单独发命令。
        """
        result: dict[str, dict] = {}
        for start in range(0, len(packages), chunk):
            group = packages[start : start + chunk]
            lines = ["for p in " + " ".join(shq(p) for p in group) + "; do"]
            lines.append('  d="/sdcard/Android/data/$p"')
            lines.append('  if [ -d "$d" ]; then')
            lines.append(
                '    echo "$p|ok|$(stat -c %Y "$d" 2>/dev/null)|$(du -sk "$d" 2>/dev/null | cut -f1)"'
            )
            lines.append("  else")
            lines.append('    echo "$p|none|-|-"')
            lines.append("  fi")
            lines.append("done")
            script = "\n".join(lines)
            out = self.client.shell(self.serial, script, timeout=180)
            for raw in out.splitlines():
                parts = raw.strip().split("|")
                if len(parts) < 4:
                    continue
                pkg, state, mt, kb = parts[0], parts[1], parts[2], parts[3]
                result[pkg] = {
                    "has_external": state == "ok",
                    "mtime": _to_int(mt),
                    "size_kb": _to_int(kb),
                }
        for pkg in packages:
            result.setdefault(
                pkg, {"has_external": False, "mtime": 0, "size_kb": 0}
            )
        return result

    def libs_of(self, install_dirs: dict[str, str], chunk: int = 20) -> dict[str, list[str]]:
        """批量列出安装目录下的 native so，用于判断游戏引擎。"""
        result: dict[str, list[str]] = {}
        items = list(install_dirs.items())
        for start in range(0, len(items), chunk):
            group = items[start : start + chunk]
            lines: list[str] = []
            for pkg, directory in group:
                lines.append(f"echo '@@{pkg}'")
                lines.append(f"ls {shq(directory + '/lib/arm64')} 2>/dev/null")
                lines.append(f"ls {shq(directory + '/lib/arm')} 2>/dev/null")
            out = self.client.shell(self.serial, "\n".join(lines), timeout=180)
            current = ""
            for raw in out.splitlines():
                line = raw.strip()
                if line.startswith("@@"):
                    current = line[2:]
                    result.setdefault(current, [])
                elif current and line:
                    result[current].append(line)
        return result

    def external_layout(
        self, packages: list[str], chunk: int = 15
    ) -> dict[str, dict]:
        """看外部目录的顶层结构，判断里面是存档还是引擎运行数据。

        只读 ls，不拉文件，用于给"能不能提取存档"一个更靠谱的判断。
        """
        result: dict[str, dict] = {}
        for start in range(0, len(packages), chunk):
            group = packages[start : start + chunk]
            lines: list[str] = []
            for pkg in group:
                base = "/sdcard/Android/data/" + pkg
                lines.append(f"echo '@@{pkg}'")
                lines.append(f"ls -1 {shq(base)} 2>/dev/null | head -20")
                lines.append('echo "#files"')
                lines.append(f"ls -1 {shq(base + '/files')} 2>/dev/null | head -20")
                lines.append('echo "#end"')
            out = self.client.shell(self.serial, "\n".join(lines), timeout=300)

            current = ""
            section = "top"
            for raw in out.splitlines():
                line = raw.strip()
                if line.startswith("@@"):
                    current = line[2:].strip()
                    result[current] = {"top": [], "files": []}
                    section = "top"
                elif line == "#files":
                    section = "files"
                elif line == "#end":
                    section = "top"
                elif current and line:
                    result[current][section].append(line)
        return result

    def package_info(self, package: str, chunk_size: int = 1) -> dict:
        if package in self._pkg_cache:
            return self._pkg_cache[package]
        out = self.client.shell(
            self.serial, f"dumpsys package {shq(package)}", timeout=90
        )
        info = {
            "version_name": "",
            "version_code": 0,
            "first_install": "",
            "last_update": "",
        }
        m = re.search(r"versionName=(\S+)", out)
        if m:
            info["version_name"] = m.group(1)
        m = re.search(r"versionCode=(\d+)", out)
        if m:
            info["version_code"] = int(m.group(1))
        m = re.search(r"firstInstallTime=(.+)", out)
        if m:
            info["first_install"] = m.group(1).strip()
        m = re.search(r"lastUpdateTime=(.+)", out)
        if m:
            info["last_update"] = m.group(1).strip()
        self._pkg_cache[package] = info
        return info

    def android_data_root(self, package: str) -> str:
        return f"/sdcard/Android/data/{package}"
