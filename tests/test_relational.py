"""관계형 표 시험 (qis/relational.py · qis/db/schema2.py) — python -m pytest -q tests/test_relational.py

· 저장 · 수정 · 삭제 · 되살리기 · 비우기 · 가져오기 뒤에 표가 기록(원본)과 같음
· 연결(FK)은 저장 순서와 상관없이 맞춰짐, 없는 대상은 NULL 로 두고 check 가 찾아 줌
· 1차 버전 DB를 열면 표가 자동으로 만들어짐
· 협력사 · 월별 PPM 보기(v_supplier_month)가 화면 계산(03-judgement.js supMonthPpm)과 같음 — node 로 직접 비교
· 무작위로 300번 저장한 뒤에도 표 == 다시 만든 표
QIS_TEST_ON_PG=1 을 주면 PostgreSQL에서 같은 시험을 돈다 (conftest.py).
"""
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from qis.__main__ import main
from qis.auth import Auth
from qis.config import Config
from qis.db import open_db
from qis.relational import REL_VERSION, _n
from qis.store import Store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def env(tmp_path):
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.data_dir.mkdir()
    db = open_db(cfg)
    Auth(db, cfg).create_user("admin", "관리자", "admin", "Qadm2026x", must_change=False)
    u = dict(db.q1("SELECT * FROM users WHERE username='admin'"))
    yield Store(db, cfg), u, db, cfg
    db.close()


def put(st, u, coll, rid, data, rev=None):
    if rev is None:
        r = st.db.q1("SELECT rev FROM records WHERE coll=? AND id=?", (coll, rid))
        rev = r["rev"] if r else 0
    r = st.sync(u, 0, [{"coll": coll, "id": rid, "rev": rev, "data": data}])["results"][0]
    assert r["ok"], r
    return r


def row(db, t, rid):
    r = db.q1(f"SELECT * FROM {t} WHERE id=?", (rid,))
    return dict(r) if r else None


def consistent(st):
    r = st.rel.check()
    assert r["ok"], r["diff"]
    return r


def test_schema_and_empty(env):
    st, _, db, _ = env
    assert db.schema_version() == 3 and db.get_meta("rel") == REL_VERSION
    assert consistent(st)["counts"] == {"suppliers": 0, "parts": 0, "ncrs": 0, "defects": 0, "receipts": 0}
    assert db.q("SELECT * FROM v_supplier_month") == [] and db.q("SELECT * FROM v_ncr") == []


def test_columns_and_links(env):
    st, u, db, _ = env
    put(st, u, "suppliers", "s1", {"id": "s1", "name": " 한빛정밀 ", "code": "E1", "items": "힌지"})
    put(st, u, "parts", "p1", {"id": "p1", "partNo": "QP-1", "name": "CLIP", "supplierId": "s1", "model": "RX"})
    put(st, u, "defects", "d1", {"id": "d1", "date": "2026-11-03", "partNo": "QP-1", "supplierId": "s1", "qty": "10", "inspQty": 100,
                                 "type": "외관", "resp": "공동", "inv": {"share": "40"}, "ncrId": "n1", "photos": ["f1"]})
    put(st, u, "ncrs", "n1", {"id": "n1", "no": "NCR-2611-001", "issueDate": "2026-11-04", "supplierId": "s1", "partNo": "QP-1",
                              "title": "외관 스크래치", "reqType": "8D", "defectIds": ["d1", "d1", "dX"], "verifyDue": "잘못된 날짜"})
    assert row(db, "suppliers", "s1") == {"id": "s1", "code": "E1", "name": "한빛정밀", "items": "힌지", "deleted": 0, "rev": 1,
                                          "updated_at": row(db, "suppliers", "s1")["updated_at"]}
    p, d, n = row(db, "parts", "p1"), row(db, "defects", "d1"), row(db, "ncrs", "n1")
    assert p["supplier_id"] == "s1" and p["part_no"] == "QP-1"
    assert (d["date"], d["qty"], d["insp_qty"], d["fg_qty"], d["share"], d["resp"]) == ("2026-11-03", 10.0, 100.0, None, 40.0, "공동")
    assert (d["supplier_id"], d["part_id"], d["ncr_id"]) == ("s1", "p1", "n1")          # NCR 이 나중에 저장돼도 연결됨
    assert (n["no"], n["issue_date"], n["supplier_id"], n["part_id"], n["basis"], n["verify_due"]) == \
        ("NCR-2611-001", "2026-11-04", "s1", "p1", "불량", None)                          # 틀린 날짜는 NULL
    links = [(r["defect_ref"], r["defect_id"]) for r in db.q("SELECT * FROM ncr_defects WHERE ncr_id='n1' ORDER BY defect_ref")]
    assert links == [("d1", "d1"), ("dX", None)]                                        # 없는 불량은 NULL, 중복은 한 번
    v = dict(db.q1("SELECT * FROM v_ncr WHERE id='n1'"))
    assert v["supplier_name"] == "한빛정밀" and v["defect_links"] == 2
    r = consistent(st)
    assert r["broken"] == [{"table": "ncrs", "id": "n1", "link": "불량", "value": "dX"}]
    # 수정: 열 값 · rev 가 따라감
    put(st, u, "defects", "d1", {"id": "d1", "date": "2026-11-05", "partNo": "QP-1", "supplierId": "s1", "qty": 3})
    d = row(db, "defects", "d1")
    assert (d["date"], d["qty"], d["rev"], d["ncr_id"], d["share"]) == ("2026-11-05", 3.0, 2, None, None)
    consistent(st)


def test_links_do_not_depend_on_order(env):
    st, u, db, _ = env
    # 한 번의 저장 묶음에 불량 → NCR → 부품 → 협력사 순서로 들어와도
    r = st.sync(u, 0, [
        {"coll": "defects", "id": "d1", "rev": 0, "data": {"date": "2026-11-03", "partNo": "QP-9", "supplierId": "s9", "qty": 1, "ncrId": "n9"}},
        {"coll": "receipts", "id": "r1", "rev": 0, "data": {"supplierId": "s9", "month": "2026-11", "qty": 1000}},
        {"coll": "ncrs", "id": "n9", "rev": 0, "data": {"no": "N-9", "issueDate": "2026-11-04", "supplierId": "s9", "partNo": "QP-9", "defectIds": ["d1"]}},
        {"coll": "parts", "id": "p9", "rev": 0, "data": {"partNo": "QP-9", "supplierId": "s9"}},
        {"coll": "suppliers", "id": "s9", "rev": 0, "data": {"name": "늦게 온 협력사"}}])
    assert all(x["ok"] for x in r["results"])
    d = row(db, "defects", "d1")
    assert (d["supplier_id"], d["part_id"], d["ncr_id"]) == ("s9", "p9", "n9")
    assert row(db, "ncrs", "n9")["part_id"] == "p9" and row(db, "parts", "p9")["supplier_id"] == "s9"
    assert row(db, "receipts", "r1")["supplier_id"] == "s9"
    assert db.q1("SELECT defect_id FROM ncr_defects WHERE ncr_id='n9'")["defect_id"] == "d1"
    assert consistent(st)["broken"] == []


def test_delete_restore_and_part_number_change(env):
    st, u, db, _ = env
    put(st, u, "suppliers", "s1", {"name": "가"})
    put(st, u, "parts", "p1", {"partNo": "QP-1"})
    put(st, u, "defects", "d1", {"date": "2026-11-03", "partNo": "QP-1", "supplierId": "s1", "qty": 1})
    # 협력사를 지워도 줄은 남고(deleted=1) 과거 불량의 연결은 유지 — check 가 '지운 협력사'로 알려 줌
    put(st, u, "suppliers", "s1", None)
    assert row(db, "suppliers", "s1")["deleted"] == 1 and row(db, "defects", "d1")["supplier_id"] == "s1"
    assert consistent(st)["broken"] == [{"table": "defects", "id": "d1", "link": "지운 협력사", "value": "s1"}]
    put(st, u, "suppliers", "s1", {"name": "가 (되살림)"})
    assert row(db, "suppliers", "s1")["deleted"] == 0 and row(db, "suppliers", "s1")["name"] == "가 (되살림)"
    # 품번을 바꾸면 그 품번을 쓰던 줄의 연결이 풀리고, 새 품번을 쓰는 줄이 연결됨
    put(st, u, "defects", "d2", {"date": "2026-11-04", "partNo": "QP-2", "qty": 1})
    put(st, u, "parts", "p1", {"partNo": "QP-2"})
    assert row(db, "defects", "d1")["part_id"] is None and row(db, "defects", "d2")["part_id"] == "p1"
    # 부품을 지우면 연결이 풀림 (품번으로 연결하므로), 같은 품번의 다른 부품이 있으면 그쪽으로
    put(st, u, "parts", "p2", {"partNo": "QP-2", "name": "두 번째"})
    put(st, u, "parts", "p1", None)
    assert row(db, "defects", "d2")["part_id"] == "p2"
    r = consistent(st)
    assert r["unknown_part_no"] == {"ncrs": 0, "defects": 1, "receipts": 0}
    # NCR 의 연결 불량 목록을 바꾸면 ncr_defects 가 따라감
    put(st, u, "ncrs", "n1", {"no": "N-1", "issueDate": "2026-11-05", "defectIds": ["d1", "d2"]})
    put(st, u, "ncrs", "n1", {"no": "N-1", "issueDate": "2026-11-05", "defectIds": ["d2"]})
    assert [r["defect_ref"] for r in db.q("SELECT defect_ref FROM ncr_defects WHERE ncr_id='n1'")] == ["d2"]
    consistent(st)


def test_clear_import_and_cli(env, capsys):
    st, u, db, cfg = env
    backup = json.loads((ROOT / "tests/sample_backup.json").read_text(encoding="utf-8"))
    st.import_backup(u, backup)
    r = consistent(st)
    assert r["counts"] == {"suppliers": 3, "parts": 1, "ncrs": 2, "defects": 5, "receipts": 3}
    assert db.q1("SELECT COUNT(*) n FROM defects WHERE supplier_id IS NOT NULL")["n"] == \
        sum(1 for d in backup["defects"] if d.get("supplierId"))
    st.clear_all(u)
    assert consistent(st)["counts"]["defects"] == 0 and db.q1("SELECT COUNT(*) n FROM defects WHERE deleted=1")["n"] == 5
    st.import_backup(u, backup)                       # 비운 뒤 다시 가져오기 → 되살아남
    assert consistent(st)["counts"]["defects"] == 5
    # 표를 직접 고쳐 어긋나게 → check 가 찾고, --rebuild 가 고침
    if db.kind == "sqlite":
        cfg.save()
        db.x("UPDATE defects SET qty=999 WHERE id='d1'")
        assert st.rel.check()["diff"] == ["defects"]
        db.checkpoint()
        assert main(["--data", str(cfg.data_dir), "check"]) == 1 and "다름" in capsys.readouterr().out
        assert main(["--data", str(cfg.data_dir), "check", "--rebuild"]) == 0
        out = capsys.readouterr().out
        assert "같음" in out and "defects 5" in out
        assert row(db, "defects", "d1")["qty"] == 10.0


def test_first_version_db_gets_tables(tmp_path):
    """1차 버전(스키마 1, 표 없음)으로 만든 DB를 열면 → 스키마 2 로 올리고 기록에서 표를 만듦."""
    import sqlite3
    from qis.db.sqlite import SCHEMA_1
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.data_dir.mkdir()
    cfg.db_url = "sqlite:///qis.db"
    con = sqlite3.connect(cfg.data_dir / "qis.db")
    con.executescript(SCHEMA_1)
    con.executemany("INSERT INTO meta(k,v) VALUES(?,?)", [("schema", "1"), ("seq", "3"), ("created", "2026-10-30T00:00:00.000Z")])
    for i, (coll, rid, data, dele) in enumerate([("suppliers", "s1", {"name": "가"}, 0),
                                                  ("defects", "d1", {"date": "2026-10-01", "supplierId": "s1", "qty": 2}, 0),
                                                  ("defects", "d0", {"date": "2026-09-01", "supplierId": "s1", "qty": 9}, 1)], 1):
        con.execute("INSERT INTO records(coll,id,rev,seq,data,deleted) VALUES(?,?,1,?,?,?)", (coll, rid, i, json.dumps(data), dele))
    con.commit()
    con.close()
    db = open_db(cfg)
    assert db.schema_version() == 3 and db.get_meta("rel") is None
    st = Store(db, cfg)
    assert db.get_meta("rel") == REL_VERSION and db.seq() == 3
    assert row(db, "defects", "d1")["supplier_id"] == "s1" and row(db, "defects", "d0")["deleted"] == 1
    assert consistent(st)["counts"]["defects"] == 1
    db.close()


JS = r"""
const num = (v) => Number(v) || 0;
const shareOf = (d) => (d.resp === '공동' ? Math.max(0, Math.min(100, num(d.inv?.share))) / 100 : 1);
let db;
%s
const inp = JSON.parse(require('fs').readFileSync(0, 'utf8'));
db = inp.db;
console.log(JSON.stringify(inp.keys.map(([s, m]) => supMonthPpm(s, m))));
"""


def test_ppm_view_same_as_screen(env):
    """무작위 입고 · 불량 400건 → 보기(v_supplier_month)의 입고수량 · PPM 불량수량 · PPM 이 화면 계산과 같음."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음")
    st, u, db, _ = env
    src = (ROOT / "qis/web/src/js/03-judgement.js").read_text(encoding="utf-8")
    a, b = src.index("const isLine ="), src.index("function rcvSumRange(")
    c1, c2 = src.index("const ppmCounts ="), src.index("function ppmRange(")
    rnd = random.Random(4)
    sups, months = ["s1", "s2", "s3"], ["2026-09", "2026-10", "2026-11"]
    data = {"settings": {}, "receipts": [], "defects": []}
    ch = [{"coll": "suppliers", "id": s, "rev": 0, "data": {"id": s, "name": "협력사 " + s}} for s in sups]
    for i in range(200):
        r = {"id": f"r{i}", "supplierId": rnd.choice(sups), "month": rnd.choice(months), "qty": rnd.choice([0, 500, 1200, "300", "", 75.5])}
        if rnd.random() < 0.3:
            r["kind"] = "line"
        data["receipts"].append(r)
        d = {"id": f"d{i}", "supplierId": rnd.choice(sups), "date": rnd.choice(months) + f"-{rnd.randint(1, 28):02d}",
             "qty": rnd.choice([1, 2, 30, "4", "", 2.5]), "resp": rnd.choice(["", "협력사", "공동", "사내", "미정", None])}
        if d["resp"] is None:
            del d["resp"]
        if rnd.random() < 0.6:
            d["inv"] = {"share": rnd.choice(["", None, 0, 30, "50", 100, 150, -5])}
        data["defects"].append(d)
    ch += [{"coll": "receipts", "id": r["id"], "rev": 0, "data": r} for r in data["receipts"]]
    ch += [{"coll": "defects", "id": d["id"], "rev": 0, "data": d} for d in data["defects"]]
    st.cfg.rules_mode = "off"
    assert all(x["ok"] for x in st.sync(u, 0, ch)["results"])
    rows = [dict(r) for r in db.q("SELECT * FROM v_supplier_month ORDER BY supplier_id, month")]
    assert len(rows) == 9
    out = subprocess.run([node, "-e", JS % (src[a:b] + src[c1:c2])],
                         input=json.dumps({"db": data, "keys": [[r["supplier_id"], r["month"]] for r in rows]}),
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr[-2000:]
    for r, w in zip(rows, json.loads(out.stdout)):
        assert r["receipt_qty"] == pytest.approx(w["rcv"]) and r["ppm_defect_qty"] == pytest.approx(w["q"]), (r, w)
        assert (r["ppm"] is None and w["ppm"] is None) or r["ppm"] == pytest.approx(w["ppm"]), (r, w)
    assert any(r["ppm"] for r in rows)


def test_random_operations_stay_consistent(env):
    """무작위 저장 · 수정 · 삭제 · 되살리기 300번 — 그때그때 고친 표가, 처음부터 다시 만든 표와 같아야 함."""
    st, u, db, _ = env
    st.cfg.rules_mode = "off"
    rnd = random.Random(11)
    ids = {"suppliers": [f"s{i}" for i in range(5)], "parts": [f"p{i}" for i in range(6)], "defects": [f"d{i}" for i in range(12)],
           "ncrs": [f"n{i}" for i in range(5)], "receipts": [f"r{i}" for i in range(6)]}
    pnos = ["QP-1", "QP-2", "QP-3", "", None]

    def make(coll):
        sid = rnd.choice(ids["suppliers"] + ["s_없음", ""])
        if coll == "suppliers":
            return {"name": rnd.choice(["가", "나", "다", ""]), "code": rnd.choice(["A", "B", None])}
        if coll == "parts":
            return {"partNo": rnd.choice(pnos), "supplierId": sid, "name": "부품"}
        if coll == "defects":
            return {"date": rnd.choice(["2026-11-01", "2026-10-15", "", "틀림"]), "partNo": rnd.choice(pnos), "supplierId": sid,
                    "qty": rnd.choice([1, "2", "", "x", None]), "ncrId": rnd.choice(ids["ncrs"] + ["", "n_없음"]),
                    "resp": rnd.choice(["협력사", "공동", ""]), "inv": rnd.choice([None, {"share": 50}, {"share": ""}])}
        if coll == "ncrs":
            return {"no": f"N-{rnd.randint(1, 4)}", "issueDate": "2026-11-02", "supplierId": sid, "partNo": rnd.choice(pnos),
                    "defectIds": rnd.sample(ids["defects"] + ["d_없음"], rnd.randint(0, 4))}
        return {"supplierId": sid, "month": rnd.choice(["2026-11", "2026-10", "틀림"]), "qty": rnd.choice([100, "200", ""]),
                "kind": rnd.choice(["line", None]), "partNo": rnd.choice(pnos)}

    for i in range(300):
        coll = rnd.choice(list(ids))
        rid = rnd.choice(ids[coll])
        batch = [{"coll": coll, "id": rid, "data": None if rnd.random() < 0.2 else make(coll)}]
        if rnd.random() < 0.3:                      # 여러 건을 한 묶음으로
            c2 = rnd.choice(list(ids))
            r2 = rnd.choice(ids[c2])
            if (c2, r2) != (coll, rid):
                batch.append({"coll": c2, "id": r2, "data": make(c2)})
        for b in batch:
            cur = db.q1("SELECT rev FROM records WHERE coll=? AND id=?", (b["coll"], b["id"]))
            b["rev"] = cur["rev"] if cur else 0
        assert all(x["ok"] for x in st.sync(u, 0, batch)["results"])
        if i % 50 == 49:
            consistent(st)
    r = consistent(st)
    assert sum(r["counts"].values()) > 10 and r["broken"]
    # FK 가 실제로 걸려 있음: 없는 협력사를 직접 넣으면 DB가 거부
    with pytest.raises(Exception):
        db.x("INSERT INTO defects(id,supplier_id,rev) VALUES('zz','없는협력사',1)")


def test_num_like_screen():
    assert _n("10") == 10 and _n(" 2.5 ") == 2.5 and _n(3) == 3.0
    assert _n("1,200") is None and _n("") is None and _n(None) is None and _n("열개") is None and _n(True) is None
