"""서버 API 시험: python -m pytest -q  (로그인 없음 — 항상 로컬 사용자 한 명)"""
import json

import pytest
from fastapi.testclient import TestClient

from qis.app import create_app
from qis.config import Config

H = {"X-QIS": "1"}


@pytest.fixture()
def env(tmp_path):
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.backup_dir = str(tmp_path / "bk")
    cfg.data_dir.mkdir()
    app = create_app(cfg, start_backup=False)
    return app, cfg


def client(app, *_):
    """로그인이 없으니 그냥 TestClient. (옛 시험의 client(app, 아이디, 비밀번호) 호출을 그대로 받음)"""
    return TestClient(app)


def sync(c, changes, since=0):
    r = c.post("/api/sync", json={"since": since, "changes": changes}, headers=H)
    return r


def test_pages_open_without_login(env):
    app, _ = env
    c = TestClient(app)
    r = c.get("/", follow_redirects=False)
    assert r.status_code == 200 and 'id="qisServer"' in r.text and '"server":' in r.text
    assert app.state.user["name"] in r.text and app.state.user["username"] == "local"
    assert "fonts.googleapis" not in r.text
    assert "Content-Security-Policy" in r.headers
    assert c.get("/admin", follow_redirects=False).status_code == 200
    assert "records" in c.get("/api/boot").json()
    assert c.post("/api/sync", json={"since": 0, "changes": []}).status_code == 403   # X-QIS 헤더 없음 → 차단
    assert c.get("/login").status_code == 404 and c.get("/account").status_code == 404


def test_local_user_is_single_and_renamable(env):
    from qis.auth import ensure_local_user
    app, _ = env
    db = app.state.db
    u1 = ensure_local_user(db)
    u2 = ensure_local_user(db, "김선중")
    assert u1["id"] == u2["id"] and u2["name"] == "김선중"
    assert db.q1("SELECT COUNT(*) n FROM users")["n"] == 1
    assert app.state.store.audit_list(coll="users")[0]["action"] == "user.update"


def test_sync_merge_audit(env):
    app, _ = env
    a = client(app)
    b = client(app)      # 같은 사용자의 다른 창

    d = {"id": "d1", "date": "2026-11-02", "partNo": "P-1", "qty": 3, "desc": "찍힘"}
    r = sync(a, [{"coll": "defects", "id": "d1", "rev": 0, "data": d}]).json()
    assert r["results"][0]["ok"] and r["results"][0]["rev"] == 1
    assert [x["id"] for x in b.get("/api/boot").json()["records"]] == ["d1"]

    # 두 창이 같은 rev 1 에서 각각 고침 → 나중 저장이 이김 (합치기 없음 · 응답에 merged/conflicts 없음)
    r = sync(a, [{"coll": "defects", "id": "d1", "rev": 1, "data": {**d, "qty": 5}}]).json()
    assert r["results"][0]["rev"] == 2
    r = sync(b, [{"coll": "defects", "id": "d1", "rev": 1, "data": {**d, "desc": "찍힘 2곳"}}]).json()
    res = r["results"][0]
    assert res["ok"] and res["rev"] == 3 and "merged" not in res and "conflicts" not in res and "data" not in res
    cur = [x for x in b.get("/api/boot").json()["records"] if x["id"] == "d1"][0]["data"]
    assert cur["qty"] == 3 and cur["desc"] == "찍힘 2곳"          # 나중에 보낸 내용 그대로
    b3 = {**d, "desc": "찍힘 2곳"}
    sync(a, [{"coll": "defects", "id": "d1", "rev": 3, "data": {**b3, "qty": 6}}])
    r = sync(b, [{"coll": "defects", "id": "d1", "rev": 3, "data": {**b3, "qty": 7}}]).json()
    assert r["results"][0]["ok"] and r["results"][0]["rev"] == 5

    # 받아오기: since 이후 변경
    r = sync(b, [], since=0).json()
    assert r["pulled"][-1]["data"]["qty"] == 7

    # 기준정보 · 설정 · BOM 모두 저장됨 (역할 없음)
    s = {"id": "s1", "name": "MSJ"}
    assert sync(a, [{"coll": "suppliers", "id": "s1", "rev": 0, "data": s}]).json()["results"][0]["ok"]
    assert sync(a, [{"coll": "suppliers", "id": "s1", "rev": 1, "base": s, "data": None}]).json()["results"][0]["ok"]
    st = {"company": "한빛오토", "owners": ["김작성"], "sevA": 12}
    assert sync(a, [{"coll": "doc", "id": "settings", "rev": 0, "data": st}]).json()["results"][0]["ok"]
    assert sync(a, [{"coll": "doc", "id": "bom", "rev": 0, "data": {"rows": []}}]).json()["results"][0]["ok"]
    # 잘못된 기록 종류
    assert not sync(a, [{"coll": "users", "id": "x", "rev": 0, "data": {}}]).json()["results"][0]["ok"]

    # 변경 이력
    items = a.get("/api/admin/audit?coll=defects&id=d1").json()["items"]
    acts = [i["action"] for i in items]
    assert acts.count("update") == 4 and "create" in acts
    up = [i for i in items if i["action"] == "update"][0]
    assert up["detail"]["changes"]["qty"] == [6, 7] and "conflicts" not in up["detail"] and up["name"] == app.state.user["name"]
    assert a.get("/api/history?coll=defects&id=d1").status_code == 200
    assert a.get("/api/history?coll=users&id=1").status_code == 200
    # 이전 버전 보관
    v = a.get("/api/admin/versions?coll=defects&id=d1").json()["versions"]
    assert [x["rev"] for x in v] == [4, 3, 2, 1]
    # 이력은 고칠 수 없음
    db = app.state.db
    with pytest.raises(Exception):
        db.x("DELETE FROM audit")


def test_ncr_duplicate_warning(env):
    app, _ = env
    a = client(app)
    sync(a, [{"coll": "ncrs", "id": "n1", "rev": 0, "data": {"id": "n1", "no": "NCR-2611-001"}}])
    r = sync(a, [{"coll": "ncrs", "id": "n2", "rev": 0, "data": {"id": "n2", "no": "NCR-2611-001"}}]).json()
    assert r["warnings"] and "NCR-2611-001" in r["warnings"][0]


def test_files_and_backup_and_import(env, tmp_path):
    app, cfg = env
    a = client(app)
    f = {"id": "ph1", "name": "a.jpg", "mime": "image/jpeg", "data": "data:image/jpeg;base64,AAAA", "thumb": ""}
    assert a.post("/api/files/put", json={"files": [f]}, headers=H).json()["saved"] == 1
    assert a.post("/api/files/get", json={"ids": ["ph1", "nope"]}, headers=H).json()["files"][0]["name"] == "a.jpg"
    assert a.post("/api/files/delete", json={"ids": ["ph1"]}, headers=H).json()["deleted"] == 1
    assert a.post("/api/files/get", json={"ids": ["ph1"]}, headers=H).json()["files"] == []
    assert list((cfg.files_dir / "_trash").glob("ph1_*.json"))   # 지워도 휴지통에 남음 (시각이 붙은 이름)

    # 백업
    info = a.post("/api/admin/backup", headers=H).json()["info"]
    assert (cfg.backup_path / "db" / info["db"]).exists()
    assert list((cfg.backup_path / "json").glob("*.json"))

    # 가져오기: 기록이 있으면 거부
    bk = {"settings": {"company": "X"}, "defects": [{"id": "x1"}], "ncrs": [], "photos": [f]}
    sync(a, [{"coll": "defects", "id": "z", "rev": 0, "data": {"id": "z"}}])
    assert a.post("/api/admin/import", json=bk, headers=H).status_code == 409   # 기록이 있으면 바꿀지 물음


def test_import_into_empty(env):
    app, _ = env
    ad = client(app)
    bk = {"settings": {"company": "X"}, "defects": [{"id": "x1", "qty": 1}], "ncrs": [{"id": "n1", "no": "N-1"}],
          "suppliers": [{"id": "s1", "name": "A"}], "bom": {"rows": [{"fgNo": "F"}]},
          "photos": [{"id": "p1", "data": "data:image/png;base64,AA"}]}
    r = ad.post("/api/admin/import", json=bk, headers=H).json()["imported"]
    assert r["defects"] == 1 and r["photos"] == 1
    recs = ad.get("/api/boot").json()["records"]
    assert {(x["coll"], x["id"]) for x in recs} >= {("defects", "x1"), ("doc", "settings"), ("doc", "bom")}
    ex = ad.get("/api/admin/export?photos=1").json()
    assert ex["defects"][0]["id"] == "x1" and ex["photos"][0]["id"] == "p1"


# ---- 데이터 비우기 · 기록이 있어도 가져오기 (바꾸기) ----
SAMPLE = __import__("pathlib").Path(__file__).parent / "sample_backup.json"


def test_admin_reset_and_replace_import(env):
    app, cfg = env
    a = client(app)
    data = json.loads(SAMPLE.read_text(encoding="utf-8"))
    data["photos"] = [{"id": "ph1", "name": "a.png", "data": "data:image/png;base64,AAAA"}]
    r = a.post("/api/admin/import", json=data, headers=H)
    assert r.status_code == 200 and r.json()["imported"]["defects"] == 5
    # 다른 창이 떠 있음 (현재 순번 기억)
    k = client(app)
    seq = k.get("/api/boot").json()["seq"]
    # 기록이 있으면 그냥은 거부 (409 has_records), 바꾸기면 비운 뒤 가져옴
    r = a.post("/api/admin/import", json=data, headers=H)
    assert r.status_code == 409 and r.json()["error"] == "has_records"
    r = a.post("/api/admin/import", json={**data, "_replace": True}, headers=H)
    assert r.status_code == 200 and r.json()["imported"]["defects"] == 5, r.text
    boot = a.get("/api/boot").json()
    assert len([x for x in boot["records"] if x["coll"] == "defects"]) == 5          # 같은 id 로 되살아남 (중복 없음)
    assert all(x["rev"] >= 2 for x in boot["records"] if x["coll"] == "defects")
    assert list((cfg.backup_path / "db").glob("qis_*_before_import.*"))        # 바꾸기 전 자동 백업
    # 다른 창은 변경 순번으로 바뀐 기록(되살아난 최종 상태)을 받음
    pulled = sync(k, [], since=seq).json()["pulled"]
    assert len(pulled) >= 5 and all(p["data"] for p in pulled)
    # 비우기: 확인 문구 필요, 백업 받고 모두 지움, 첨부는 휴지통으로
    assert a.post("/api/admin/reset", json={"confirm": "x"}, headers=H).status_code == 400
    r = a.post("/api/admin/reset", json={"confirm": "비우기"}, headers=H)
    assert r.status_code == 200 and r.json()["cleared"]["defects"] == 5 and r.json()["cleared"]["files"] == 1
    assert "_before_reset." in r.json()["backup"]
    assert a.get("/api/boot").json()["records"] == []
    assert a.get("/api/files/ids").json()["ids"] == []
    pulled = sync(k, [], since=k.get("/api/boot").json()["seq"] - 20).json()["pulled"]
    assert pulled and all(p["data"] is None for p in pulled)                        # 열린 창들은 지움을 받음
    assert list((cfg.files_dir / "_trash").glob("reset_*/ph/ph1.json"))
    # 비운 뒤 다시 가져오기는 묻지 않고 됨
    assert a.post("/api/admin/import", json=data, headers=H).status_code == 200
    # 이력에 남음
    acts = [x["action"] for x in a.get("/api/admin/audit").json()["items"]]
    assert "reset" in acts and acts.count("import") >= 3


def test_qrqc_collection(env):
    """신속대응(QRQC): 저장 · 항목별 동시 수정 · 변경 이력 · 첨부 참조"""
    from qis.files import photo_refs

    app, _ = env
    ed = client(app)
    ad = client(app)
    crit = {k: {"s": "R", "done": "", "checker": "", "note": "", "photos": []}
            for k in ("cont", "rca", "act", "ep", "lpa", "ver", "pfmea", "sw", "ll")}
    q = {"id": "q1", "no": "QRQC-26-11-01", "date": "2026-11-17", "part": "프론트 도어래치", "line": "조립 2라인",
         "issue": "래치 걸림", "owner": "김작성", "action": "", "crit": crit, "logs": []}
    r = sync(ed, [{"coll": "qrqcs", "id": "q1", "rev": 0, "data": q}]).json()["results"][0]
    assert r["ok"] and r["rev"] == 1
    assert [x["coll"] for x in ad.get("/api/boot").json()["records"]] == ["qrqcs"]
    # 두 창이 같은 버전에서 각각 고침 → 나중 저장이 이김
    a = {**q, "action": "봉쇄: 전수 선별"}
    b = {**q, "crit": {**crit, "cont": {"s": "G", "done": "2026-11-18", "checker": "김작성", "note": "격리", "photos": ["ph_q1"]}}}
    assert sync(ad, [{"coll": "qrqcs", "id": "q1", "rev": 1, "data": a}]).json()["results"][0]["rev"] == 2
    res = sync(ed, [{"coll": "qrqcs", "id": "q1", "rev": 1, "data": b}]).json()["results"][0]
    assert res["ok"] and res["rev"] == 3
    res["data"] = [x for x in ed.get("/api/boot").json()["records"] if x["id"] == "q1"][0]["data"]
    assert res["data"]["action"] == "" and res["data"]["crit"]["cont"]["s"] == "G"
    # 변경 이력: 이름 · 표시 이름
    items = ad.get("/api/admin/audit?coll=qrqcs&id=q1").json()["items"]
    assert items[0]["collName"] == "신속대응" and "QRQC-26-11-01" in items[0]["label"] and "프론트 도어래치" in items[0]["label"]
    assert [i["action"] for i in items].count("update") == 2
    # 항목 첨부는 photos 목록 — 서버가 '쓰는 첨부'로 알아봄
    assert photo_refs(res["data"]) == ["ph_q1"]
    # 백업 내보내기에 들어감
    assert [x["id"] for x in app.state.store.export()["qrqcs"]] == ["q1"]


def test_inspection_collection(env):
    """정기검사: 저장 · 목록 · 변경 이력 라벨 · 성적서 첨부 참조 · 내보내기"""
    from qis.files import photo_refs

    app, _ = env
    c = client(app)
    r = {"id": "i1", "partNo": "QP-10299", "date": "2026-11-20", "result": "불합격", "inspector": "김작성", "note": "치수 초과",
         "items": {"look": {"s": "불합격", "certDocs": []}, "mat": {"s": "합격", "certDocs": ["cert_mat"]}, "hm": {"s": "합격", "certDocs": []}}, "reportDocs": ["doc_i1"]}
    res = sync(c, [{"coll": "inspections", "id": "i1", "rev": 0, "data": r}]).json()["results"][0]
    assert res["ok"] and res["rev"] == 1
    assert [x["id"] for x in c.get("/api/boot").json()["records"] if x["coll"] == "inspections"] == ["i1"]
    items = c.get("/api/admin/audit?coll=inspections&id=i1").json()["items"]
    assert items[0]["collName"] == "정기검사" and "QP-10299" in items[0]["label"] and "불합격" in items[0]["label"]
    assert sorted(photo_refs(r)) == ["cert_mat", "doc_i1"]   # 항목별 성적서 · 기타 첨부 모두 '쓰는 첨부'로 알아봄
    assert [x["id"] for x in app.state.store.export()["inspections"]] == ["i1"]
