"""核心数据结构。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GameCandidate:
    package: str
    apk_path: str = ""
    install_dir: str = ""
    display_name: str = ""
    version_name: str = ""
    has_external: bool = False
    external_path: str = ""
    external_mtime: int = 0
    external_size_kb: int = 0
    engines: list[str] = field(default_factory=list)
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    non_game: bool = False
    capability: str = ""

    @property
    def confidence(self) -> str:
        if self.non_game:
            return "低"
        if self.score >= 60:
            return "高"
        if self.score >= 35:
            return "中"
        return "低"

    @property
    def likely_game(self) -> bool:
        """用于界面上的「只看疑似游戏」筛选。"""
        if self.non_game:
            return False
        return self.score >= 35 or bool(self.engines)

    @property
    def title(self) -> str:
        return self.display_name or self.package

    @property
    def extractable(self) -> str:
        """免 root 场景下这个游戏当前是否拿得到存档。"""
        if self.capability:
            return self.capability
        return "可提取" if self.has_external else "无外部目录"


@dataclass
class SavePath:
    remote: str            # 设备上的绝对路径
    label: str = ""
    kind: str = "dir"      # dir / file
    requires_root: bool = False
    source: str = "manual" # heuristic / diff / manual / preset
    confidence: str = "中"
    note: str = ""

    @property
    def relative(self) -> str:
        return self.remote


@dataclass
class FileEntry:
    size: int = 0
    mtime: int = 0
    sha1: str = ""


@dataclass
class Snapshot:
    root: str
    files: dict[str, FileEntry] = field(default_factory=dict)
    method: str = "full"          # full = 拉取后哈希；meta = 只读元信息
    local_dir: str = ""

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files.values())

    @property
    def file_count(self) -> int:
        return len(self.files)


@dataclass
class DiffResult:
    added: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)

    @property
    def changed(self) -> list[str]:
        return list(dict.fromkeys(self.added + self.modified + self.deleted))

    @property
    def is_empty(self) -> bool:
        return not (self.added or self.modified or self.deleted)


@dataclass
class BackupEntry:
    remote: str
    kind: str
    requires_root: bool
    index: int


@dataclass
class BackupRecord:
    id: str
    package: str
    display_name: str
    version_name: str
    device_title: str
    android_version: str
    created_at: str
    size_bytes: int
    file_count: int
    note: str
    zip_path: str
    sha256: str
