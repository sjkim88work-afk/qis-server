"""조회 API(/api/v1) · 연동용 열쇠 시험 — python -m pytest -q tests/test_v1.py

· 인증: 열쇠 없음 · 틀린 열쇠 · 폐기한 열쇠는 401, 맞는 열쇠 · 로그인 세션은 통과
· 열쇠는 /api/v1 조회만 됨 (화면용 API · 저장은 안 됨), 서버에는 해시만 남음
· 목록의 조건 · 쪽 나누기 · 한 건 조회 · PPM · 잘못된 요청(400) · 없는 기록(404)
QIS_TEST_ON_PG=1 을 주면 PostgreSQL에서 같은 시험을 돈다.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qis.__main__ import main
from qis.apikeys import ApiKeys
from qis.app import create_app
from qis.auth import Auth
from qis.config import Config
from qis.db import open_db
from qis.store import Store

ROOT = Path(__file__).resolve().parents[1]
H = {"X-QIS": "1"}


@pytest.fixture()
def env(tmp_path):
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.backup_dir = str(tmp_path / "bk")
    cfg.data_dir.mkdir()
    db = open_db(cfg)
    a = Auth(db, cfg)
    a.create_user("admin", "관리자", "admin", "Qadm2026x", must_change=False)
    a.create_user("lee", "이조회", "viewer", "Viewer1234", must_change=False)
    a.create_user("new", "새사람", "viewer", "Viewer1234")          # 비밀번호를 아직 안 바꾼 사용자
    admin = dict(db.q1("SELECT * FROM users WHERE username='admin'"))
    st = Store(db, cfg)
    st.import_backup(admin, json.loads((ROOT / "tests/sample_backup.json").read_text(encoding="utf-8")))
    st.sync(admin, 0, [
        {"coll": "parts", "id": "p2", "rev": 0, "data": {"partNo": "QP-20305", "name": "HINGE ASSY-RR DR LWR LH", "supplierId": "s1"}},
        {"coll": "receipts", "id": "rl1", "rev": 0, "data": {"supplierId": "s1", "month": "2026-10", "qty": 2000, "kind": "line", "partNo": "QP-20305"}},
        {"coll": "defects", "id": "dj", "rev": 0, "data": {"date": "2026-10-25", "supplierId": "s1", "partNo": "QP-20305", "qty": 20,
                                                           "resp": "공동", "inv": {"share": 50}, "type": "치수", "ncrId": "n1"}}])
    token = ApiKeys(db).create("시험 연동", by=admin)["token"]
    db.close()
    app = create_app(cfg, start_backup=False)
    yield app, cfg, token
    app.state.db.close()


def key(app, token):
    c = TestClient(app)
    c.headers["Authorization"] = "Bearer " + token
    return c


def test_auth(env):
    app, cfg, token = env
    anon = TestClient(app)
    assert anon.get("/api/v1").status_code == 401 and anon.get("/api/v1/defects").status_code == 401
    assert key(app, "qis_00000000_" + "x" * 43).get("/api/v1/defects").status_code == 401
    assert key(app, token[:-1] + ("A" if token[-1] != "A" else "B")).get("/api/v1/defects").status_code == 401
    k = key(app, token)
    r = k.get("/api/v1")
    assert r.status_code == 200 and r.json()["reader"] == {"kind": "apikey", "name": "시험 연동"} and "/api/v1/ncrs" in r.json()["endpoints"]
    assert r.headers["cache-control"] == "no-store"
    # 열쇠로는 조회 API만: 화면용 API · 저장 · 관리는 안 됨
    assert k.get("/api/boot").status_code == 401 and k.get("/api/admin/users").status_code == 401
    assert k.post("/api/sync", json={"since": 0, "changes": []}, headers=H).status_code == 401
    assert k.post("/api/v1/defects", json={}, headers=H).status_code == 405
    # 로그인한 사용자(조회 권한)도 읽을 수 있음, 비밀번호를 안 바꾼 사용자는 안 됨
    u = TestClient(app)
    assert u.post("/api/login", json={"username": "lee", "password": "Viewer1234"}, headers=H).status_code == 200
    assert u.get("/api/v1").json()["reader"] == {"kind": "user", "name": "이조회"}
    n = TestClient(app)
    n.post("/api/login", json={"username": "new", "password": "Viewer1234"}, headers=H)
    assert n.get("/api/v1/defects").status_code == 403


def test_key_storage_revoke_and_audit(env):
    app, cfg, token = env
    db = app.state.db
    rows = db.q("SELECT * FROM api_keys")
    assert len(rows) == 1 and token not in json.dumps([dict(r) for r in rows]) and len(rows[0]["key_hash"]) == 64
    assert token.startswith("qis_" + rows[0]["id"] + "_")
    k = key(app, token)
    assert k.get("/api/v1/suppliers").status_code == 200
    assert db.q1("SELECT last_used FROM api_keys")["last_used"]
    ks = app.state.apikeys
    assert ks.revoke(rows[0]["id"]) and not ks.revoke(rows[0]["id"]) and not ks.revoke("없는표")
    assert k.get("/api/v1/suppliers").status_code == 401
    acts = [a["action"] for a in app.state.store.audit_list(coll="api_keys")]
    assert acts == ["apikey_revoke", "apikey_create"]
    with pytest.raises(ValueError):
        ks.create("  ")


def test_lists_filters_paging(env):
    app, _, token = env
    k = key(app, token)
    r = k.get("/api/v1/suppliers").json()
    # 이름 순서 — 한글 · 영문이 섞인 순서는 DB의 정렬 설정(collation)에 따라 다르므로 내용만 확인
    assert r["total"] == 3 and {x["id"] for x in r["items"]} == {"s1", "s2", "s3"} and "deleted" not in r["items"][0]
    assert k.get("/api/v1/suppliers", params={"q": "한빛"}).json()["items"][0]["id"] == "s1"
    assert k.get("/api/v1/suppliers", params={"q": "e1"}).json()["total"] == 1                  # 대소문자 무시
    d = k.get("/api/v1/defects").json()
    assert d["total"] == 6 and d["limit"] == 100 and d["items"][0]["date"] >= d["items"][-1]["date"]
    one = next(x for x in d["items"] if x["id"] == "dj")
    assert (one["supplier_name"], one["ncr_no"], one["qty"], one["share"], one["part_id"]) == ("한빛정밀", "QNCN-2026-002", 20.0, 50.0, "p2")
    f = k.get("/api/v1/defects", params={"supplier_id": "s1", "from": "2026-10-22", "to": "2026-10-31"}).json()
    assert [x["id"] for x in f["items"]] == ["dj"]
    assert k.get("/api/v1/defects", params={"resp": "공동"}).json()["total"] == 1
    assert k.get("/api/v1/defects", params={"q": "hinge"}).json()["total"] >= 1
    assert {x["id"] for x in k.get("/api/v1/defects", params={"ncr_id": "n1"}).json()["items"]} == {"d3", "dj"}
    p1 = k.get("/api/v1/defects", params={"limit": 4}).json()
    p2 = k.get("/api/v1/defects", params={"limit": 4, "offset": 4}).json()
    assert len(p1["items"]) == 4 and len(p2["items"]) == 2 and not {x["id"] for x in p1["items"]} & {x["id"] for x in p2["items"]}
    assert k.get("/api/v1/parts", params={"supplier_id": "s1"}).json()["items"][0]["supplier_name"] == "한빛정밀"
    assert k.get("/api/v1/parts", params={"part_no": "QP-10299"}).json()["total"] == 1
    n = k.get("/api/v1/ncrs").json()
    assert n["total"] == 2 and all("supplier_name" in x and "defect_links" in x for x in n["items"])
    assert k.get("/api/v1/ncrs", params={"no": "QNCN-2026-002"}).json()["items"][0]["id"] == "n1"
    assert k.get("/api/v1/ncrs", params={"from": "2030-01-01"}).json()["total"] == 0
    rc = k.get("/api/v1/receipts", params={"supplier_id": "s1", "from": "2026-10", "to": "2026-10"}).json()
    assert {x["id"] for x in rc["items"]} == {"rs1", "rl1"} and k.get("/api/v1/receipts", params={"kind": "line"}).json()["total"] == 1


def test_single_records(env):
    app, _, token = env
    k = key(app, token)
    s = k.get("/api/v1/suppliers/s1").json()
    assert s["name"] == "한빛정밀" and s["counts"]["defects"] >= 2 and s["counts"]["parts"] == 1
    d = k.get("/api/v1/defects/dj").json()
    assert d["supplier_name"] == "한빛정밀" and d["record"]["inv"] == {"share": 50}             # 원본 기록의 상세 항목
    n = k.get("/api/v1/ncrs/n1").json()
    assert n["no"] == "QNCN-2026-002" and n["record"]["reqType"] == "단순 통보"
    assert [x["id"] for x in n["defects"]] == ["d3"] and n["defect_links"] == 1
    for path in ("/api/v1/suppliers/zz", "/api/v1/defects/zz", "/api/v1/ncrs/zz"):
        r = k.get(path)
        assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_ppm(env):
    app, _, token = env
    k = key(app, token)
    r = k.get("/api/v1/suppliers/ppm", params={"supplier_id": "s1", "from": "2026-10", "to": "2026-10"}).json()
    assert r["total"] == 1
    x = r["items"][0]
    # 입고: 내역 줄(2000)이 있으므로 월 합계(5000)는 쓰지 않음. 불량: d1 10개(협력사) + dj 20개 × 50%(공동) = 20
    assert (x["supplier_name"], x["month"], x["receipt_qty"], x["ppm_defect_qty"]) == ("한빛정밀", "2026-10", 2000.0, 20.0)
    assert x["ppm"] == pytest.approx(10000.0) and x["defect_qty"] == 30.0 and x["defect_count"] == 2
    assert k.get("/api/v1/suppliers/ppm").json()["total"] >= 3


@pytest.mark.parametrize("path,params", [
    ("/api/v1/defects", {"from": "2026-13-01"}), ("/api/v1/defects", {"to": "어제"}), ("/api/v1/defects", {"limit": 0}),
    ("/api/v1/defects", {"limit": 5000}), ("/api/v1/defects", {"offset": -1}), ("/api/v1/defects", {"limit": "많이"}),
    ("/api/v1/suppliers/ppm", {"from": "2026-10-01"}), ("/api/v1/receipts", {"to": "202610"})])
def test_bad_requests(env, path, params):
    app, _, token = env
    r = key(app, token).get(path, params=params)
    assert r.status_code == 400 and r.json()["error"] == "invalid"


def test_filter_values_are_not_sql(env):
    app, _, token = env
    k = key(app, token)
    assert k.get("/api/v1/defects", params={"supplier_id": "s1' OR '1'='1"}).json()["total"] == 0
    assert k.get("/api/v1/defects", params={"q": "%' OR 1=1 --"}).json()["total"] == 0
    assert k.get("/api/v1/defects", params={"order": "id; DROP TABLE defects", "deleted": "1"}).json()["total"] == 6   # 모르는 조건은 무시


def test_deleted_records_are_hidden(env):
    app, _, token = env
    admin = dict(app.state.db.q1("SELECT * FROM users WHERE username='admin'"))
    app.state.store.sync(admin, 0, [{"coll": "defects", "id": "dj", "rev": 1, "data": None}])
    k = key(app, token)
    assert k.get("/api/v1/defects").json()["total"] == 5 and k.get("/api/v1/defects/dj").status_code == 404
    assert k.get("/api/v1/suppliers/ppm", params={"supplier_id": "s1", "from": "2026-10", "to": "2026-10"}).json()["items"][0]["ppm_defect_qty"] == 10.0


def test_cli(env, capsys):
    app, cfg, _ = env
    if app.state.db.kind != "sqlite":
        pytest.skip("명령 시험은 SQLite 에서")
    cfg.save()
    d = ["--data", str(cfg.data_dir)]
    assert main([*d, "apikey", "add", "Power BI"]) == 0
    out = capsys.readouterr().out
    token = next(line.strip() for line in out.splitlines() if line.strip().startswith("qis_"))
    assert key(app, token).get("/api/v1/suppliers").status_code == 200
    assert main([*d, "apikey", "list"]) == 0
    listing = capsys.readouterr().out
    assert "Power BI" in listing and "사용 중" in listing and token not in listing
    kid = token.split("_")[1]
    assert main([*d, "apikey", "revoke", kid]) == 0 and main([*d, "apikey", "revoke", kid]) == 1
    assert key(app, token).get("/api/v1/suppliers").status_code == 401
    assert main([*d, "apikey", "add"]) == 1
