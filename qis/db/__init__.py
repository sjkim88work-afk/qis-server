"""DB 선택 — 설정 db_url 하나로 정한다.

  db_url 비움              → SQLite, 데이터 폴더의 qis.db (기본)
  sqlite:///경로/qis.db    → SQLite, 그 파일 (상대 경로는 데이터 폴더 기준)
  postgresql://사용자:비밀번호@서버:5432/DB이름 → PostgreSQL (qis/db/postgres.py)
                             비밀번호를 설정 파일에 두지 않으려면 환경변수 QIS_DB_URL 로 넘긴다

다른 모듈은 open_db(cfg) 로 받은 Database 만 쓴다 (규칙은 base.py).
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

from .base import Database, now
from .sqlite import SqliteDB

DB = Database   # 형식 표시용 별칭 (예: def f(db: DB))

__all__ = ["DB", "Database", "SqliteDB", "DBConfigError", "now", "open_db", "opened", "db_ready", "parse_db_url"]


class DBConfigError(Exception):
    pass


def parse_db_url(cfg) -> tuple[str, object]:
    """(종류, 대상) — sqlite 면 파일 경로, postgresql 이면 접속 주소."""
    url = (getattr(cfg, "db_url", "") or "").strip()
    if not url or url in ("sqlite", "sqlite://", "sqlite:///"):
        return "sqlite", cfg.db_path
    if url.startswith("sqlite:///"):
        p = Path(url[len("sqlite:///"):])
        return "sqlite", p if p.is_absolute() else (cfg.data_dir / p)
    if url.startswith(("postgresql://", "postgres://")):
        return "postgresql", url
    raise DBConfigError(f"db_url 형식을 알 수 없습니다: {url} — 비워 두면 SQLite(qis.db)를 씁니다")


def open_db(cfg) -> Database:
    kind, target = parse_db_url(cfg)
    if kind == "sqlite":
        return SqliteDB(target)
    from .postgres import PostgresDB   # psycopg 는 PostgreSQL을 쓸 때만 필요
    return PostgresDB(target)


@contextmanager
def opened(cfg):
    """열고 · 쓰고 · 닫기: with opened(cfg) as db:"""
    db = open_db(cfg)
    try:
        yield db
    finally:
        db.close()


def db_ready(cfg) -> bool:
    """만들어진 DB가 있는지 — 시작 전 확인용."""
    kind, target = parse_db_url(cfg)
    if kind == "sqlite":
        return Path(target).exists()
    with opened(cfg) as db:   # PostgreSQL: 접속해서 사용자가 있는지 확인 (접속 오류는 DBConfigError 로 안내)
        return db.q1("SELECT COUNT(*) n FROM users")["n"] > 0
