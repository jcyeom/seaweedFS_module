"""SQLite 기반 파일 메타 스토어 (카테고리/태그/업로더 영속 + 태그 검색).

filer listing이 존재/크기의 원천이며, 이 스토어는 태그·업로더 등 파생/사용자 메타를
영속화한다. 동기 sqlite3 API를 async 핸들러에서 `asyncio.to_thread`로 감싸 호출한다.
"""

import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..models import AppConfig, FileEntry

_lock = threading.RLock()
_conn: Optional[sqlite3.Connection] = None
_db_path: Optional[str] = None

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
  folder TEXT NOT NULL,
  name   TEXT NOT NULL,
  size   INTEGER NOT NULL DEFAULT 0,
  category TEXT,
  first_seen_at TEXT,
  uploaded_by   TEXT,
  PRIMARY KEY (folder, name)
);
CREATE TABLE IF NOT EXISTS file_tags (
  folder TEXT NOT NULL,
  name   TEXT NOT NULL,
  tag    TEXT NOT NULL,
  PRIMARY KEY (folder, name, tag)
);
CREATE INDEX IF NOT EXISTS ix_file_tags_tag ON file_tags(tag);
"""


def resolve_db_path(cfg: AppConfig) -> str:
    """DB 경로 결정: SWM_DB_PATH env > cfg.db_path > config 옆 swm_meta.db."""
    env = os.environ.get("SWM_DB_PATH")
    if env:
        return env
    if cfg.db_path:
        return cfg.db_path
    from ..config import CONFIG_PATH
    return str(Path(CONFIG_PATH).resolve().parent / "swm_meta.db")


def init_db(path: str) -> None:
    """스키마 생성 및 커넥션 초기화(멀티스레드 접근 허용)."""
    global _conn, _db_path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = sqlite3.connect(path, check_same_thread=False)
        # 파일 DB에서 쓰기 경합/잠금 대기를 완화(:memory:는 WAL 미지원이라 무시).
        if path != ":memory:":
            _conn.execute("PRAGMA journal_mode=WAL")
        _conn.execute("PRAGMA busy_timeout=5000")
        _conn.executescript(_SCHEMA)
        _conn.commit()
        _db_path = path


def _require_conn() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("meta_store가 초기화되지 않았습니다. init_db()를 먼저 호출하세요.")
    return _conn


def reset() -> None:
    """테스트용: 커넥션 종료 및 상태 초기화."""
    global _conn, _db_path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        _db_path = None


def upsert_files(folder: str, entries: Iterable[FileEntry]) -> None:
    """listing 동기화. size/category 갱신, first_seen_at은 최초 1회만.
    태그/uploaded_by는 보존한다."""
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _lock:
        conn = _require_conn()
        conn.executemany(
            """
            INSERT INTO files (folder, name, size, category, first_seen_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(folder, name) DO UPDATE SET
              size = excluded.size,
              category = excluded.category,
              first_seen_at = COALESCE(files.first_seen_at, excluded.first_seen_at)
            """,
            [(folder, e.name, e.size, e.category, now) for e in entries],
        )
        conn.commit()


def set_tags(folder: str, name: str, tags: List[str]) -> List[str]:
    """파일 태그를 치환하고 정규화된 목록을 반환."""
    norm = sorted({t.strip() for t in tags if t and t.strip()})
    with _lock:
        conn = _require_conn()
        # 파일 행이 없으면(아직 listing 전) 최소 행을 만들어 둔다.
        conn.execute(
            "INSERT OR IGNORE INTO files (folder, name) VALUES (?, ?)", (folder, name)
        )
        conn.execute("DELETE FROM file_tags WHERE folder = ? AND name = ?", (folder, name))
        conn.executemany(
            "INSERT OR IGNORE INTO file_tags (folder, name, tag) VALUES (?, ?, ?)",
            [(folder, name, t) for t in norm],
        )
        conn.commit()
    return norm


def get_tags_map(folder: str, names: Iterable[str]) -> Dict[str, List[str]]:
    """name → 정렬된 태그 목록. 태그 없는 파일은 결과에서 생략."""
    name_list = list(names)
    if not name_list:
        return {}
    out: Dict[str, List[str]] = {}
    with _lock:
        conn = _require_conn()
        # IN 절 파라미터 바인딩(청크로 나눠 SQLite 변수 한도 회피)
        for i in range(0, len(name_list), 500):
            chunk = name_list[i:i + 500]
            q = "SELECT name, tag FROM file_tags WHERE folder = ? AND name IN (%s)" % (
                ",".join("?" * len(chunk))
            )
            for name, tag in conn.execute(q, (folder, *chunk)):
                out.setdefault(name, []).append(tag)
    for name in out:
        out[name].sort()
    return out


def names_with_tag(folder: str, tag: str) -> Set[str]:
    with _lock:
        conn = _require_conn()
        rows = conn.execute(
            "SELECT name FROM file_tags WHERE folder = ? AND tag = ?", (folder, tag)
        ).fetchall()
    return {r[0] for r in rows}


def mark_uploaded(folder: str, names: Iterable[str], uploaded_by: str) -> None:
    """업로드 완료 파일의 업로더 기록(best-effort)."""
    with _lock:
        conn = _require_conn()
        for name in names:
            conn.execute(
                "INSERT INTO files (folder, name, uploaded_by) VALUES (?, ?, ?) "
                "ON CONFLICT(folder, name) DO UPDATE SET uploaded_by = excluded.uploaded_by",
                (folder, name, uploaded_by),
            )
        conn.commit()


def get_meta(folder: str, name: str) -> Optional[Tuple[int, Optional[str], Optional[str], Optional[str]]]:
    """(size, category, first_seen_at, uploaded_by) 또는 None."""
    with _lock:
        conn = _require_conn()
        row = conn.execute(
            "SELECT size, category, first_seen_at, uploaded_by FROM files "
            "WHERE folder = ? AND name = ?",
            (folder, name),
        ).fetchone()
    return tuple(row) if row else None
