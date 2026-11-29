"""PostgreSQL 구현 시험 — QIS_TEST_PG_URL 이 있을 때만 (없으면 건너뜀. 준비는 conftest.py)

· 스키마 · 순번 · 자동 번호 · 아이디 대소문자 무시 · 변경 이력 보호 (SQLite 와 같은 동작)
· 쓰기 묶음: 실패하면 전부 취소
· 저장 · 동시 수정 합치기 · 번호 중복 알림 · 이력 찾기가 PostgreSQL에서도 같은 결과
· DB 옮기기(copydb): SQLite → PostgreSQL → SQLite 로 돌아와도 내용이 같음
· 백업(pg_dump) 파일이 만들어지고 읽을 수 있음
"""
import json
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from qis.__main__ import main
from qis.app import create_app
from qis.auth import Auth, AuthError
from qis.config import Config
from qis.db import DBConfigError, open_db
from qis.db.copy import CopyError, copy_db, counts
from qis.store import Store

H = {"X-QIS": "1"}


def cfg_at(tmp_path, url="", name="data"):
    c = Config()
    c.data_dir = tmp_path / name
    c.data_dir.mkdir(parents=True, exist_ok=True)
    c.backup_dir = str(tmp_path / (name + "_bk"))
    c.db_url = url
    return c


@pytest.fixture()
def pg(tmp_path, pg_url):
    cfg = cfg_at(tmp_path, pg_url)
    db = open_db(cfg)
    yield db, cfg
    db.close()


def test_new_db(pg):
    db, _ = pg
    assert db.kind == "postgresql" and db.schema_version() == 3 and db.seq() == 0 and db.get_meta("created")
    assert "qis_test_pw" not in db.describe()          # 비밀번호는 표시하지 않음
    with db.tx() as c:
        assert db.next_seq(c) == 1
    assert db.seq() == 1
    db.migrate()                                       # 다시 실행해도 그대로
    assert db.schema_version() == 3 and db.seq() == 1


def test_username_case_insensitive_and_ids(pg):
    db, cfg = pg
    a = Auth(db, cfg)
    u = a.create_user("Admin", "관리자", "admin", "Qadm2026x", must_change=False)
    assert isinstance(u["id"], int)
    with pytest.raises(AuthError):
        a.create_user("ADMIN", "다른 사람", "editor", "Editor1234")
    import psycopg
    with pytest.raises(psycopg.errors.UniqueViolation):   # 프로그램 확인을 건너뛰어도 DB가 막음
        db.x("INSERT INTO users(username,name,role,pw_hash) VALUES('aDMIN','x','viewer','x')")
    u2 = a.create_user("kim", "김작성", "editor", "Editor1234")
    assert u2["id"] > u["id"]
    assert a.login("admin", "Qadm2026x", ip="1.1.1.1", ua="t")


def test_audit_is_append_only(pg):
    db, _ = pg
    import psycopg
    with db.tx() as c:
        db.audit(c, action="test", label="가")
    for sql in ("UPDATE audit SET label='x'", "DELETE FROM audit", "TRUNCATE audit"):
        with pytest.raises(psycopg.Error, match="append-only"):
            db.x(sql)
    assert db.q1("SELECT label FROM audit")["label"] == "가"


def test_tx_rolls_back(pg):
    db, _ = pg
    with pytest.raises(ZeroDivisionError):
        with db.tx() as c:
            db.next_seq(c)
            c.execute("INSERT INTO records(coll,id,seq,data) VALUES('defects','d1',1,'{}')")
            1 / 0
    assert db.seq() == 0 and db.q1("SELECT COUNT(*) n FROM records")["n"] == 0
    with db.tx() as c:                                  # 실패 뒤에도 다음 묶음이 정상
        assert db.next_seq(c) == 1


def test_json_text_and_percent(pg):
    db, _ = pg
    db.x("INSERT INTO records(coll,id,seq,data) VALUES(?,?,?,?)", ("ncrs", "n1", 1, json.dumps({"no": "NCR-26-001", "t": "100% 선별"}, ensure_ascii=False)))
    r = db.q1(f"SELECT {db.json_text('data', 'no')} AS no FROM records WHERE data LIKE ?", ("%100% 선별%",))
    assert r["no"] == "NCR-26-001"
    assert db.q1("SELECT COUNT(*) n FROM records WHERE data LIKE '%선별%'")["n"] == 1   # SQL 안의 % 글자
    with pytest.raises(ValueError):
        db.json_text("data", "no') OR 1=1 --")


def test_reconnects_after_connection_loss(pg):
    db, _ = pg
    db.conn.close()                                     # 연결이 닫힌 상황
    assert db.seq() == 0
    # DB 서버 쪽에서 연결을 끊은 상황 (DB 서버 재시작과 같음)
    import psycopg
    from conftest import PG_URL
    pid = db.q1("SELECT pg_backend_pid() AS p")["p"]
    with psycopg.connect(PG_URL, autocommit=True) as other:
        assert other.execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone()[0]
    with db.tx() as c:
        assert db.next_seq(c) == 1
    assert db.seq() == 1


def test_bad_address_gives_message(tmp_path):
    pytest.importorskip("psycopg")
    c = cfg_at(tmp_path, "postgresql://nobody:x@127.0.0.1:1/none?connect_timeout=2")
    with pytest.raises(DBConfigError, match="연결할 수 없습니다"):
        open_db(c)
    (c.data_dir / "qis.json").write_text(json.dumps({"db_url": c.db_url}), encoding="utf-8")
    assert main(["--data", str(c.data_dir), "backup"]) == 1


def _users(db, cfg):
    a = Auth(db, cfg)
    a.create_user("admin", "관리자", "admin", "Qadm2026x", must_change=False)
    a.create_user("kim", "김작성", "editor", "Editor1234", must_change=False)
    a.create_user("lee", "이조회", "viewer", "Viewer1234", must_change=False)
    return {u["username"]: dict(db.q1("SELECT * FROM users WHERE id=?", (u["id"],))) for u in a.list_users()}


def test_store_sync_merge_and_history(pg):
    db, cfg = pg
    us = _users(db, cfg)
    st = Store(db, cfg)
    r = st.sync(us["kim"], 0, [{"coll": "defects", "id": "d1", "rev": 0, "data": {"date": "2026-11-01", "partNo": "P-1", "qty": 3}}])
    assert r["results"][0]["ok"] and r["results"][0]["rev"] == 1
    base = {"date": "2026-11-01", "partNo": "P-1", "qty": 3}
    st.sync(us["admin"], r["seq"], [{"coll": "defects", "id": "d1", "rev": 1, "base": base, "data": {**base, "qty": 5}}])
    # 김작성은 예전 버전(rev 1)을 보고 다른 항목을 고침 → 두 변경이 모두 남음
    r3 = st.sync(us["kim"], r["seq"], [{"coll": "defects", "id": "d1", "rev": 1, "base": base, "data": {**base, "memo": "Abc 확인"}}])
    assert r3["results"][0]["ok"]
    cur = json.loads(db.q1("SELECT data FROM records WHERE coll='defects' AND id='d1'")["data"])
    assert cur["qty"] == 5 and cur["memo"] == "Abc 확인"
    with pytest.raises(Exception):
        st.sync(us["lee"], 0, [{"coll": "defects", "id": "d2", "rev": 0, "data": {"date": "x"}}])["results"][0]["ok"] or 1 / 0
    # NCR 번호 중복 알림 (JSON 안의 값을 조건에 씀)
    st.sync(us["kim"], 0, [{"coll": "ncrs", "id": "n1", "rev": 0, "data": {"no": "NCR-1", "title": "가"}}])
    w = st.sync(us["admin"], 0, [{"coll": "ncrs", "id": "n2", "rev": 0, "data": {"no": "NCR-1", "title": "나"}}])["warnings"]
    assert w and "NCR-1" in w[0]
    # 이력: 찾기는 대소문자를 가리지 않음 (SQLite 와 같은 동작), 이전 버전 보관
    assert st.audit_list(q="abc") and st.audit_list(q="ABC")
    assert [v["rev"] for v in st.versions("defects", "d1")] == [2, 1]
    assert len(st.boot()["records"]) == 3


def test_api_on_postgres(tmp_path, pg_url):
    cfg = cfg_at(tmp_path, pg_url)
    db = open_db(cfg)
    _users(db, cfg)
    db.close()
    app = create_app(cfg, start_backup=False)
    c = TestClient(app)
    assert c.post("/api/login", json={"username": "kim", "password": "Editor1234"}, headers=H).status_code == 200
    r = c.post("/api/sync", json={"since": 0, "changes": [
        {"coll": "suppliers", "id": "s1", "rev": 0, "data": {"code": "S001", "name": "가나정밀"}}]}, headers=H)
    assert r.status_code == 200 and r.json()["results"][0]["ok"]
    assert any(x["id"] == "s1" for x in c.get("/api/boot").json()["records"])
    app.state.db.close()


def _fill_sqlite(tmp_path):
    cfg = cfg_at(tmp_path, "", "src")
    db = open_db(cfg)
    us = _users(db, cfg)
    st = Store(db, cfg)
    ch = [{"coll": "parts", "id": f"p{i}", "rev": 0, "data": {"partNo": f"P-{i:04d}", "name": f"부품 {i}"}} for i in range(1203)]
    seq = st.sync(us["kim"], 0, ch)["seq"]
    st.sync(us["admin"], seq, [{"coll": "parts", "id": "p7", "rev": 1, "data": {"partNo": "P-0007", "name": "부품 7 개정"}},
                               {"coll": "parts", "id": "p8", "rev": 1, "data": None}])
    return db, cfg


def _dump(db):
    out = {}
    for t, cols, order in (("users", "*", "id"), ("records", "*", "coll,id"), ("record_versions", "*", "coll,id,rev"),
                           ("audit", "*", "id"), ("files", "*", "id")):
        out[t] = [dict(r) for r in db.q(f"SELECT {cols} FROM {t} ORDER BY {order}")]
    out["meta"] = {r["k"]: r["v"] for r in db.q("SELECT k,v FROM meta") if r["k"] != "rel"}   # 관계형 표는 대상에서 다시 만듦
    return out


def test_copydb_roundtrip(tmp_path, pg_url):
    src, scfg = _fill_sqlite(tmp_path)
    before = _dump(src)
    src.close()
    # 명령으로 옮김: SQLite → PostgreSQL, 설정도 바꿈
    scfg.save()
    assert main(["--data", str(scfg.data_dir), "copydb", pg_url, "--switch"]) == 0
    assert json.loads((scfg.data_dir / "qis.json").read_text(encoding="utf-8"))["db_url"] == pg_url
    pcfg = cfg_at(tmp_path, pg_url, "src")
    pgdb = open_db(pcfg)
    assert _dump(pgdb) == before
    assert counts(pgdb)["records"] == 1203 and pgdb.seq() == int(before["meta"]["seq"])
    # 옮긴 뒤: 로그인 · 새 사용자 번호 · 저장 순번이 이어짐
    a = Auth(pgdb, pcfg)
    assert a.login("kim", "Editor1234", ip="1.1.1.1", ua="t")
    assert a.create_user("park", "박신규", "editor", "Editor1234")["id"] == max(u["id"] for u in before["users"]) + 1
    kim = dict(pgdb.q1("SELECT * FROM users WHERE username='kim'"))
    r = Store(pgdb, pcfg).sync(kim, pgdb.seq(), [{"coll": "parts", "id": "new", "rev": 0, "data": {"partNo": "P-N"}}])
    assert r["results"][0]["ok"] and r["seq"] == int(before["meta"]["seq"]) + 1
    # 비어 있지 않은 대상으로는 옮기지 않음
    src = open_db(cfg_at(tmp_path, "", "src"))
    with pytest.raises(CopyError, match="비어 있지"):
        copy_db(src, pgdb)
    src.close()
    # 되돌리기: PostgreSQL → 새 SQLite
    back = open_db(cfg_at(tmp_path, "", "back"))
    copy_db(pgdb, back)
    assert _dump(back) == _dump(pgdb)
    back.close()
    pgdb.close()


def test_backup_with_pg_dump(tmp_path, pg):
    if not shutil.which("pg_dump"):
        pytest.skip("pg_dump 없음")
    db, cfg = pg
    us = _users(db, cfg)
    st = Store(db, cfg)
    st.sync(us["kim"], 0, [{"coll": "defects", "id": "d1", "rev": 0, "data": {"date": "2026-11-01", "partNo": "P-1"}}])
    from qis.backup import Backup
    info = Backup(db, st, cfg).run("manual")
    f = cfg.backup_path / "db" / info["db"]
    assert f.suffix == ".dump" and f.stat().st_size > 1000
    toc = subprocess.run(["pg_restore", "--list", str(f)], capture_output=True, text=True).stdout
    assert "TABLE DATA" in toc and "records" in toc and "audit" in toc
