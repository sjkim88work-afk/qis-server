"""업무 규칙 시험 (qis/rules) — python -m pytest -q tests/test_rules.py

· 규칙 하나하나 (날짜 순서 · 수량 · 필수 항목) — 맞는 경우와 틀린 경우
· '새로 생긴 위반'만 본다 — 예전 기록의 다른 항목을 고치는 것은 막지 않음
· 문서번호 계산이 화면 소스(03-judgement.js)와 같은 결과인지 — 화면 소스를 node 로 직접 실행해 비교
· 저장할 때의 동작: warn(저장 + 알림 + 이력) · enforce(거부, 겹친 새 번호는 다시 매김) · off
"""
import json
import random
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from qis.config import Config
from qis.db import open_db
from qis.rules import check_record, new_violations, next_no
from qis.rules.checks import is_date, to_num
from qis.rules.docno import doc_fmt, doc_regex, doc_reset, fmt_no
from qis.store import Store

ROOT = Path(__file__).resolve().parents[1]
TODAY = "2026-11-29"


def codes(coll, d, today=TODAY):
    return [v.code for v in check_record(coll, d, today)]


# ---------- 기본 함수 ----------
@pytest.mark.parametrize("v,ok", [("2026-11-29", True), ("2026-02-29", False), ("2024-02-29", True), ("2026-13-01", False),
                                  ("26-11-29", False), ("2026/11/29", False), ("2026-11-29T10:00", False), (20261129, False),
                                  ("", False), (None, False)])
def test_is_date(v, ok):
    assert is_date(v) is ok


def test_to_num():
    assert to_num("") is None and to_num(None) is None and to_num("  ") is None
    assert to_num(5) == 5 and to_num("1,200") == 1200 and to_num(" 3.5 ") == 3.5
    for bad in ("열개", True, [1], float("nan"), float("inf")):
        with pytest.raises(ValueError):
            to_num(bad)


# ---------- 불량 ----------
def test_defect_ok():
    assert codes("defects", {"date": "2026-11-20", "qty": 10, "inspQty": 100, "fgQty": ""}) == []
    assert codes("defects", {"date": "2026-11-20", "qty": 5}) == []                    # 검사 수량 없음 → 비교하지 않음
    assert codes("defects", {"date": "2026-11-30", "qty": 1}) == []                    # 시간대 차이 하루는 허용


@pytest.mark.parametrize("d,code", [
    ({"qty": 1}, "defect.date.required"),
    ({"date": "  ", "qty": 1}, "defect.date.required"),
    ({"date": "2026-12-01"}, "defect.date.future"),
    ({"date": "2026.11.20"}, "defect.date.format"),
    ({"date": "2026-11-20", "qty": "열개"}, "defect.qty.number"),
    ({"date": "2026-11-20", "qty": -1}, "defect.qty.negative"),
    ({"date": "2026-11-20", "inspQty": -5}, "defect.inspQty.negative"),
    ({"date": "2026-11-20", "qty": 101, "inspQty": 100}, "defect.qty.exceeds_insp"),
    ({"date": "2026-11-20", "qty": "1,001", "inspQty": "1,000"}, "defect.qty.exceeds_insp"),
])
def test_defect_violations(d, code):
    assert codes("defects", d) == [code]


# ---------- NCR ----------
NCR = {"no": "NCR-2611-001", "issueDate": "2026-11-10", "notifyDate": "2026-11-10", "requestDate": "2026-11-11",
       "d3Date": "2026-11-12", "replyDate": "2026-11-18", "verifyDate": "2026-11-28", "supplierId": "s1"}


def test_ncr_ok():
    assert codes("ncrs", NCR) == []
    assert codes("ncrs", {"issueDate": "2026-11-10"}) == []
    assert codes("ncrs", {**NCR, "basis": "공정 감사"}) == []


@pytest.mark.parametrize("patch,code", [
    ({"issueDate": ""}, "ncr.issueDate.required"),
    ({"notifyDate": "2026-11-09"}, "ncr.notifyDate.before_issue"),
    ({"requestDate": "2026-11-09"}, "ncr.requestDate.before_issue"),
    ({"d3Date": "2026-11-01"}, "ncr.d3Date.before_issue"),
    ({"replyDate": "2026-11-09", "verifyDate": ""}, "ncr.replyDate.before_issue"),
    ({"verifyDate": "2026-11-17"}, "ncr.verifyDate.before_reply"),
    ({"repeatOf": "NCR-2611-001"}, "ncr.repeatOf.self"),
    ({"basis": "PPM 초과", "supplierId": ""}, "ncr.supplier.required"),
    ({"dueDate": "11/30"}, "ncr.dueDate.format"),
])
def test_ncr_violations(patch, code):
    assert codes("ncrs", {**NCR, **patch}) == [code]


def test_ncr_bad_format_is_not_also_an_order_error():
    assert codes("ncrs", {**NCR, "replyDate": "1118"}) == ["ncr.replyDate.format"]


# ---------- 기준정보 · 입고 ----------
def test_master_and_receipt():
    assert codes("suppliers", {"name": "한빛정밀"}) == [] and codes("suppliers", {"name": " "}) == ["supplier.name.required"]
    assert codes("parts", {"partNo": "QP-1"}) == [] and codes("parts", {"name": "CLIP"}) == ["part.partNo.required"]
    assert codes("receipts", {"month": "2026-10", "qty": 5000}) == []
    assert codes("receipts", {"month": "2026-13", "qty": -1}) == ["receipt.month.format", "receipt.qty.negative"]
    assert codes("reviews", {"anything": 1}) == [] and codes("defects", None) == []   # 규칙 없는 종류 · 빈 기록


def test_only_new_violations():
    old = {"date": "", "qty": 3}                                        # 예전부터 발생일이 없던 기록
    assert new_violations("defects", old, {**old, "memo": "확인"}, TODAY) == []          # 다른 항목 수정 → 통과
    assert [v.code for v in new_violations("defects", old, {**old, "qty": -1}, TODAY)] == ["defect.qty.negative"]
    assert [v.code for v in new_violations("defects", None, old, TODAY)] == ["defect.date.required"]   # 새 기록은 전부 확인


# ---------- 문서번호 ----------
def test_docno_basics():
    assert fmt_no("N-{YYYY}/{YYY}/{YY}{MM}{DD}", "2026-11-29") == "N-2026/026/261129"
    assert doc_fmt({}, "ncrs") == "NCR-{YY}{MM}-{SEQ3}" and doc_fmt({"ncrFormat": " QN-{YYYY} "}, "ncrs") == "QN-{YYYY}-{SEQ3}"
    assert doc_reset({}, "ncrs", "NCR-{YY}{MM}-{SEQ3}") == "month" and doc_reset({}, "ncrs", "N-{YYYY}-{SEQ3}") == "year"
    assert doc_reset({}, "ncrs", "N-{SEQ4}") == "none" and doc_reset({"ncrReset": "year"}, "ncrs", "N-{YY}{MM}-{SEQ3}") == "year"
    assert doc_regex("N(1)-{YY}{MM}-{SEQ3}").fullmatch("N(1)-2611-0042").group(1) == "0042"
    assert not doc_regex("NCR-{YY}{MM}-{SEQ3}").fullmatch("NCR-2611-001\n")


def test_next_no():
    recs = [{"no": "NCR-2611-001", "issueDate": "2026-11-03"}, {"no": "NCR-2611-007", "issueDate": "2026-11-20"},
            {"no": "NCR-2610-015", "issueDate": "2026-10-30"}, {"no": "수기-1", "issueDate": "2026-11-21"}]
    assert next_no("ncrs", {}, recs, "2026-11-29") == "NCR-2611-008"
    assert next_no("ncrs", {}, recs, "2026-12-01") == "NCR-2612-001"                      # 달이 바뀌면 1번부터
    assert next_no("ncrs", {"ncrReset": "year"}, recs, "2026-12-01") == "NCR-2612-016"    # 매년 초기화
    assert next_no("ncrs", {"ncrFormat": "QNCN-{YYYY}-{SEQ3}"}, [{"no": "QNCN-2026-002", "issueDate": "2026-10-15"}], "2026-11-01") == "QNCN-2026-003"
    assert next_no("issues", {}, [{"no": "ISS-2611-001", "at": "2026-11-05T09:00:00Z"}], "2026-11-06") == "ISS-2611-002"
    assert next_no("qrqcs", {}, [], "2026-11-06") == "QRQC-26-11-01"
    # 번호는 형식에 맞지만 날짜가 다른 달인 기록이 같은 번호를 쓰고 있으면 건너뜀
    assert next_no("ncrs", {}, [{"no": "NCR-2611-001", "issueDate": "2026-10-01"}], "2026-11-02") == "NCR-2611-002"


JS_HARNESS = r"""
const num = (v) => { const n = parseFloat(v); return isNaN(n) ? 0 : n; };
let db = { settings: {}, ncrs: [], issues: [], qrqcs: [], cases: [], meta: {} };
const today = () => '2026-11-29';
%s
const out = [];
for (const c of JSON.parse(require('fs').readFileSync(0, 'utf8'))) {
  db = { settings: c.settings, ncrs: [], issues: [], qrqcs: [], cases: [], meta: {} };
  db[c.coll] = c.records;
  out.push(genDocNo({ ncrs: 'ncr', issues: 'iss', qrqcs: 'qrqc' }[c.coll], c.day).no);
}
console.log(JSON.stringify(out));
"""


def test_docno_same_as_screen_source():
    """화면 소스의 genDocNo 를 그대로 실행한 결과와 비교 (형식 · 초기화 기준 · 기록을 무작위로 300가지)."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node 없음")
    src = (ROOT / "qis/web/src/js/03-judgement.js").read_text(encoding="utf-8")
    a, b = src.index("const DOCNO = {"), src.index("function genNcrNo(")
    rnd = random.Random(20261129)
    fmts = ["", "NCR-{YY}{MM}-{SEQ3}", "QNCN-{YYYY}-{SEQ3}", "N.{YYY}/{MM}/{DD}-{SEQ2}", "A+B({SEQ4})", "X-{YYYY}{MM}{DD}", "{SEQ1}-{YY}-{SEQ3}",
            "P[{MM}]-{SEQ2}$"]
    days = ["2026-11-29", "2026-11-01", "2026-10-31", "2025-11-29", "2027-01-02"]
    cases = []
    for _ in range(300):
        coll = rnd.choice(["ncrs", "issues", "qrqcs"])
        f, reset = rnd.choice(fmts), rnd.choice(["", "auto", "year", "month", "day", "none"])
        pre = {"ncrs": "ncr", "issues": "iss", "qrqcs": "qrqc"}[coll]
        settings = {k: v for k, v in ((pre + "Format", f), (pre + "Reset", reset)) if v}
        dk = {"ncrs": "issueDate", "issues": "at", "qrqcs": "date"}[coll]
        recs = []
        for _ in range(rnd.randint(0, 12)):
            d = rnd.choice(days)
            ff = doc_fmt(settings, coll)
            no = rnd.choice([re.sub(r"\{SEQ(\d)\}", lambda m: str(rnd.randint(1, 30)).zfill(int(m.group(1))), fmt_no(ff, rnd.choice(days))),
                             "수기-" + str(rnd.randint(1, 5)), ""])
            recs.append({"no": no, dk: d + ("T08:30:00.000Z" if coll == "issues" else "")})
        cases.append({"coll": coll, "settings": settings, "records": recs, "day": rnd.choice(days)})
    r = subprocess.run([node, "-e", JS_HARNESS % src[a:b]], input=json.dumps(cases), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    want = json.loads(r.stdout)
    got = [next_no(c["coll"], c["settings"], c["records"], c["day"]) for c in cases]
    diff = [(c, w, g) for c, w, g in zip(cases, want, got) if w != g]
    assert not diff, f"{len(diff)}건 다름. 첫 건: {diff[0]}"


# ---------- 저장할 때 ----------
@pytest.fixture()
def env(tmp_path):
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.data_dir.mkdir()
    db = open_db(cfg)
    us = {u: _user(db, u, n) for u, n in (("kim", "김작성"), ("park", "박작성"))}
    yield Store(db, cfg), cfg, us, db
    db.close()


def _user(db, username, name):
    """시험용 사용자 행 (로그인은 없지만 변경 이력의 '누가' 로 쓰임)."""
    with db.tx() as c:
        c.execute("INSERT INTO users(username,name,role,pw_hash,active,must_change) VALUES(?,?,'admin','',1,0)", (username, name))
    return dict(db.q1("SELECT * FROM users WHERE username=?", (username,)))


def put(st, user, coll, rid, data, rev=0):
    r = st.sync(user, 0, [{"coll": coll, "id": rid, "rev": rev, "data": data}])
    return r["results"][0], r["warnings"]


def saved(db, coll, rid):
    r = db.q1("SELECT data FROM records WHERE coll=? AND id=? AND deleted=0", (coll, rid))
    return json.loads(r["data"]) if r else None


def test_warn_mode_saves_and_records(env):
    st, cfg, us, db = env
    assert cfg.rules_mode == "warn"
    r, w = put(st, us["kim"], "defects", "d1", {"date": "2026-11-20", "partNo": "QP-1", "qty": 200, "inspQty": 100})
    assert r["ok"] and saved(db, "defects", "d1")["qty"] == 200                         # 저장은 됨
    assert len(w) == 1 and "보다 큽니다" in w[0] and "저장은 했습니다" in w[0]
    a = st.audit_list(coll="defects", rec_id="d1")[0]
    assert a["detail"]["rules"] == ["defect.qty.exceeds_insp"]                          # 이력에 규칙 번호
    # 같은 위반이 남아 있어도 다른 항목만 고치면 다시 알리지 않음
    r, w = put(st, us["kim"], "defects", "d1", {"date": "2026-11-20", "partNo": "QP-1", "qty": 200, "inspQty": 100, "memo": "x"}, rev=1)
    assert r["ok"] and w == [] and "rules" not in st.audit_list(coll="defects", rec_id="d1")[0]["detail"]
    # 규칙에 맞는 저장은 알림 없음
    r, w = put(st, us["kim"], "defects", "d2", {"date": "2026-11-20", "qty": 1, "inspQty": 100})
    assert r["ok"] and w == []


def test_warn_mode_many_warnings_are_summarized(env):
    st, _, us, _ = env
    ch = [{"coll": "defects", "id": f"d{i}", "rev": 0, "data": {"date": "", "qty": 1}} for i in range(10)]
    r = st.sync(us["kim"], 0, ch)
    assert all(x["ok"] for x in r["results"]) and len(r["warnings"]) == 4 and "7건 더" in r["warnings"][-1]


def test_enforce_mode_rejects_only_the_bad_record(env):
    st, cfg, us, db = env
    cfg.rules_mode = "enforce"
    r = st.sync(us["kim"], 0, [
        {"coll": "defects", "id": "ok1", "rev": 0, "data": {"date": "2026-11-20", "qty": 1}},
        {"coll": "defects", "id": "bad", "rev": 0, "data": {"date": "2026-11-20", "qty": -3}},
        {"coll": "ncrs", "id": "n1", "rev": 0, "data": {"no": "NCR-2611-001", "issueDate": "2026-11-10", "replyDate": "2026-11-01"}}])
    ok1, bad, n1 = r["results"]
    assert ok1["ok"] and saved(db, "defects", "ok1")
    assert not bad["ok"] and bad["error"] == "invalid" and "0 이상" in bad["message"] and saved(db, "defects", "bad") is None
    assert not n1["ok"] and "발행일" in n1["message"] and saved(db, "ncrs", "n1") is None
    # 고칠 때 거부되면 서버의 지금 내용을 돌려줌 (화면이 그 값으로 되돌림)
    r, _ = put(st, us["kim"], "defects", "ok1", {"date": "2026-11-20", "qty": "많음"}, rev=1)
    assert not r["ok"] and r["data"]["qty"] == 1 and saved(db, "defects", "ok1")["qty"] == 1


def test_enforce_mode_legacy_record_can_still_be_edited(env):
    st, cfg, us, db = env
    put(st, us["kim"], "ncrs", "n1", {"no": "N-1", "issueDate": "2026-11-10", "replyDate": "2026-11-01"})   # warn 때 들어간 기록
    cfg.rules_mode = "enforce"
    r, w = put(st, us["kim"], "ncrs", "n1", {"no": "N-1", "issueDate": "2026-11-10", "replyDate": "2026-11-01", "owner": "김"}, rev=1)
    assert r["ok"] and w == [] and saved(db, "ncrs", "n1")["owner"] == "김"


def test_duplicate_number_warn_then_enforce_renumbers(env):
    st, cfg, us, db = env
    base = {"issueDate": "2026-11-10", "title": "외관"}
    put(st, us["kim"], "ncrs", "n1", {**base, "no": "NCR-2611-001"})
    # warn: 기존 동작 그대로 (저장하고 '번호 중복' 알림 한 번)
    r, w = put(st, us["park"], "ncrs", "n2", {**base, "no": "NCR-2611-001"})
    assert r["ok"] and len(w) == 1 and "번호 중복" in w[0] and saved(db, "ncrs", "n2")["no"] == "NCR-2611-001"
    assert st.audit_list(coll="ncrs", rec_id="n2")[0]["detail"]["rules"] == ["ncr.no.duplicate"]
    # enforce: 새 NCR의 번호가 겹치면 서버가 다음 번호로 저장하고 화면에 돌려줌
    cfg.rules_mode = "enforce"
    r, w = put(st, us["park"], "ncrs", "n3", {**base, "no": "NCR-2611-001"})
    assert r["ok"] and r["data"]["no"] == "NCR-2611-002" and saved(db, "ncrs", "n3")["no"] == "NCR-2611-002"
    assert len(w) == 1 and "NCR-2611-002" in w[0] and "번호 중복" not in w[0]
    a = st.audit_list(coll="ncrs", rec_id="n3")[0]
    assert a["detail"]["rules"] == ["ncr.no.renumbered"] and a["label"].startswith("NCR-2611-002")
    # 설정 › 문서번호 형식을 따름
    put(st, dict(us["kim"], role="admin"), "doc", "settings", {"qrqcFormat": "QR-{YYYY}-{SEQ3}"})
    put(st, us["kim"], "qrqcs", "q1", {"no": "QR-2026-004", "date": "2026-11-10"})
    r, _ = put(st, us["park"], "qrqcs", "q2", {"no": "QR-2026-004", "date": "2026-11-11"})
    assert r["ok"] and r["data"]["no"] == "QR-2026-005"
    # 이미 있는 NCR의 번호를 남의 번호로 바꾸는 것은 거부
    r, _ = put(st, us["park"], "ncrs", "n3", {**base, "no": "NCR-2611-001"}, rev=1)
    assert not r["ok"] and "이미 사용 중" in r["message"] and saved(db, "ncrs", "n3")["no"] == "NCR-2611-002"
    # 번호가 겹치지 않으면 화면이 매긴 번호 그대로
    r, w = put(st, us["kim"], "ncrs", "n4", {**base, "no": "NCR-2611-010"})
    assert r["ok"] and "data" not in r and w == []


def test_master_duplicates(env):
    st, cfg, us, db = env
    put(st, us["kim"], "suppliers", "s1", {"name": "한빛정밀", "code": "E1"})
    put(st, us["kim"], "parts", "p1", {"partNo": "QP-1", "name": "CLIP"})
    r, w = put(st, us["kim"], "suppliers", "s2", {"name": "한빛정밀"})
    assert r["ok"] and "같은 이름의 협력사" in w[0]
    cfg.rules_mode = "enforce"
    r, _ = put(st, us["kim"], "parts", "p2", {"partNo": "QP-1"})
    assert not r["ok"] and "같은 품번" in r["message"]
    r, _ = put(st, us["kim"], "parts", "p1", {"partNo": "QP-1", "name": "CLIP A"}, rev=1)   # 자기 자신은 겹침이 아님
    assert r["ok"]
    # 지운 품번은 다시 쓸 수 있음
    st.sync(dict(us["kim"], role="admin"), 0, [{"coll": "parts", "id": "p1", "rev": 2, "data": None}])
    r, _ = put(st, us["kim"], "parts", "p3", {"partNo": "QP-1"})
    assert r["ok"]


def test_off_mode(env):
    st, cfg, us, db = env
    cfg.rules_mode = "off"
    r, w = put(st, us["kim"], "defects", "d1", {"date": "", "qty": -1})
    assert r["ok"] and w == [] and "rules" not in st.audit_list(coll="defects", rec_id="d1")[0]["detail"]
    cfg.rules_mode = "이상한값"                                                          # 모르는 값 → warn
    r, w = put(st, us["kim"], "defects", "d2", {"date": "", "qty": 1})
    assert r["ok"] and len(w) == 1


def test_sample_backup_has_no_violations():
    """시험용 표본 데이터(화면이 만든 형식)는 규칙을 모두 통과해야 함 — 규칙이 정상 데이터를 막지 않는지."""
    d = json.loads((ROOT / "tests/sample_backup.json").read_text(encoding="utf-8"))
    bad = [(k, r.get("id"), v.code) for k in ("suppliers", "parts", "defects", "ncrs", "receipts") for r in d.get(k, [])
           for v in check_record(k, r, "2026-11-29")]
    assert not bad, bad
