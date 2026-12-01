"""조회 API(/api/v1) 시험 — python -m pytest -q tests/test_v1.py

· 인증 없음 (이 PC 에서만 열리는 서버 — 같은 PC 의 엑셀 · Power BI 가 바로 읽음)
· 목록의 조건 · 쪽 나누기 · 한 건 조회 · PPM · 잘못된 요청(400) · 없는 기록(404)
QIS_TEST_ON_PG=1 을 주면 PostgreSQL에서 같은 시험을 돈다.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from qis.app import create_app
from qis.auth import ensure_local_user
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
    admin = ensure_local_user(db, "관리자")
    st = Store(db, cfg)
    st.import_backup(admin, json.loads((ROOT / "tests/sample_backup.json").read_text(encoding="utf-8")))
    st.sync(admin, 0, [
        {"coll": "parts", "id": "p2", "rev": 0, "data": {"partNo": "QP-20305", "name": "HINGE ASSY-RR DR LWR LH", "supplierId": "s1"}},
        {"coll": "receipts", "id": "rl1", "rev": 0, "data": {"supplierId": "s1", "month": "2026-10", "qty": 2000, "kind": "line", "partNo": "QP-20305"}},
        {"coll": "defects", "id": "dj", "rev": 0, "data": {"date": "2026-10-25", "supplierId": "s1", "partNo": "QP-20305", "qty": 20,
                                                           "resp": "공동", "inv": {"share": 50}, "type": "치수", "ncrId": "n1"}}])
    db.close()
    app = create_app(cfg, start_backup=False)
    yield app, cfg, None
    app.state.db.close()


def key(app, token=None):
    """옛 열쇠 시험의 이름을 그대로 둠 — 지금은 인증이 없어 그냥 TestClient."""
    return TestClient(app)


def test_no_auth_needed(env):
    app, cfg, _ = env
    anon = TestClient(app)
    r = anon.get("/api/v1")
    assert r.status_code == 200 and r.json()["reader"] == {"kind": "local", "name": "관리자"} and "/api/v1/ncrs" in r.json()["endpoints"]
    assert r.headers["cache-control"] == "no-store"
    assert anon.get("/api/v1/defects").status_code == 200
    assert anon.post("/api/v1/defects", json={}, headers=H).status_code == 405          # 읽기 전용
    assert anon.get("/api/v1/suppliers", headers={"Authorization": "Bearer qis_x"}).status_code == 200   # 옛 열쇠 헤더는 무시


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
    admin = app.state.user
    app.state.store.sync(admin, 0, [{"coll": "defects", "id": "dj", "rev": 1, "data": None}])
    k = key(app, token)
    assert k.get("/api/v1/defects").json()["total"] == 5 and k.get("/api/v1/defects/dj").status_code == 404
    assert k.get("/api/v1/suppliers/ppm", params={"supplier_id": "s1", "from": "2026-10", "to": "2026-10"}).json()["items"][0]["ppm_defect_qty"] == 10.0
