"""SQLite 存储层：游戏配置、备份索引、恢复日志。"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    package    TEXT PRIMARY KEY,
    alias      TEXT DEFAULT '',
    save_paths TEXT DEFAULT '[]',
    engines    TEXT DEFAULT '[]',
    updated_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS backups (
    id             TEXT PRIMARY KEY,
    package        TEXT NOT NULL,
    display_name   TEXT DEFAULT '',
    version_name   TEXT DEFAULT '',
    device_title   TEXT DEFAULT '',
    android_version TEXT DEFAULT '',
    created_at     TEXT DEFAULT '',
    size_bytes     INTEGER DEFAULT 0,
    file_count     INTEGER DEFAULT 0,
    note           TEXT DEFAULT '',
    zip_path       TEXT DEFAULT '',
    sha256         TEXT DEFAULT '',
    manifest       TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS restores (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    backup_id  TEXT DEFAULT '',
    package    TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    status     TEXT DEFAULT '',
    detail     TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_backups_package ON backups(package);
"""


class Storage:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=20)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    # ------------------------------------------------------------------ 游戏
    def upsert_game(
        self,
        package: str,
        alias: str | None = None,
        save_paths: list[dict] | None = None,
        engines: list[str] | None = None,
        updated_at: str = "",
    ) -> None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT alias, save_paths, engines FROM games WHERE package=?",
                (package,),
            ).fetchone()
            cur_alias = row["alias"] if row else ""
            cur_paths = row["save_paths"] if row else "[]"
            cur_engines = row["engines"] if row else "[]"
            conn.execute(
                """
                INSERT INTO games(package, alias, save_paths, engines, updated_at)
                VALUES(?,?,?,?,?)
                ON CONFLICT(package) DO UPDATE SET
                    alias=excluded.alias,
                    save_paths=excluded.save_paths,
                    engines=excluded.engines,
                    updated_at=excluded.updated_at
                """,
                (
                    package,
                    alias if alias is not None else cur_alias,
                    json.dumps(save_paths, ensure_ascii=False)
                    if save_paths is not None
                    else cur_paths,
                    json.dumps(engines, ensure_ascii=False)
                    if engines is not None
                    else cur_engines,
                    updated_at,
                ),
            )

    def get_game(self, package: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM games WHERE package=?", (package,)
            ).fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["save_paths"] = json.loads(data.get("save_paths") or "[]")
        except Exception:
            data["save_paths"] = []
        try:
            data["engines"] = json.loads(data.get("engines") or "[]")
        except Exception:
            data["engines"] = []
        return data

    def list_game_aliases(self) -> dict[str, str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT package, alias FROM games").fetchall()
        return {r["package"]: (r["alias"] or "") for r in rows}

    # ------------------------------------------------------------------ 备份
    def add_backup(self, record: dict) -> None:
        fields = [
            "id",
            "package",
            "display_name",
            "version_name",
            "device_title",
            "android_version",
            "created_at",
            "size_bytes",
            "file_count",
            "note",
            "zip_path",
            "sha256",
            "manifest",
        ]
        values = [record.get(f, "") for f in fields]
        with self._connect() as conn:
            conn.execute(
                f"INSERT OR REPLACE INTO backups({','.join(fields)}) "
                f"VALUES({','.join('?' for _ in fields)})",
                values,
            )

    def list_backups(self, package: str | None = None) -> list[dict]:
        sql = "SELECT * FROM backups"
        params: tuple = ()
        if package:
            sql += " WHERE package=?"
            params = (package,)
        sql += " ORDER BY created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_backup(self, backup_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM backups WHERE id=?", (backup_id,)
            ).fetchone()
        return dict(row) if row else None

    def delete_backup(self, backup_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM backups WHERE id=?", (backup_id,))

    # ------------------------------------------------------------------ 日志
    def add_restore(
        self, backup_id: str, package: str, created_at: str, status: str, detail: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO restores(backup_id, package, created_at, status, detail) "
                "VALUES(?,?,?,?,?)",
                (backup_id, package, created_at, status, detail),
            )

    def list_restores(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM restores ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]
