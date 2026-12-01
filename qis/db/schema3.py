"""스키마 3 — 연동용 열쇠(API 키) 표 (SQLite · PostgreSQL 공통 SQL).

연동용 열쇠 표 — v5 부터 쓰지 않지만 기존 DB 와 맞추기 위해 표는 그대로 만든다 (비어 있음).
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
