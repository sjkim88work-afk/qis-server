"""스키마 3 — 연동용 열쇠(API 키) 표 (SQLite · PostgreSQL 공통 SQL).

다른 시스템이 /api/v1 을 읽을 때 쓰는 열쇠. 열쇠 자체는 저장하지 않고 SHA-256 값만 둔다 (qis/apikeys.py).
"""

SCHEMA_3 = """
CREATE TABLE IF NOT EXISTS api_keys (
  id TEXT PRIMARY KEY,                 -- 열쇠 앞부분에 보이는 짧은 이름표 (목록 · 폐기할 때 씀)
  name TEXT NOT NULL,                  -- 어디에 쓰는 열쇠인지 (예: Power BI)
  key_hash TEXT NOT NULL UNIQUE,
  created_at TEXT, created_by TEXT,
  last_used TEXT, revoked_at TEXT
);
"""
