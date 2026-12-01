"""QIS 서버 설정.

설정은 아래 순서로 읽는다 (뒤가 앞을 덮어씀).
  1. 기본값
  2. 데이터 폴더의 qis.json (python -m qis init 이 만든다)
  3. 환경변수 QIS_<항목 대문자>  (예: QIS_PORT=8443)
데이터 폴더는 환경변수 QIS_DATA_DIR 또는 실행 위치의 ./data
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("QIS_DATA_DIR", "data")).resolve())
    port: int = 8080               # 127.0.0.1 에만 엶 (혼자 쓰는 프로그램)
    # DB — 비우면 SQLite(데이터 폴더의 qis.db). 형식은 qis/db/__init__.py 참고
    db_url: str = ""
    # 백업 — 비우면 data_dir/backup. 다른 디스크 · 클라우드 동기화 폴더 권장
    backup_dir: str = ""
    backup_keep: int = 30          # 날짜별 DB 백업 보관 개수
    backup_hour: int = 2           # 매일 이 시각 이후 첫 확인 때 백업
    max_record_mb: float = 5.0     # 기록 1건 최대 크기 (BOM은 별도)
    max_bom_mb: float = 60.0
    max_file_mb: float = 30.0      # 첨부 1개 최대 크기 (base64 포함)
    max_request_mb: float = 100.0  # 요청 1건 최대 크기 (저장 · 첨부 묶음). 관리자 가져오기는 제한 없음
    company: str = ""
    # 업무 규칙 확인 (qis/rules) — warn: 저장하고 알림 · enforce: 맞지 않으면 거부, 겹친 새 문서번호는 서버가 다시 매김 · off
    rules_mode: str = "warn"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "qis.db"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def backup_path(self) -> Path:
        return Path(self.backup_dir).resolve() if self.backup_dir else self.data_dir / "backup"

    def save(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        d = asdict(self)
        d.pop("data_dir")
        (self.data_dir / "qis.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def load_config(data_dir: str | Path | None = None) -> Config:
    cfg = Config()
    if data_dir:
        cfg.data_dir = Path(data_dir).resolve()
    f = cfg.data_dir / "qis.json"
    if f.exists():
        for k, v in json.loads(f.read_text(encoding="utf-8")).items():
            if hasattr(cfg, k) and k != "data_dir":
                setattr(cfg, k, v)
    for k in list(Config.__dataclass_fields__):
        env = os.environ.get("QIS_" + k.upper())
        if env is None or k == "data_dir":
            continue
        cur = getattr(cfg, k)
        if isinstance(cur, bool):
            setattr(cfg, k, env.strip().lower() in ("1", "true", "yes", "on"))
        else:
            setattr(cfg, k, type(cur)(env) if not isinstance(cur, Path) else Path(env))
    return cfg
