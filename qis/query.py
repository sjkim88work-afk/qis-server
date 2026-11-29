"""조회 — 관계형 표(qis/db/schema2.py)를 읽는 함수. /api/v1 (qis/routes/v1.py) 이 쓴다.

· 지운 기록(deleted=1)은 빼고 돌려준다
· 목록은 {items, total, limit, offset} — limit 기본 100, 최대 1000
· 조건은 정해진 것만 받는다 (열 이름을 요청에서 받아 SQL 에 넣지 않음)
"""
from __future__ import annotations

import json

from .db import DB
from .rules.checks import MONTH_RE, is_date

MAX_LIMIT = 1000


class NotFound(Exception):
    pass


def _page(p: dict) -> tuple[int, int]:
    try:
        limit, offset = int(p.get("limit") or 100), int(p.get("offset") or 0)
    except (TypeError, ValueError):
        raise ValueError("limit · offset 은 숫자여야 합니다") from None
    if not (1 <= limit <= MAX_LIMIT) or offset < 0:
        raise ValueError(f"limit 은 1~{MAX_LIMIT}, offset 은 0 이상이어야 합니다")
    return limit, offset


def _date(p: dict, k: str):
    v = p.get(k)
    if v and not is_date(v):
        raise ValueError(f"{k} 는 YYYY-MM-DD 형식이어야 합니다")
    return v or None


def _month(p: dict, k: str):
    v = p.get(k)
    if v and not MONTH_RE.match(v):
        raise ValueError(f"{k} 는 YYYY-MM 형식이어야 합니다")
    return v or None


class Where:
    def __init__(self, first: str):
        self.w, self.a = [first], []

    def eq(self, col: str, v):
        if v not in (None, ""):
            self.w.append(f"{col}=?")
            self.a.append(v)

    def rng(self, col: str, lo, hi):
        if lo:
            self.w.append(f"{col}>=?")
            self.a.append(lo)
        if hi:
            self.w.append(f"{col}<=?")
            self.a.append(hi)

    def like(self, cols: tuple, q):
        if q:
            self.w.append("(" + " OR ".join(f"lower({c}) LIKE lower(?)" for c in cols) + ")")
            self.a += [f"%{q}%"] * len(cols)

    @property
    def sql(self) -> str:
        return " WHERE " + " AND ".join(self.w)


SUP = "s.code AS supplier_code, s.name AS supplier_name"


class Query:
    def __init__(self, db: DB):
        self.db = db

    def _list(self, select: str, frm: str, wh: Where, order: str, p: dict) -> dict:
        limit, offset = _page(p)
        total = self.db.q1(f"SELECT COUNT(*) n FROM {frm}{wh.sql}", wh.a)["n"]
        rows = self.db.q(f"SELECT {select} FROM {frm}{wh.sql} ORDER BY {order} LIMIT ? OFFSET ?", (*wh.a, limit, offset))
        return {"items": [_clean(r) for r in rows], "total": total, "limit": limit, "offset": offset}

    def _record(self, coll: str, rid: str):
        r = self.db.q1("SELECT data FROM records WHERE coll=? AND id=? AND deleted=0", (coll, rid))
        return json.loads(r["data"]) if r and r["data"] else None

    # ---- 협력사 ----
    def suppliers(self, p: dict) -> dict:
        wh = Where("t.deleted=0")
        wh.like(("t.name", "t.code"), p.get("q"))
        return self._list("t.*", "suppliers t", wh, "t.name, t.id", p)

    def supplier(self, rid: str) -> dict:
        r = self.db.q1("SELECT * FROM suppliers WHERE id=? AND deleted=0", (rid,))
        if not r:
            raise NotFound("없는 협력사입니다")
        out = _clean(r)
        out["counts"] = {t: self.db.q1(f"SELECT COUNT(*) n FROM {t} WHERE supplier_id=? AND deleted=0", (rid,))["n"]
                         for t in ("parts", "defects", "ncrs")}
        return out

    def supplier_ppm(self, p: dict) -> dict:
        """협력사 · 월별 입고수량 / 불량 / PPM (보기 v_supplier_month — 화면의 협력사 품질 표와 같은 기준)."""
        wh = Where("1=1")
        wh.eq("supplier_id", p.get("supplier_id"))
        wh.rng("month", _month(p, "from"), _month(p, "to"))
        return self._list("*", "v_supplier_month", wh, "month DESC, supplier_name, supplier_id", p)

    # ---- 부품 ----
    def parts(self, p: dict) -> dict:
        wh = Where("t.deleted=0")
        wh.eq("t.supplier_id", p.get("supplier_id"))
        wh.eq("t.part_no", p.get("part_no"))
        wh.like(("t.part_no", "t.name"), p.get("q"))
        return self._list(f"t.*, {SUP}", "parts t LEFT JOIN suppliers s ON s.id=t.supplier_id", wh, "t.part_no, t.id", p)

    # ---- 불량 ----
    def defects(self, p: dict) -> dict:
        wh = Where("t.deleted=0")
        wh.rng("t.date", _date(p, "from"), _date(p, "to"))
        for k in ("supplier_id", "part_no", "ncr_id", "resp", "source", "type"):
            wh.eq("t." + k, p.get(k))
        wh.like(("t.part_no", "t.part_name", "t.type", "t.lot"), p.get("q"))
        return self._list(f"t.*, {SUP}, n.no AS ncr_no",
                          "defects t LEFT JOIN suppliers s ON s.id=t.supplier_id LEFT JOIN ncrs n ON n.id=t.ncr_id",
                          wh, "t.date DESC, t.id", p)

    def defect(self, rid: str) -> dict:
        r = self.db.q1(f"SELECT t.*, {SUP}, n.no AS ncr_no FROM defects t LEFT JOIN suppliers s ON s.id=t.supplier_id "
                       "LEFT JOIN ncrs n ON n.id=t.ncr_id WHERE t.id=? AND t.deleted=0", (rid,))
        if not r:
            raise NotFound("없는 불량 기록입니다")
        return {**_clean(r), "record": self._record("defects", rid)}

    # ---- NCR ----
    def ncrs(self, p: dict) -> dict:
        wh = Where("t.deleted=0")
        wh.rng("t.issue_date", _date(p, "from"), _date(p, "to"))
        for k in ("supplier_id", "part_no", "no", "basis", "req_type", "validity", "verify_result"):
            wh.eq("t." + k, p.get(k))
        wh.like(("t.no", "t.title", "t.part_no", "t.part_name"), p.get("q"))
        return self._list("t.*", "v_ncr t", wh, "t.issue_date DESC, t.no, t.id", p)

    def ncr(self, rid: str) -> dict:
        r = self.db.q1("SELECT * FROM v_ncr WHERE id=? AND deleted=0", (rid,))
        if not r:
            raise NotFound("없는 NCR입니다")
        ds = self.db.q("SELECT d.id, d.date, d.part_no, d.part_name, d.type, d.qty, d.resp FROM ncr_defects x "
                       "JOIN defects d ON d.id=x.defect_id WHERE x.ncr_id=? AND d.deleted=0 ORDER BY d.date, d.id", (rid,))
        return {**_clean(r), "defects": [dict(d) for d in ds], "record": self._record("ncrs", rid)}

    # ---- 입고 ----
    def receipts(self, p: dict) -> dict:
        wh = Where("t.deleted=0")
        wh.rng("t.month", _month(p, "from"), _month(p, "to"))
        for k in ("supplier_id", "part_no", "kind"):
            wh.eq("t." + k, p.get(k))
        return self._list(f"t.*, {SUP}", "receipts t LEFT JOIN suppliers s ON s.id=t.supplier_id", wh,
                          "t.month DESC, t.date DESC, t.id", p)


def _clean(r) -> dict:
    d = dict(r)
    d.pop("deleted", None)
    return d
