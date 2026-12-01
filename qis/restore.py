"""복원: python -m qis restore <백업 DB 파일>

  1. QIS 가 켜져 있으면 멈춤 (켜진 채로 바꾸면 DB가 손상될 수 있음)
  2. 백업 파일 검사 — 무결성 · 스키마 · 건수
  3. 지금 DB(qis.db · qis.db-wal · qis.db-shm)를 data/restore_before_<시각>/ 로 옮겨 보관 (지우지 않음)
  4. 백업을 qis.db 로 복사하고 다시 열어 확인
  5. 백업 폴더의 files/ 에서 지금 없는 첨부만 채움 (있는 첨부는 덮어쓰지 않음)
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .db import SqliteDB, opened, parse_db_url


class RestoreError(Exception):
    pass


def server_running(cfg) -> bool:
    """이 PC 의 설정 포트에 무언가 떠 있는지 (QIS 가 켜져 있으면 DB 를 바꾸면 안 됨)."""
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", int(cfg.port))) == 0


def check(cfg, src: Path) -> dict:
    kind, _ = parse_db_url(cfg)
    if kind != "sqlite":
        raise RestoreError("이 명령은 SQLite DB만 복원합니다 — PostgreSQL은 QIS 를 끈 뒤 "
                           "pg_restore --clean --if-exists --no-owner -d <DB 주소> backup/db/qis_….dump 로 복원하세요")
    src = Path(src)
    if not src.is_file():
        raise RestoreError(f"백업 파일이 없습니다: {src}")
    try:
        info = SqliteDB.inspect_file(src)
    except ValueError as e:
        raise RestoreError(str(e)) from e
    if info["integrity"] != "ok":
        raise RestoreError(f"백업 파일이 손상됐습니다 (integrity_check: {info['integrity']})")
    return info


def keep_dir(cfg) -> Path:
    """지금 DB 를 보관할 폴더 — data/restore_before_<시각>/ (복원 · 바꾸기 가져오기가 같이 씀)."""
    return cfg.data_dir / f"restore_before_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def fill_files(cfg, src_files: Path) -> int:
    """src_files 폴더의 첨부 중 지금 없는 것만 채움 (있는 첨부는 덮어쓰지 않음)."""
    filled = 0
    if src_files.is_dir():
        for p in src_files.rglob("*.json"):
            q = cfg.files_dir / p.relative_to(src_files)
            if not q.exists():
                q.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, q)
                filled += 1
    return filled


def restore(cfg, src: Path, *, check_server=True) -> dict:
    info = check(cfg, src)
    if check_server and server_running(cfg):
        raise RestoreError(f"QIS 가 켜져 있습니다 ({cfg.port}번 포트). QIS 를 끄거나 서버를 Ctrl+C 로 멈춘 뒤 다시 실행하세요")
    _, dest = parse_db_url(cfg)
    dest = Path(dest)
    keep = keep_dir(cfg)
    moved = SqliteDB.replace_file(Path(src), dest, keep)
    with opened(cfg) as db:                 # 다시 열어 스키마 확인 · 적용
        after = {"seq": db.seq(), "schema": db.schema_version()}
    after_info = SqliteDB.inspect_file(dest)
    if after_info["records"] != info["records"]:
        raise RestoreError("복원한 DB의 건수가 백업과 다릅니다 — 보관 폴더의 원래 DB로 되돌리세요: " + str(keep))
    filled = fill_files(cfg, Path(src).resolve().parent.parent / "files")     # backup/db/x.sqlite → backup/files
    return {**info, **after, "kept": str(keep) if moved else "", "moved": moved, "files_filled": filled}
