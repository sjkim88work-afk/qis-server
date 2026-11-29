"""PostgreSQL 시험 준비.

환경변수 QIS_TEST_PG_URL (예: postgresql://qis_app:비밀번호@localhost:5432/qis_test) 이 있을 때만 동작한다.
  · pg_url 픽스처: 시험마다 새 스키마(빈 DB와 같음)를 만들어 그 주소를 주고, 끝나면 지운다
  · QIS_TEST_ON_PG=1 을 함께 주면, 기존 API 시험(Config() 를 쓰는 시험)이 SQLite 대신 그 스키마에서 돈다
      QIS_TEST_ON_PG=1 python -m pytest -q tests/test_api.py tests/test_security.py tests/test_review_fixes.py tests/test_telegram.py tests/test_rules.py tests/test_relational.py tests/test_v1.py
없으면 PostgreSQL 시험은 건너뛴다 (기본 SQLite 시험은 그대로).
"""
import os
import uuid

import pytest

PG_URL = os.environ.get("QIS_TEST_PG_URL", "")
ON_PG = bool(PG_URL) and os.environ.get("QIS_TEST_ON_PG") == "1"


def _schema_url(schema: str) -> str:
    return f"{PG_URL}{'&' if '?' in PG_URL else '?'}options=-csearch_path%3D{schema}"


@pytest.fixture()
def pg_url():
    if not PG_URL:
        pytest.skip("QIS_TEST_PG_URL 이 없어 PostgreSQL 시험을 건너뜀")
    import psycopg
    schema = "t_" + uuid.uuid4().hex[:16]
    with psycopg.connect(PG_URL, autocommit=True) as con:
        con.execute(f"CREATE SCHEMA {schema}")
    try:
        yield _schema_url(schema)
    finally:
        with psycopg.connect(PG_URL, autocommit=True) as con:
            con.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture(autouse=True)
def _config_on_pg(request, monkeypatch):
    """QIS_TEST_ON_PG=1 일 때: Config() 의 db_url 기본값을 시험용 스키마로 바꿔 기존 시험을 PostgreSQL에서 돌린다."""
    if not ON_PG:
        yield
        return
    from qis.config import Config
    url = request.getfixturevalue("pg_url")
    orig = Config.__init__

    def init(self, *a, **kw):
        orig(self, *a, **kw)
        if not kw.get("db_url"):
            self.db_url = url
    monkeypatch.setattr(Config, "__init__", init)
    yield


def pytest_collection_modifyitems(config, items):
    """복원 명령(python -m qis restore)은 SQLite 파일 전용 — PostgreSQL에서 돌릴 때는 건너뜀 (복원은 pg_restore)."""
    if not ON_PG:
        return
    for it in items:
        if it.name.startswith("test_restore_"):
            it.add_marker(pytest.mark.skip(reason="SQLite 전용 복원 시험"))
